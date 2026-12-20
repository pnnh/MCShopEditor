"""Filesystem library of editable .shop files under data/shops."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shop_codec import (
    ShopCodecError,
    apply_document,
    document_summary,
    dump_shop_nbt,
    load_shop_nbt,
    new_shop_nbt,
    shop_to_document,
    validate_document,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SHOPS_DIR = ROOT / "data" / "shops"
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class ShopLibraryError(ValueError):
    """Invalid shop id or library operation."""


def shops_dir() -> Path:
    path = DEFAULT_SHOPS_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def normalize_shop_id(raw: str) -> str:
    text = (raw or "").strip()
    if text.lower().endswith(".shop"):
        text = text[: -len(".shop")]
    text = text.strip().strip(".")
    if not text or text in {".", ".."}:
        raise ShopLibraryError("商店文件名无效")
    if _UNSAFE.search(text) or "/" in text or "\\" in text:
        raise ShopLibraryError("商店文件名含有非法字符")
    if len(text) > 80:
        raise ShopLibraryError("商店文件名过长")
    return text


def shop_path(shop_id: str) -> Path:
    sid = normalize_shop_id(shop_id)
    path = (shops_dir() / f"{sid}.shop").resolve()
    root = shops_dir().resolve()
    if path.parent != root:
        raise ShopLibraryError("商店路径越界")
    return path


def _mtime_iso(path: Path) -> str:
    stamp = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return stamp.replace(microsecond=0).isoformat()


def _read_document(path: Path) -> dict[str, Any]:
    shop = load_shop_nbt(str(path))
    return shop_to_document(shop)


def list_shops() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(shops_dir().glob("*.shop"), key=lambda p: p.name.lower()):
        item: dict[str, Any] = {
            "id": path.stem,
            "filename": path.name,
            "size": path.stat().st_size,
            "updatedAt": _mtime_iso(path),
            "ok": True,
        }
        try:
            summary = document_summary(_read_document(path))
            item.update(summary)
        except ShopCodecError as e:
            item["ok"] = False
            item["error"] = str(e)
            item["name"] = path.stem
            item["categoryCount"] = 0
            item["merchantCount"] = 0
        rows.append(item)
    return rows


def create_shop(*, shop_id: str, name: str | None = None) -> dict[str, Any]:
    path = shop_path(shop_id)
    if path.exists():
        raise ShopLibraryError(f"商店已存在：{path.stem}")
    shop = new_shop_nbt(name=(name or path.stem).strip() or path.stem)
    path.write_bytes(dump_shop_nbt(shop))
    return load_shop(path.stem)


def load_shop(shop_id: str) -> dict[str, Any]:
    path = shop_path(shop_id)
    if not path.is_file():
        raise FileNotFoundError(shop_id)
    document = _read_document(path)
    document["id"] = path.stem
    document["filename"] = path.name
    document["updatedAt"] = _mtime_iso(path)
    return document


def save_shop(shop_id: str, document: dict[str, Any]) -> dict[str, Any]:
    path = shop_path(shop_id)
    if not path.is_file():
        raise FileNotFoundError(shop_id)
    errors = validate_document(document)
    if errors:
        raise ShopCodecError("；".join(errors))
    original = load_shop_nbt(str(path))
    updated = apply_document(original, document)
    path.write_bytes(dump_shop_nbt(updated))
    return load_shop(path.stem)


def delete_shop(shop_id: str) -> None:
    path = shop_path(shop_id)
    if not path.is_file():
        raise FileNotFoundError(shop_id)
    path.unlink()


def import_shop_bytes(
    data: bytes,
    *,
    shop_id: str,
    overwrite: bool = False,
) -> dict[str, Any]:
    if not data:
        raise ShopCodecError("上传文件为空")
    shop = load_shop_nbt(data)
    document = shop_to_document(shop)
    errors = validate_document(document)
    # Imported shops may contain empty default categories; still require parseable structure.
    if any("格式无效" in e or e.startswith("无法") for e in errors):
        raise ShopCodecError("；".join(errors))
    path = shop_path(shop_id)
    if path.exists() and not overwrite:
        raise ShopLibraryError(f"商店已存在：{path.stem}")
    path.write_bytes(dump_shop_nbt(shop))
    return load_shop(path.stem)


def shop_file_bytes(shop_id: str) -> tuple[Path, bytes]:
    path = shop_path(shop_id)
    if not path.is_file():
        raise FileNotFoundError(shop_id)
    return path, path.read_bytes()
