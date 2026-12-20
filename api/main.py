"""FastAPI service wrapping scripts/catalog + MCFusionAgent bridge / local cache / .shop library."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from catalog import (  # noqa: E402
    JeiQuery,
    collect_unique_item_summaries,
    enrich_item,
    enrich_records,
    load_pricing_config,
    paginate_items,
    parse_jei_query,
)
from catalog_cache import (  # noqa: E402
    cache_dir,
    cache_overview,
    cached_icon_bytes,
    current_is_complete,
    load_cached_records,
    search_cached_items,
)
from fusion_client import (  # noqa: E402
    FusionClient,
    FusionConnectionError,
    FusionError,
    FusionRpcError,
)
from icons import public_icon_url, validate_icon_rel  # noqa: E402
from shop_codec import ShopCodecError  # noqa: E402
from shop_library import (  # noqa: E402
    ShopLibraryError,
    append_currency_merchants,
    create_shop,
    delete_shop,
    exchange_category_for_config,
    import_shop_bytes,
    list_shops,
    load_shop,
    save_shop,
    shop_file_bytes,
    shops_dir,
)

app = FastAPI(title="MCShopEditor API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_pricing = None
_LIST_CACHE_TTL_SEC = 20.0
_LIST_CACHE_MAX = 32
_list_cache: dict[tuple[str | None, str | None, str | None], tuple[float, list[dict[str, Any]]]] = {}
_refresh_proc: subprocess.Popen[Any] | None = None


def _unique_list_for_query(client: FusionClient, parsed: JeiQuery) -> list[dict[str, Any]]:
    """Cache unique JEI matches briefly so paging does not rescan every request."""
    key = (parsed.query, parsed.namespace, parsed.tag)
    now = time.monotonic()
    hit = _list_cache.get(key)
    if hit and now - hit[0] < _LIST_CACHE_TTL_SEC:
        return hit[1]
    items = collect_unique_item_summaries(
        client,
        query=parsed.query,
        namespace=parsed.namespace,
        tag=parsed.tag,
    )
    _list_cache[key] = (now, items)
    if len(_list_cache) > _LIST_CACHE_MAX:
        oldest = min(_list_cache, key=lambda k: _list_cache[k][0])
        del _list_cache[oldest]
    return items


def get_pricing():
    global _pricing
    if _pricing is None:
        _pricing = load_pricing_config()
    return _pricing


def try_client(*, timeout: float | None = None) -> FusionClient | None:
    try:
        client = FusionClient.from_args()
    except FusionError:
        return None
    if timeout is not None:
        client.timeout = timeout
    return client


def get_client() -> FusionClient:
    try:
        return FusionClient.from_args()
    except FusionError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e


def raise_bridge(exc: Exception) -> None:
    if isinstance(exc, FusionConnectionError):
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if isinstance(exc, FusionRpcError):
        msg = str(exc)
        code = 502
        if "鉴权" in msg or "401" in msg or "403" in msg or "UNAUTHORIZED" in msg:
            code = 401
        if "不存在" in msg or "404" in msg:
            code = 404
        if "不可用" in msg or "503" in msg:
            code = 503
        raise HTTPException(status_code=code, detail=msg) from exc
    if isinstance(exc, FusionError):
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    raise HTTPException(status_code=500, detail=str(exc)) from exc


def with_public_icon(item: dict[str, Any]) -> dict[str, Any]:
    """Copy item and rewrite bridge iconUrl → /api/icons/... for the browser."""
    out = dict(item)
    raw = out.get("iconUrl")
    if isinstance(raw, str) and raw.startswith("/api/icons/"):
        return out
    proxied = public_icon_url(icon_url=raw, item_id=out.get("id"))
    if proxied:
        out["iconUrl"] = proxied
    else:
        out.pop("iconUrl", None)
    return out


def _probe_bridge() -> dict[str, Any]:
    if _refresh_running():
        return {
            "reachable": False,
            "error": "正在写入本地缓存，暂缓探测桥接",
            "iconsAvailable": False,
        }
    client = try_client(timeout=5.0)
    if client is None:
        return {
            "reachable": False,
            "error": "缺少 MCFUSION_TOKEN 或无法创建桥接客户端",
            "iconsAvailable": False,
        }
    out: dict[str, Any] = {"url": client.base_url, "reachable": False}
    try:
        caps = client.capabilities()
        tools = caps.get("tools") or {}
        icons = tools.get("icons") if isinstance(tools, dict) else None
        out["reachable"] = True
        out["capabilities"] = {
            "tools": tools,
            "side": caps.get("side"),
            "modVersion": caps.get("modVersion") or caps.get("version"),
        }
        out["iconsAvailable"] = bool(isinstance(icons, dict) and icons.get("available"))
        try:
            cost_status = client.cost_status()
        except FusionError:
            cost_status = None
        if isinstance(cost_status, dict):
            geo = cost_status.get("geo") if isinstance(cost_status.get("geo"), dict) else {}
            out["cost"] = {
                "ready": cost_status.get("ready"),
                "geoComplete": geo.get("complete"),
                "geoScanning": geo.get("scanning"),
                "geoPhase": geo.get("phase"),
                "geoProgress": geo.get("progressPercent"),
            }
    except FusionError as e:
        out = {"url": client.base_url, "reachable": False, "error": str(e), "iconsAvailable": False}
    except Exception as e:
        out = {"url": client.base_url, "reachable": False, "error": str(e), "iconsAvailable": False}
    return out


def _refresh_running() -> bool:
    global _refresh_proc
    if _refresh_proc is not None and _refresh_proc.poll() is None:
        return True
    return bool(cache_overview().get("running"))


@app.get("/api/health")
def health() -> dict[str, Any]:
    overview = cache_overview()
    current = overview.get("current") or {}
    readable = bool(overview.get("readable"))
    out: dict[str, Any] = {
        "ok": True,
        "service": "mcshopeditor-api",
        "source": "sqlite" if readable else "live",
        "cache": overview,
        "bridge": _probe_bridge(),
    }
    if readable:
        out["bridge"]["iconsAvailable"] = True
        if current.get("geoComplete") is not None:
            cost = dict(out["bridge"].get("cost") or {})
            cost.setdefault("ready", current.get("caReady"))
            cost.setdefault("geoComplete", current.get("geoComplete"))
            cost.setdefault("geoPhase", current.get("geoPhase"))
            cost.setdefault("geoProgress", current.get("geoProgress"))
            out["bridge"]["cost"] = cost
    return out


@app.get("/api/cache/status")
def cache_status() -> dict[str, Any]:
    overview = cache_overview()
    overview["running"] = _refresh_running()
    return overview


@app.post("/api/cache/refresh")
def cache_refresh() -> dict[str, Any]:
    """Start initial dump or full refresh. Requires a live client bridge."""
    global _refresh_proc
    if _refresh_running():
        raise HTTPException(status_code=409, detail="缓存任务已在运行")
    if try_client() is None:
        raise HTTPException(
            status_code=503,
            detail="更新缓存需要游戏客户端桥接和 MCFUSION_TOKEN",
        )
    log_dir = cache_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "refresh.log"
    cmd = [sys.executable, str(SCRIPTS / "cache_catalog.py")]
    if current_is_complete():
        cmd.append("--refresh")
    env = os.environ.copy()
    already_complete = current_is_complete()
    try:
        with open(log_file, "a", encoding="utf-8") as log_fp:
            _refresh_proc = subprocess.Popen(
                cmd,
                cwd=str(ROOT),
                env=env,
                stdout=log_fp,
                stderr=subprocess.STDOUT,
            )
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"无法启动缓存任务：{e}") from e
    return {
        "started": True,
        "pid": _refresh_proc.pid,
        "refresh": already_complete,
        "log": str(log_file),
        "cache": cache_overview(),
    }


@app.get("/api/config/pricing")
def pricing_config() -> dict[str, Any]:
    """Public pricing knobs for Web preview (no secrets)."""
    cfg = get_pricing()
    return {
        "scale": cfg.scale,
        "min_vss": cfg.min_vss,
        "fee": cfg.fee,
        "sell_prefer_low": cfg.sell_prefer_low,
        "min_scale": 1.0,
        "max_scale": 1000.0,
        "preset_scales": [1, 5, 10, 20, 50, 100],
        "denominations": [
            {"id": d.id, "kind": d.kind, "value": d.value, "aliases": list(d.aliases)}
            for d in cfg.denoms
        ],
    }


@app.get("/api/config/exchange")
def exchange_config() -> dict[str, Any]:
    """Reserved 货币兑换 category generated from config denominations."""
    return exchange_category_for_config()


@app.get("/api/items")
def list_items(
    q: str | None = Query(None, description="JEI-like search: text, @mod, #tag"),
    page: int = Query(0, ge=0),
    page_size: int = Query(64, ge=1, le=256, alias="pageSize"),
) -> dict[str, Any]:
    parsed = parse_jei_query(q)
    if current_is_complete():
        page_items, total, total_pages = search_cached_items(
            parsed, page=page, page_size=page_size
        )
        return {
            "items": [with_public_icon(it) for it in page_items],
            "page": page,
            "pageSize": page_size,
            "total": total,
            "totalPages": total_pages,
            "source": "sqlite",
            "parsedQuery": {
                "query": parsed.query,
                "namespace": parsed.namespace,
                "tag": parsed.tag,
            },
        }

    client = get_client()
    try:
        unique_items = _unique_list_for_query(client, parsed)
    except (FusionConnectionError, FusionRpcError, FusionError) as e:
        raise_bridge(e)
        raise  # pragma: no cover

    page_items, total, total_pages = paginate_items(unique_items, page, page_size)
    return {
        "items": [
            with_public_icon(
                {
                    "id": it.get("id"),
                    "displayName": it.get("displayName"),
                    "modId": it.get("modId"),
                    "iconUrl": it.get("iconUrl"),
                }
            )
            for it in page_items
        ],
        "page": page,
        "pageSize": page_size,
        "total": total,
        "totalPages": total_pages,
        "source": "live",
        "parsedQuery": {
            "query": parsed.query,
            "namespace": parsed.namespace,
            "tag": parsed.tag,
        },
    }


@app.get("/api/icons/{icon_path:path}")
def get_icon(icon_path: str) -> Response:
    """Serve cached PNG first; otherwise proxy the live bridge."""
    try:
        rel = validate_icon_rel(icon_path)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    cached = cached_icon_bytes(rel)
    if cached:
        return Response(
            content=cached,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )
    if current_is_complete():
        raise HTTPException(status_code=404, detail=f"缓存中没有图标：{rel}")

    client = get_client()
    try:
        body, hdrs = client.fetch_icon_png(rel)
    except (FusionConnectionError, FusionRpcError, FusionError) as e:
        raise_bridge(e)
        raise  # pragma: no cover

    return Response(
        content=body,
        media_type=hdrs.get("content-type") or "image/png",
        headers={
            "Cache-Control": hdrs.get("cache-control") or "public, max-age=86400",
        },
    )


@app.get("/api/items/{item_id:path}")
def get_item_detail(item_id: str) -> dict[str, Any]:
    """Return enriched item with price/category suggestions.

    item_id may contain a colon (minecraft:diamond); path converter keeps it.
    """
    item_id = item_id.strip()
    if not item_id or ":" not in item_id:
        raise HTTPException(
            status_code=400,
            detail="物品 ID 须为 namespace:path 形式，例如 minecraft:diamond",
        )

    cfg = get_pricing()
    if current_is_complete():
        loaded = load_cached_records(item_id)
        if loaded is None:
            raise HTTPException(status_code=404, detail=f"未找到物品：{item_id}")
        detail, cost = loaded
        row = enrich_records(
            item_id,
            detail,
            cost,
            cfg,
            skip_excluded=False,
            require_cost=False,
        )
        if row is None:
            raise HTTPException(status_code=404, detail=f"未找到物品：{item_id}")
        out = with_public_icon(row)
        out["source"] = "sqlite"
        return out

    client = get_client()
    try:
        row = enrich_item(
            client,
            item_id,
            cfg,
            skip_excluded=False,
            require_cost=False,
        )
    except (FusionConnectionError, FusionRpcError, FusionError) as e:
        raise_bridge(e)
        raise  # pragma: no cover

    if row is None:
        raise HTTPException(status_code=404, detail=f"未找到物品：{item_id}")
    out = with_public_icon(row)
    out["source"] = "live"
    return out


def _raise_shop_error(exc: Exception) -> None:
    if isinstance(exc, FileNotFoundError):
        raise HTTPException(status_code=404, detail="商店不存在") from exc
    if isinstance(exc, (ShopLibraryError, ShopCodecError)):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise exc


@app.get("/api/shops")
def shops_list() -> dict[str, Any]:
    shops_dir()
    return {"dir": str(shops_dir()), "shops": list_shops()}


@app.post("/api/shops")
def shops_create(payload: dict[str, Any]) -> dict[str, Any]:
    shop_id = str(payload.get("id") or payload.get("filename") or "").strip()
    name = str(payload.get("name") or "").strip() or None
    if not shop_id:
        raise HTTPException(status_code=400, detail="请提供商店文件名")
    try:
        return create_shop(shop_id=shop_id, name=name)
    except (ShopLibraryError, ShopCodecError, FileNotFoundError) as e:
        _raise_shop_error(e)
        raise  # pragma: no cover


@app.post("/api/shops/upload")
async def shops_upload(
    request: Request,
    filename: str = Query(..., description="上传后的商店文件名"),
    overwrite: bool = Query(False),
) -> dict[str, Any]:
    data = await request.body()
    try:
        return import_shop_bytes(data, shop_id=filename, overwrite=overwrite)
    except (ShopLibraryError, ShopCodecError, FileNotFoundError) as e:
        _raise_shop_error(e)
        raise  # pragma: no cover


@app.get("/api/shops/{shop_id}")
def shops_get(shop_id: str) -> dict[str, Any]:
    try:
        return load_shop(shop_id)
    except (ShopLibraryError, ShopCodecError, FileNotFoundError) as e:
        _raise_shop_error(e)
        raise  # pragma: no cover


@app.put("/api/shops/{shop_id}")
def shops_save(shop_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return save_shop(shop_id, payload)
    except (ShopLibraryError, ShopCodecError, FileNotFoundError) as e:
        _raise_shop_error(e)
        raise  # pragma: no cover


@app.post("/api/shops/{shop_id}/merchants")
def shops_append_merchants(shop_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    category_id = str(payload.get("categoryId") or "").strip()
    item_id = str(payload.get("itemId") or "").strip()
    trades = payload.get("trades")
    count = payload.get("count", 1)
    try:
        count_n = int(count)
    except (TypeError, ValueError) as e:
        raise HTTPException(status_code=400, detail="物品数量无效") from e
    if not category_id:
        raise HTTPException(status_code=400, detail="请选择分类")
    if not isinstance(trades, list):
        raise HTTPException(status_code=400, detail="请至少选择一种交易方向")
    try:
        return append_currency_merchants(
            shop_id,
            category_id=category_id,
            item_id=item_id,
            trades=trades,
            count=count_n,
        )
    except (ShopLibraryError, ShopCodecError, FileNotFoundError) as e:
        _raise_shop_error(e)
        raise  # pragma: no cover


@app.get("/api/shops/{shop_id}/download")
def shops_download(shop_id: str) -> FileResponse:
    try:
        path, _data = shop_file_bytes(shop_id)
    except (ShopLibraryError, ShopCodecError, FileNotFoundError) as e:
        _raise_shop_error(e)
        raise  # pragma: no cover
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename=path.name,
    )


@app.delete("/api/shops/{shop_id}")
def shops_delete(shop_id: str) -> dict[str, Any]:
    try:
        delete_shop(shop_id)
    except (ShopLibraryError, ShopCodecError, FileNotFoundError) as e:
        _raise_shop_error(e)
        raise  # pragma: no cover
    return {"deleted": True, "id": shop_id}
