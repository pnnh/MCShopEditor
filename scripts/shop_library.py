"""Filesystem library of editable .shop files under data/shops."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from catalog import load_pricing_config
from shop_codec import (
    SHOP_TYPE_CURRENCY,
    TRADE_BUY_SHORT,
    TRADE_SELL_SHORT,
    ShopCodecError,
    apply_document,
    document_summary,
    dump_shop_nbt,
    load_shop_nbt,
    new_shop_nbt,
    shop_to_document,
    shop_type_short,
    trade_type_short,
    validate_document,
)
from shop_nbt import EXCHANGE_CATEGORY_NAME, exchange_category_document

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


def current_denoms() -> tuple[Any, ...]:
    return tuple(load_pricing_config().denoms)


def exchange_category_for_config(
    *,
    category_id: str | None = None,
    previous_merchants: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return exchange_category_document(
        current_denoms(),
        category_id=category_id,
        previous_merchants=previous_merchants,
    )


def sync_exchange_category(document: dict[str, Any]) -> dict[str, Any]:
    cats = document.get("categoryInfos")
    if not isinstance(cats, list):
        return document
    for cat in cats:
        if not isinstance(cat, dict):
            continue
        if str(cat.get("name") or "").strip() != EXCHANGE_CATEGORY_NAME:
            cat["reserved"] = False
            continue
        synced = exchange_category_for_config(
            category_id=str(cat.get("id") or "") or None,
            previous_merchants=list(cat.get("merchants") or []),
        )
        cat.update(synced)
    return document


def save_shop(shop_id: str, document: dict[str, Any]) -> dict[str, Any]:
    path = shop_path(shop_id)
    if not path.is_file():
        raise FileNotFoundError(shop_id)
    sync_exchange_category(document)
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


def append_currency_merchants(
    shop_id: str,
    *,
    category_id: str,
    item_id: str,
    trades: list[dict[str, Any]],
    count: int = 1,
    stock: int = 99999,
) -> dict[str, Any]:
    """Append buy/sell currency merchants for one item. Skip existing item+direction."""
    item_id = (item_id or "").strip()
    if not item_id or ":" not in item_id:
        raise ShopLibraryError("物品 ID 须为 namespace:path 形式")
    if count < 1:
        raise ShopLibraryError("物品数量须 ≥ 1")
    if not isinstance(trades, list) or not trades:
        raise ShopLibraryError("请至少选择一种交易方向")

    normalized: list[tuple[str, float]] = []
    seen_trades: set[str] = set()
    for row in trades:
        if not isinstance(row, dict):
            raise ShopLibraryError("交易方向格式无效")
        trade = trade_type_short(row.get("tradeType"))
        if trade not in (TRADE_BUY_SHORT, TRADE_SELL_SHORT):
            raise ShopLibraryError("交易方向无效")
        if trade in seen_trades:
            continue
        try:
            money = float(row.get("money"))
        except (TypeError, ValueError) as e:
            raise ShopLibraryError("价格无效") from e
        if money < 0:
            raise ShopLibraryError("价格不能为负数")
        seen_trades.add(trade)
        normalized.append((trade, money))
    if not normalized:
        raise ShopLibraryError("请至少选择一种交易方向")

    document = load_shop(shop_id)
    category = next(
        (cat for cat in document.get("categoryInfos") or [] if cat.get("id") == category_id),
        None,
    )
    if category is None:
        raise ShopLibraryError("分类不存在")
    if shop_type_short(category.get("shopType")) != SHOP_TYPE_CURRENCY:
        raise ShopLibraryError("只能加入通用货币分类")
    if str(category.get("name") or "").strip() == EXCHANGE_CATEGORY_NAME:
        raise ShopLibraryError("货币兑换分类不可手动添加商品")

    existing = {
        (
            str((merchant.get("itemResult") or {}).get("id") or ""),
            trade_type_short(merchant.get("tradeType")),
        )
        for merchant in category.get("merchants") or []
    }
    added: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for trade, money in normalized:
        key = (item_id, trade)
        if key in existing:
            skipped.append({"itemId": item_id, "tradeType": trade, "reason": "该分类已有相同商品"})
            continue
        merchant = {
            "id": str(uuid.uuid4()),
            "tradeType": trade,
            "money": money,
            "stock": stock,
            "itemResult": {"id": item_id, "count": count},
            "itemA": None,
            "itemB": None,
        }
        category.setdefault("merchants", []).append(merchant)
        existing.add(key)
        added.append({"id": merchant["id"], "tradeType": trade, "money": money})

    saved = save_shop(shop_id, document) if added else document
    saved["added"] = added
    saved["skipped"] = skipped
    return saved
