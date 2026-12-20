"""Local SQLite snapshot of MCFusionAgent catalog data (items, costs, icons)."""

from __future__ import annotations

import json
import logging
import os
import shutil
import sqlite3
import struct
import time
import zlib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from catalog import (
    BRIDGE_LIST_PAGE_SIZE,
    JeiQuery,
    collect_unique_item_summaries,
    paginate_items,
)
from fusion_client import FusionClient, FusionError
from icons import item_id_to_icon_rel

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CACHE_DIR = ROOT / "data" / "cache"
SCHEMA_VERSION = 1
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
LOG = logging.getLogger("catalog_cache")

STATUS_COMPLETE = "complete"
STATUS_RUNNING = "running"
STATUS_FAILED = "failed"
STATUS_EMPTY = "empty"


def cache_dir() -> Path:
    raw = os.environ.get("MCSHOP_CACHE_DIR", "").strip()
    return Path(raw).expanduser() if raw else DEFAULT_CACHE_DIR


def current_dir(root: Path | None = None) -> Path:
    return (root or cache_dir()) / "current"


def staging_dir(root: Path | None = None) -> Path:
    return (root or cache_dir()) / "staging"


def lock_path(root: Path | None = None) -> Path:
    return (root or cache_dir()) / "refresh.lock"


def db_path(folder: Path) -> Path:
    return folder / "catalog.sqlite"


def icons_dir(folder: Path) -> Path:
    return folder / "icons"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _connect(path: Path, *, readonly: bool = False) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    if readonly:
        uri = path.resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=30.0)
    else:
        conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    if not readonly:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE TABLE IF NOT EXISTS items (
            id TEXT PRIMARY KEY,
            sort_index INTEGER NOT NULL,
            path TEXT NOT NULL,
            display_name TEXT,
            mod_id TEXT,
            mod_name TEXT,
            tags_json TEXT,
            creative_tabs_json TEXT,
            icon_url TEXT,
            icon_rel TEXT,
            detail_json TEXT,
            cost_json TEXT,
            list_ok INTEGER NOT NULL DEFAULT 0,
            detail_ok INTEGER NOT NULL DEFAULT 0,
            cost_ok INTEGER NOT NULL DEFAULT 0,
            icon_ok INTEGER NOT NULL DEFAULT 0,
            icon_error TEXT
        );
        CREATE TABLE IF NOT EXISTS item_tags (
            item_id TEXT NOT NULL,
            tag TEXT NOT NULL,
            PRIMARY KEY (item_id, tag),
            FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_items_sort ON items(sort_index);
        CREATE INDEX IF NOT EXISTS idx_items_mod ON items(mod_id);
        CREATE INDEX IF NOT EXISTS idx_item_tags_tag ON item_tags(tag);
        """
    )
    set_meta(conn, "schema_version", str(SCHEMA_VERSION))
    conn.commit()


def set_meta(conn: sqlite3.Connection, key: str, value: Any) -> None:
    if value is None:
        stored = None
    elif isinstance(value, (dict, list)):
        stored = json.dumps(value, ensure_ascii=False)
    else:
        stored = str(value)
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, stored),
    )


def get_meta(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    if row is None or row["value"] is None:
        return default
    return str(row["value"])


def get_meta_json(conn: sqlite3.Connection, key: str) -> Any:
    raw = get_meta(conn, key)
    if raw is None or raw == "":
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def _int_meta(conn: sqlite3.Connection, key: str, default: int = 0) -> int:
    raw = get_meta(conn, key)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _bool_meta(conn: sqlite3.Connection, key: str) -> bool | None:
    raw = get_meta(conn, key)
    if raw is None or raw == "":
        return None
    if raw in ("1", "true", "True"):
        return True
    if raw in ("0", "false", "False"):
        return False
    return None


@contextmanager
def open_db(folder: Path, *, readonly: bool = False) -> Iterator[sqlite3.Connection]:
    path = db_path(folder)
    if readonly and not path.is_file():
        raise FileNotFoundError(str(path))
    conn = _connect(path, readonly=readonly)
    try:
        if not readonly:
            init_schema(conn)
        yield conn
    finally:
        conn.close()


def snapshot_status(folder: Path | None = None) -> dict[str, Any]:
    """Return public cache status. Missing DB → empty."""
    folder = folder or current_dir()
    path = db_path(folder)
    empty = {
        "present": False,
        "complete": False,
        "status": STATUS_EMPTY,
        "itemCount": 0,
        "expectedCount": 0,
        "detailOk": 0,
        "costOk": 0,
        "iconOk": 0,
        "iconFail": 0,
        "processedCount": 0,
        "phase": None,
        "startedAt": None,
        "finishedAt": None,
        "error": None,
        "geoComplete": None,
        "geoPhase": None,
        "geoProgress": None,
        "caReady": None,
        "bridgeUrl": None,
        "side": None,
        "modVersion": None,
        "path": str(path),
    }
    if not path.is_file():
        return empty
    try:
        with open_db(folder, readonly=True) as conn:
            status = get_meta(conn, "status", STATUS_EMPTY) or STATUS_EMPTY
            expected = _int_meta(conn, "expected_count")
            item_count = conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"]
            detail_ok = conn.execute(
                "SELECT COUNT(*) AS n FROM items WHERE detail_ok=1"
            ).fetchone()["n"]
            cost_ok = conn.execute(
                "SELECT COUNT(*) AS n FROM items WHERE cost_ok=1"
            ).fetchone()["n"]
            icon_ok = conn.execute(
                "SELECT COUNT(*) AS n FROM items WHERE icon_ok=1"
            ).fetchone()["n"]
            icon_fail = conn.execute(
                "SELECT COUNT(*) AS n FROM items WHERE icon_ok=0 AND icon_error IS NOT NULL"
            ).fetchone()["n"]
            processed = min(detail_ok, cost_ok, icon_ok)
            complete = status == STATUS_COMPLETE and item_count == expected and expected > 0
            return {
                "present": True,
                "complete": complete,
                "status": status,
                "itemCount": item_count,
                "expectedCount": expected,
                "detailOk": detail_ok,
                "costOk": cost_ok,
                "iconOk": icon_ok,
                "iconFail": icon_fail,
                "processedCount": processed,
                "phase": get_meta(conn, "phase"),
                "startedAt": get_meta(conn, "started_at"),
                "finishedAt": get_meta(conn, "finished_at"),
                "error": get_meta(conn, "error"),
                "geoComplete": _bool_meta(conn, "geo_complete"),
                "geoPhase": get_meta(conn, "geo_phase"),
                "geoProgress": _int_meta(conn, "geo_progress")
                if get_meta(conn, "geo_progress") is not None
                else None,
                "caReady": _bool_meta(conn, "ca_ready"),
                "bridgeUrl": get_meta(conn, "bridge_url"),
                "side": get_meta(conn, "side"),
                "modVersion": get_meta(conn, "mod_version"),
                "costStatus": get_meta_json(conn, "cost_status_json"),
                "capabilities": get_meta_json(conn, "capabilities_json"),
                "path": str(path),
            }
    except sqlite3.Error as e:
        empty["present"] = True
        empty["status"] = STATUS_FAILED
        empty["error"] = str(e)
        return empty


def current_is_complete(root: Path | None = None) -> bool:
    return bool(snapshot_status(current_dir(root)).get("complete"))


def cache_overview(root: Path | None = None) -> dict[str, Any]:
    root = root or cache_dir()
    current = snapshot_status(current_dir(root))
    staging = snapshot_status(staging_dir(root))
    running = lock_is_held(root) or staging.get("status") == STATUS_RUNNING
    return {
        "dir": str(root),
        "current": current,
        "staging": staging,
        "running": running,
        "readable": bool(current.get("complete")),
    }


def _like_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search_cached_items(
    parsed: JeiQuery,
    *,
    page: int = 0,
    page_size: int = 64,
    folder: Path | None = None,
) -> tuple[list[dict[str, Any]], int, int]:
    folder = folder or current_dir()
    where = ["detail_ok=1"]
    args: list[Any] = []
    if parsed.namespace:
        where.append("mod_id = ?")
        args.append(parsed.namespace)
    if parsed.query:
        q = f"%{_like_escape(parsed.query.lower())}%"
        where.append(
            "(lower(id) LIKE ? ESCAPE '\\' OR lower(path) LIKE ? ESCAPE '\\' "
            "OR lower(display_name) LIKE ? ESCAPE '\\')"
        )
        args.extend([q, q, q])
    if parsed.tag:
        where.append(
            "EXISTS (SELECT 1 FROM item_tags t WHERE t.item_id = items.id AND t.tag = ?)"
        )
        args.append(parsed.tag)
    sql_where = " AND ".join(where)
    with open_db(folder, readonly=True) as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM items WHERE {sql_where}", args
        ).fetchone()["n"]
        size = max(1, int(page_size))
        p = max(0, int(page))
        total_pages = 0 if total == 0 else (total + size - 1) // size
        start = min(p * size, total)
        rows = conn.execute(
            f"""
            SELECT id, display_name, mod_id, icon_rel, icon_ok
            FROM items
            WHERE {sql_where}
            ORDER BY sort_index
            LIMIT ? OFFSET ?
            """,
            [*args, size, start],
        ).fetchall()
    items = []
    for row in rows:
        item = {
            "id": row["id"],
            "displayName": row["display_name"] or row["id"],
            "modId": row["mod_id"],
        }
        if row["icon_ok"] and row["icon_rel"]:
            item["iconUrl"] = f"/api/icons/{row['icon_rel']}"
        items.append(item)
    return items, int(total), int(total_pages)


def load_cached_records(
    item_id: str, folder: Path | None = None
) -> tuple[dict[str, Any], dict[str, Any] | None] | None:
    folder = folder or current_dir()
    with open_db(folder, readonly=True) as conn:
        row = conn.execute(
            "SELECT detail_json, cost_json, icon_rel, icon_ok FROM items WHERE id=?",
            (item_id,),
        ).fetchone()
    if row is None or not row["detail_json"]:
        return None
    detail = json.loads(row["detail_json"])
    cost = json.loads(row["cost_json"]) if row["cost_json"] else None
    if row["icon_ok"] and row["icon_rel"]:
        detail["iconUrl"] = f"/api/icons/{row['icon_rel']}"
    else:
        detail.pop("iconUrl", None)
    return detail, cost


def cached_icon_bytes(icon_rel: str, folder: Path | None = None) -> bytes | None:
    folder = folder or current_dir()
    path = icons_dir(folder) / icon_rel.replace("\\", "/")
    if not path.is_file():
        return None
    data = path.read_bytes()
    if not data.startswith(PNG_MAGIC):
        return None
    return data


def cached_cost_status(folder: Path | None = None) -> dict[str, Any] | None:
    status = snapshot_status(folder or current_dir())
    payload = status.get("costStatus")
    return payload if isinstance(payload, dict) else None


def cached_capabilities(folder: Path | None = None) -> dict[str, Any] | None:
    status = snapshot_status(folder or current_dir())
    payload = status.get("capabilities")
    return payload if isinstance(payload, dict) else None


def lock_is_held(root: Path | None = None) -> bool:
    path = lock_path(root)
    if not path.is_file():
        return False
    try:
        pid = int(path.read_text(encoding="utf-8").strip().splitlines()[0])
    except (OSError, ValueError, IndexError):
        return True
    if pid <= 0:
        return True
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    except SystemError:
        return False
    return True


def acquire_lock(root: Path | None = None) -> Path:
    root = root or cache_dir()
    root.mkdir(parents=True, exist_ok=True)
    path = lock_path(root)
    if lock_is_held(root):
        raise RuntimeError("已有缓存任务在运行")
    if path.exists():
        try:
            path.unlink()
        except OSError:
            pass
    path.write_text(f"{os.getpid()}\n{utc_now()}\n", encoding="utf-8")
    return path


def release_lock(root: Path | None = None) -> None:
    path = lock_path(root)
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass


def _item_path(item_id: str) -> str:
    return item_id.split(":", 1)[1] if ":" in item_id else item_id


def _replace_tags(conn: sqlite3.Connection, item_id: str, tags: list[str]) -> None:
    conn.execute("DELETE FROM item_tags WHERE item_id=?", (item_id,))
    conn.executemany(
        "INSERT OR IGNORE INTO item_tags(item_id, tag) VALUES(?, ?)",
        [(item_id, tag) for tag in tags if tag],
    )


def _retry(label: str, fn, *, attempts: int = 3, delay: float = 0.4):
    last: Exception | None = None
    for i in range(attempts):
        try:
            return fn()
        except FusionError as e:
            last = e
            LOG.warning("%s 失败（%s/%s）：%s", label, i + 1, attempts, e)
            wait = delay * (i + 1)
            if "timed out" in str(e).lower() or "超时" in str(e):
                wait = max(wait, 2.0 * (i + 1))
            time.sleep(wait)
    assert last is not None
    raise last


def _existing_icon_ok(folder: Path, icon_rel: str | None) -> bool:
    if not icon_rel:
        return False
    path = icons_dir(folder) / icon_rel
    try:
        return path.is_file() and path.read_bytes().startswith(PNG_MAGIC)
    except OSError:
        return False


def _write_icon(folder: Path, icon_rel: str, data: bytes) -> None:
    dest = icons_dir(folder) / icon_rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def fallback_icon_png(item_id: str, size: int = 64) -> bytes:
    """Build a simple placeholder PNG when live item rendering hangs the client."""
    ns, _, path = item_id.partition(":")
    seed = sum(ord(ch) for ch in f"{ns}:{path}") or 1
    r = 60 + (seed * 37) % 140
    g = 60 + (seed * 17) % 140
    b = 60 + (seed * 53) % 140
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            edge = x < 2 or y < 2 or x >= size - 2 or y >= size - 2
            raw.extend((230, 230, 230, 255) if edge else (r, g, b, 255))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        PNG_MAGIC
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _png_chunk(b"IEND", b"")
    )


def _hung_icons(conn: sqlite3.Connection) -> set[str]:
    data = get_meta_json(conn, "hung_icons") or []
    if isinstance(data, list):
        return {str(x) for x in data if x}
    return set()


def _add_hung_icon(folder: Path, item_id: str) -> None:
    with open_db(folder) as conn:
        hung = sorted(_hung_icons(conn) | {item_id})
        set_meta(conn, "hung_icons", hung)
        conn.commit()


def _client_queries_alive(client: FusionClient) -> bool:
    try:
        client.get_item("minecraft:diamond")
        return True
    except FusionError:
        return False


def _is_timeout_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "timed out" in text or "超时" in text


def _require_ready(client: FusionClient, *, allow_incomplete_geo: bool) -> tuple[dict, dict]:
    caps = client.capabilities()
    cost_status = client.cost_status()
    tools = caps.get("tools") if isinstance(caps, dict) else {}
    items = tools.get("items") if isinstance(tools, dict) else None
    cost = tools.get("cost") if isinstance(tools, dict) else None
    icons = tools.get("icons") if isinstance(tools, dict) else None
    if not (isinstance(items, dict) and items.get("available")):
        raise RuntimeError("物品查询当前不可用，请确认已进入世界")
    if not (isinstance(cost, dict) and cost.get("available")) or not cost_status.get("ready"):
        raise RuntimeError("Complexity Analyzer 尚未就绪，请等待分析完成后再缓存")
    geo = cost_status.get("geo") if isinstance(cost_status.get("geo"), dict) else {}
    if not allow_incomplete_geo and geo.get("complete") is not True:
        raise RuntimeError(
            "GEO 扫描尚未完成"
            f"（phase={geo.get('phase')} progress={geo.get('progressPercent')}），"
            "请等待扫描完成后再缓存，以免分数缺少世界采样"
        )
    if not (isinstance(icons, dict) and icons.get("available")):
        raise RuntimeError("图标不可用：请使用客户端桥接 25610，专用服务端无法渲染物品图标")
    if caps.get("side") and str(caps.get("side")).upper() == "SERVER":
        raise RuntimeError("当前桥接是专用服务端，无法生成物品图标；请改用客户端 25610")
    return caps, cost_status


def _checkpoint_db(folder: Path) -> None:
    path = db_path(folder)
    if not path.is_file():
        return
    conn = sqlite3.connect(str(path), timeout=30.0)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.commit()
    finally:
        conn.close()


def _promote_staging(root: Path) -> None:
    staging = staging_dir(root)
    current = current_dir(root)
    backup = root / "previous"
    _checkpoint_db(staging)
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    last_error: Exception | None = None
    for attempt in range(8):
        try:
            if current.exists():
                if backup.exists():
                    shutil.rmtree(backup, ignore_errors=True)
                current.rename(backup)
            staging.rename(current)
            if backup.exists():
                shutil.rmtree(backup, ignore_errors=True)
            return
        except OSError as e:
            last_error = e
            LOG.warning("切换缓存目录失败（%s/8）：%s", attempt + 1, e)
            time.sleep(0.4 * (attempt + 1))
            if current.exists() and backup.exists() and not staging.exists():
                # rename succeeded for current→backup but staging→current failed midway
                try:
                    backup.rename(current)
                except OSError:
                    pass
    LOG.warning("目录重命名仍失败，改用复制：%s", last_error)
    if current.exists():
        shutil.rmtree(current, ignore_errors=True)
    shutil.copytree(staging, current)
    shutil.rmtree(staging, ignore_errors=True)


def run_cache_refresh(
    client: FusionClient,
    *,
    refresh: bool = False,
    resume: bool = True,
    allow_incomplete_geo: bool = False,
    root: Path | None = None,
    progress_every: int = 100,
) -> dict[str, Any]:
    """Dump a complete catalog snapshot into SQLite + PNG files.

    Writes to staging, then atomically promotes to current on success.
    """
    root = root or cache_dir()
    root.mkdir(parents=True, exist_ok=True)
    acquire_lock(root)
    staging = staging_dir(root)
    try:
        staging_status = snapshot_status(staging)
        can_resume = (
            resume
            and not refresh
            and staging_status.get("present")
            and staging_status.get("status") in (STATUS_RUNNING, STATUS_FAILED)
            and staging_status.get("expectedCount", 0) > 0
        )
        if refresh or not can_resume:
            if staging.exists():
                shutil.rmtree(staging)
            staging.mkdir(parents=True, exist_ok=True)
            can_resume = False

        caps, cost_status = _require_ready(
            client, allow_incomplete_geo=allow_incomplete_geo
        )
        geo = cost_status.get("geo") if isinstance(cost_status.get("geo"), dict) else {}

        with open_db(staging) as conn:
            if not can_resume:
                set_meta(conn, "status", STATUS_RUNNING)
                set_meta(conn, "phase", "listing")
                set_meta(conn, "started_at", utc_now())
                set_meta(conn, "finished_at", None)
                set_meta(conn, "error", None)
                set_meta(conn, "bridge_url", client.base_url)
                set_meta(conn, "side", caps.get("side"))
                set_meta(conn, "mod_version", caps.get("modVersion") or caps.get("version"))
                set_meta(conn, "capabilities_json", caps)
                set_meta(conn, "cost_status_json", cost_status)
                set_meta(conn, "ca_ready", bool(cost_status.get("ready")))
                set_meta(conn, "geo_complete", bool(geo.get("complete")))
                set_meta(conn, "geo_phase", geo.get("phase"))
                set_meta(conn, "geo_progress", geo.get("progressPercent"))
                conn.commit()

                LOG.info("开始拉取物品列表…")
                summaries = collect_unique_item_summaries(client)
                if not summaries:
                    raise RuntimeError("物品列表为空，取消缓存")
                conn.execute("DELETE FROM item_tags")
                conn.execute("DELETE FROM items")
                for idx, summary in enumerate(summaries):
                    item_id = str(summary.get("id") or "")
                    if not item_id:
                        continue
                    icon_rel = item_id_to_icon_rel(item_id)
                    conn.execute(
                        """
                        INSERT INTO items(
                            id, sort_index, path, display_name, mod_id, icon_url, icon_rel, list_ok
                        ) VALUES(?, ?, ?, ?, ?, ?, ?, 1)
                        """,
                        (
                            item_id,
                            idx,
                            _item_path(item_id),
                            summary.get("displayName") or item_id,
                            summary.get("modId"),
                            summary.get("iconUrl"),
                            icon_rel,
                        ),
                    )
                set_meta(conn, "expected_count", len(summaries))
                set_meta(conn, "phase", "fetching")
                conn.commit()
                LOG.info("列表完成：%s 项", len(summaries))
            else:
                set_meta(conn, "status", STATUS_RUNNING)
                set_meta(conn, "phase", "fetching")
                set_meta(conn, "error", None)
                conn.commit()
                LOG.info(
                    "续跑未完成缓存：已有 %s/%s",
                    staging_status.get("processedCount"),
                    staging_status.get("expectedCount"),
                )

            pending = conn.execute(
                """
                SELECT id, icon_rel, icon_url, detail_ok, cost_ok, icon_ok
                FROM items
                WHERE detail_ok=0 OR cost_ok=0 OR icon_ok=0
                ORDER BY sort_index
                """
            ).fetchall()

        total_pending = len(pending)
        LOG.info("待拉取详情/分数/图标：%s 项", total_pending)
        done = 0
        failed_icons: list[str] = []
        for row in pending:
            item_id = row["id"]
            icon_rel = row["icon_rel"] or item_id_to_icon_rel(item_id)
            detail = None
            cost = None
            with open_db(staging) as conn:
                current = conn.execute(
                    "SELECT detail_ok, cost_ok, icon_ok, detail_json, cost_json FROM items WHERE id=?",
                    (item_id,),
                ).fetchone()
            need_detail = not current["detail_ok"]
            need_cost = not current["cost_ok"]
            need_icon = not current["icon_ok"]

            try:
                if need_detail:
                    detail = _retry(f"items.get {item_id}", lambda: client.get_item(item_id))
                else:
                    detail = json.loads(current["detail_json"])
                if need_cost:
                    cost = _retry(f"cost.get {item_id}", lambda: client.get_cost(item_id))
                else:
                    cost = json.loads(current["cost_json"]) if current["cost_json"] else None
            except FusionError as e:
                if _is_timeout_error(e) and not _client_queries_alive(client):
                    raise RuntimeError(
                        f"查询 {item_id} 时客户端线程无响应。请重启游戏后再续跑。"
                    ) from e
                raise

            icon_error = None
            icon_ok = 0
            with open_db(staging, readonly=True) as conn:
                hung_icons = _hung_icons(conn)
            if need_icon:
                if _existing_icon_ok(staging, icon_rel):
                    icon_ok = 1
                elif item_id in hung_icons and icon_rel:
                    _write_icon(staging, icon_rel, fallback_icon_png(item_id))
                    icon_ok = 1
                    icon_error = "live render hung client; used fallback icon"
                    LOG.warning("跳过会卡住客户端的图标渲染，改用占位图：%s", item_id)
                elif not icon_rel:
                    icon_error = "无法从图标 ID 生成路径"
                    failed_icons.append(item_id)
                else:
                    try:
                        png, _hdrs = client.fetch_icon_png(icon_rel)
                        if not png.startswith(PNG_MAGIC):
                            raise FusionError(f"图标不是 PNG：{item_id}")
                        _write_icon(staging, icon_rel, png)
                        icon_ok = 1
                        time.sleep(0.015)
                    except FusionError as e:
                        icon_error = str(e)
                        if _is_timeout_error(e) and not _client_queries_alive(client):
                            _add_hung_icon(staging, item_id)
                            raise RuntimeError(
                                f"渲染 {item_id} 图标后客户端查询线程无响应。"
                                "请重启游戏后再续跑；该物品会被跳过实时渲染并改用占位图。"
                            ) from e
                        failed_icons.append(item_id)
                        LOG.warning("图标暂缓，稍后重试：%s（%s）", item_id, icon_error)
            else:
                icon_ok = 1

            tags = list(detail.get("tags") or []) if isinstance(detail, dict) else []
            with open_db(staging) as conn:
                conn.execute(
                    """
                    UPDATE items SET
                        display_name=?,
                        mod_id=?,
                        mod_name=?,
                        tags_json=?,
                        creative_tabs_json=?,
                        icon_url=COALESCE(?, icon_url),
                        icon_rel=?,
                        detail_json=?,
                        cost_json=?,
                        detail_ok=1,
                        cost_ok=1,
                        icon_ok=?,
                        icon_error=?
                    WHERE id=?
                    """,
                    (
                        (detail or {}).get("displayName") or item_id,
                        (detail or {}).get("modId"),
                        (detail or {}).get("modName"),
                        json.dumps(tags, ensure_ascii=False),
                        json.dumps((detail or {}).get("creativeTabs") or [], ensure_ascii=False),
                        (detail or {}).get("iconUrl"),
                        icon_rel,
                        json.dumps(detail, ensure_ascii=False),
                        json.dumps(cost, ensure_ascii=False) if cost is not None else None,
                        icon_ok,
                        icon_error,
                        item_id,
                    ),
                )
                if need_detail:
                    _replace_tags(conn, item_id, tags)
                conn.commit()

            done += 1
            if done % progress_every == 0 or done == total_pending:
                LOG.info("缓存进度 %s/%s（本轮待处理） item=%s", done, total_pending, item_id)
                with open_db(staging) as conn:
                    set_meta(conn, "processed_count", done)
                    conn.commit()

        if failed_icons:
            LOG.info("开始重试失败图标：%s 项", len(failed_icons))
            still_failed: list[str] = []
            for item_id in failed_icons:
                icon_rel = item_id_to_icon_rel(item_id)
                if _existing_icon_ok(staging, icon_rel):
                    with open_db(staging) as conn:
                        conn.execute(
                            "UPDATE items SET icon_ok=1, icon_error=NULL WHERE id=?",
                            (item_id,),
                        )
                        conn.commit()
                    continue
                try:
                    if not icon_rel:
                        raise FusionError(f"无法生成图标路径：{item_id}")
                    with open_db(staging, readonly=True) as conn:
                        hung_icons = _hung_icons(conn)
                    if item_id in hung_icons:
                        png = fallback_icon_png(item_id)
                    else:
                        png, _hdrs = _retry(
                            f"icon-retry {item_id}",
                            lambda rel=icon_rel: client.fetch_icon_png(rel),
                            attempts=2,
                            delay=1.5,
                        )
                    if not png.startswith(PNG_MAGIC):
                        raise FusionError(f"图标不是 PNG：{item_id}")
                    _write_icon(staging, icon_rel, png)
                    with open_db(staging) as conn:
                        conn.execute(
                            "UPDATE items SET icon_ok=1, icon_error=NULL, icon_rel=? WHERE id=?",
                            (icon_rel, item_id),
                        )
                        conn.commit()
                    time.sleep(0.05)
                except FusionError as e:
                    still_failed.append(item_id)
                    LOG.warning("图标重试仍失败：%s（%s）", item_id, e)
            if still_failed:
                raise RuntimeError(
                    "图标拉取失败，已保留暂存以便续跑："
                    + ", ".join(still_failed[:8])
                    + ("…" if len(still_failed) > 8 else "")
                )

        with open_db(staging) as conn:
            set_meta(conn, "phase", "validating")
            conn.commit()
            expected = _int_meta(conn, "expected_count")
            item_count = conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"]
            detail_ok = conn.execute(
                "SELECT COUNT(*) AS n FROM items WHERE detail_ok=1"
            ).fetchone()["n"]
            cost_ok = conn.execute(
                "SELECT COUNT(*) AS n FROM items WHERE cost_ok=1"
            ).fetchone()["n"]
            icon_ok = conn.execute(
                "SELECT COUNT(*) AS n FROM items WHERE icon_ok=1"
            ).fetchone()["n"]
            missing_icon_files = 0
            for rec in conn.execute(
                "SELECT id, icon_rel FROM items WHERE icon_ok=1"
            ).fetchall():
                rel = rec["icon_rel"]
                path = icons_dir(staging) / rel if rel else None
                if path is None or not path.is_file() or not path.read_bytes().startswith(PNG_MAGIC):
                    missing_icon_files += 1
            if not (
                expected > 0
                and item_count == expected
                and detail_ok == expected
                and cost_ok == expected
                and icon_ok == expected
                and missing_icon_files == 0
            ):
                raise RuntimeError(
                    "缓存校验失败："
                    f" expected={expected} items={item_count} detail={detail_ok}"
                    f" cost={cost_ok} icon={icon_ok} missingIconFiles={missing_icon_files}"
                )
            set_meta(conn, "status", STATUS_COMPLETE)
            set_meta(conn, "phase", "complete")
            set_meta(conn, "finished_at", utc_now())
            set_meta(conn, "error", None)
            set_meta(conn, "processed_count", expected)
            conn.commit()

        _checkpoint_db(staging)
        _promote_staging(root)
        result = cache_overview(root)
        LOG.info(
            "缓存完成：%s 项，写入 %s",
            result["current"].get("itemCount"),
            current_dir(root),
        )
        return result
    except Exception as e:
        LOG.exception("缓存失败：%s", e)
        try:
            if db_path(staging).is_file():
                with open_db(staging) as conn:
                    set_meta(conn, "status", STATUS_FAILED)
                    set_meta(conn, "error", str(e))
                    conn.commit()
        except Exception:
            pass
        raise
    finally:
        release_lock(root)


def live_search_fallback(
    client: FusionClient, parsed: JeiQuery, page: int, page_size: int
) -> tuple[list[dict[str, Any]], int, int]:
    unique_items = collect_unique_item_summaries(
        client,
        query=parsed.query,
        namespace=parsed.namespace,
        tag=parsed.tag,
    )
    return paginate_items(unique_items, page, page_size)
