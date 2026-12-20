"""Round-trip ViScriptShop .shop NBT to an editable JSON document.

Known editor fields are projected for the Web UI. Unknown or advanced fields stay
on the original NBT compounds and are written back unchanged.
"""

from __future__ import annotations

import copy
import gzip
import io
import uuid
from typing import Any

import nbtlib
from nbtlib.tag import Byte, Compound, Double, Int, String

from shop_nbt import (
    EXCHANGE_CATEGORY_NAME,
    SHOP_BARTER,
    SHOP_CURRENCY,
    TRADE_BUY,
    TRADE_SELL,
    make_category,
    make_currency_merchant,
    make_merchant,
)

SHOP_TYPE_CURRENCY = "currency"
SHOP_TYPE_BARTER = "item_for_item"
TRADE_BUY_SHORT = "buy"
TRADE_SELL_SHORT = "sell"

_SHOP_TYPE_TO_NBT = {
    SHOP_TYPE_CURRENCY: SHOP_CURRENCY,
    SHOP_TYPE_BARTER: SHOP_BARTER,
    SHOP_CURRENCY: SHOP_CURRENCY,
    SHOP_BARTER: SHOP_BARTER,
}
_TRADE_TO_NBT = {
    TRADE_BUY_SHORT: TRADE_BUY,
    TRADE_SELL_SHORT: TRADE_SELL,
    TRADE_BUY: TRADE_BUY,
    TRADE_SELL: TRADE_SELL,
}


class ShopCodecError(ValueError):
    """Invalid .shop bytes or editor document."""


def _uid() -> str:
    return str(uuid.uuid4())


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    try:
        return bool(int(value))
    except (TypeError, ValueError):
        return bool(value)


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def shop_type_short(raw: Any) -> str:
    text = _as_str(raw)
    if text.endswith("item_for_item") or text == SHOP_TYPE_BARTER:
        return SHOP_TYPE_BARTER
    if text.endswith("currency") or text == SHOP_TYPE_CURRENCY:
        return SHOP_TYPE_CURRENCY
    return text or SHOP_TYPE_CURRENCY


def trade_type_short(raw: Any) -> str:
    text = _as_str(raw)
    if text.endswith(".sell") or text == TRADE_SELL_SHORT:
        return TRADE_SELL_SHORT
    return TRADE_BUY_SHORT


def _root_of(shop: nbtlib.File) -> Compound:
    if "" in shop:
        root = shop[""]
    elif len(shop) == 1:
        root = next(iter(shop.values()))
    else:
        raise ShopCodecError("无法识别 .shop 根节点")
    if not isinstance(root, Compound):
        raise ShopCodecError(".shop 根节点不是 Compound")
    return root


def load_shop_nbt(data: bytes | str) -> nbtlib.File:
    try:
        if isinstance(data, (bytes, bytearray)):
            raw = bytes(data)
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            parsed = nbtlib.File.parse(io.BytesIO(raw))
            parsed.gzipped = True
        else:
            parsed = nbtlib.load(data)
    except Exception as e:
        raise ShopCodecError(f"无法解析 .shop 文件：{e}") from e
    _root_of(parsed)
    return parsed


def dump_shop_nbt(shop: nbtlib.File) -> bytes:
    buf = io.BytesIO()
    shop.save(buf, gzipped=True)
    return buf.getvalue()


def clone_shop(shop: nbtlib.File) -> nbtlib.File:
    return load_shop_nbt(dump_shop_nbt(shop))


def _item_view(stack: Any) -> dict[str, Any] | None:
    if not isinstance(stack, Compound):
        return None
    item_id = _as_str(stack.get("id")).strip()
    if not item_id:
        return None
    count = _as_int(stack.get("count"), 1)
    return {"id": item_id, "count": max(count, 1)}


def _slot_item(slot: Any) -> dict[str, Any] | None:
    if not isinstance(slot, Compound):
        return None
    return _item_view(slot.get("item"))


def _list_nonempty(value: Any) -> bool:
    try:
        return len(value) > 0
    except TypeError:
        return False


def _stack_has_advanced(stack: Any) -> bool:
    if not isinstance(stack, Compound):
        return False
    extra = [k for k in stack.keys() if k not in ("id", "count")]
    return bool(extra)


def _slot_has_advanced(slot: Any) -> bool:
    if not isinstance(slot, Compound):
        return False
    if _stack_has_advanced(slot.get("item")):
        return True
    display = slot.get("display")
    if isinstance(display, Compound):
        render = _as_str(display.get("renderMode"))
        if render and not render.endswith("renderMode.item"):
            return True
        if _as_str(display.get("resourcePath")) or _as_str(display.get("resourceName")):
            return True
        render_item = display.get("renderItem")
        if isinstance(render_item, Compound) and len(render_item) > 0:
            return True
    match = slot.get("matchRule")
    if isinstance(match, Compound) and _list_nonempty(match.get("components")):
        return True
    return False


def merchant_has_advanced(merchant: Compound) -> bool:
    if _as_int(merchant.get("xp")):
        return True
    if _as_bool(merchant.get("promotionEnabled")):
        return True
    if _as_bool(merchant.get("stageRestrictionEnabled")):
        return True
    for key in ("promotionRules", "flagGroups", "commands", "lockMessages"):
        if _list_nonempty(merchant.get(key)):
            return True
    match = merchant.get("itemResultMatchRule")
    if isinstance(match, Compound) and _list_nonempty(match.get("components")):
        return True
    for slot_key in ("itemA", "itemB", "itemResult"):
        if _slot_has_advanced(merchant.get(slot_key)):
            return True
    return False


def category_has_advanced(category: Compound) -> bool:
    if _as_bool(category.get("stageRestrictionEnabled")):
        return True
    if _as_str(category.get("iconType")).endswith("texture"):
        return True
    if _as_str(category.get("iconTexture")):
        return True
    for key in ("promotionRules", "flagGroups", "lockMessages"):
        if _list_nonempty(category.get(key)):
            return True
    merchants = category.get("merchants") or []
    return any(isinstance(m, Compound) and merchant_has_advanced(m) for m in merchants)


def shop_has_advanced(root: Compound) -> bool:
    if _list_nonempty(root.get("promotionRules")):
        return True
    cats = root.get("categoryInfos") or []
    return any(isinstance(c, Compound) and category_has_advanced(c) for c in cats)


def _merchant_document(merchant: Compound) -> dict[str, Any]:
    return {
        "id": _as_str(merchant.get("id")) or _uid(),
        "tradeType": trade_type_short(merchant.get("tradeType")),
        "money": _as_float(merchant.get("money")),
        "stock": _as_int(merchant.get("stock"), 99999),
        "itemResult": _slot_item(merchant.get("itemResult")) or {"id": "", "count": 1},
        "itemA": _slot_item(merchant.get("itemA")),
        "itemB": _slot_item(merchant.get("itemB")),
        "hasAdvanced": merchant_has_advanced(merchant),
    }


def _category_document(category: Compound) -> dict[str, Any]:
    merchants = category.get("merchants") or []
    icon = _item_view(category.get("iconItem")) or {"id": "minecraft:chest", "count": 1}
    return {
        "id": _as_str(category.get("id")) or _uid(),
        "name": _as_str(category.get("name")) or "未命名分类",
        "shopType": shop_type_short(category.get("shopType")),
        "iconItem": icon,
        "merchants": [
            _merchant_document(m) for m in merchants if isinstance(m, Compound)
        ],
        "hasAdvanced": category_has_advanced(category),
        "reserved": _as_str(category.get("name")).strip() == EXCHANGE_CATEGORY_NAME,
    }


def shop_to_document(shop: nbtlib.File) -> dict[str, Any]:
    root = _root_of(shop)
    cats = root.get("categoryInfos") or []
    return {
        "name": _as_str(root.get("name")) or "未命名商店",
        "version_num": _as_int(root.get("version_num"), 7),
        "isQuickOpening": _as_bool(root.get("isQuickOpening")),
        "categoryInfos": [
            _category_document(c) for c in cats if isinstance(c, Compound)
        ],
        "hasAdvanced": shop_has_advanced(root),
    }


def new_shop_nbt(*, name: str = "新商店") -> nbtlib.File:
    category = make_category(
        "默认分类",
        "minecraft:chest",
        [],
        shop_type=SHOP_CURRENCY,
    )
    root = Compound(
        {
            "promotionAggregation": String(
                "viscript_shop.data.promotion.aggregation.add"
            ),
            "promotionRules": nbtlib.tag.List[Compound]([]),
            "isQuickOpening": Byte(1),
            "name": String(name),
            "version_num": Int(7),
            "promotionEnabled": Byte(1),
            "lockedMerchantVisibility": String(
                "viscript_shop.data.shop.lockedItemVisibility.show_with_lock"
            ),
            "categoryInfos": nbtlib.tag.List[Compound]([category]),
        }
    )
    return nbtlib.File({"": root}, gzipped=True)


def new_shop_document(*, name: str = "新商店") -> dict[str, Any]:
    return shop_to_document(new_shop_nbt(name=name))


def _ensure_compound(parent: Compound, key: str) -> Compound:
    value = parent.get(key)
    if isinstance(value, Compound):
        return value
    created = Compound({})
    parent[key] = created
    return created


def _apply_stack(slot: Compound, item: dict[str, Any] | None) -> None:
    stack = slot.get("item")
    if not isinstance(stack, Compound):
        stack = Compound({})
        slot["item"] = stack
    item_id = ""
    count = 1
    if isinstance(item, dict):
        item_id = _as_str(item.get("id")).strip()
        count = max(_as_int(item.get("count"), 1), 1)
    if not item_id:
        for key in list(stack.keys()):
            del stack[key]
        return
    stack["id"] = String(item_id)
    stack["count"] = Int(count)


def _index_by_id(compounds: Any) -> dict[str, Compound]:
    out: dict[str, Compound] = {}
    if not compounds:
        return out
    for item in compounds:
        if isinstance(item, Compound):
            item_id = _as_str(item.get("id"))
            if item_id:
                out[item_id] = item
    return out


def _new_merchant_nbt(doc: dict[str, Any], shop_type: str) -> Compound:
    result = doc.get("itemResult") if isinstance(doc.get("itemResult"), dict) else {}
    item_id = _as_str(result.get("id")).strip() or "minecraft:stone"
    merchant_id = _as_str(doc.get("id")) or _uid()
    stock = _as_int(doc.get("stock"), 99999)
    if shop_type == SHOP_TYPE_BARTER:
        merchant = make_merchant(
            item_id,
            tiers=[],
            trade_type=TRADE_BUY,
            stock=stock,
            merchant_id=merchant_id,
        )
    else:
        trade = _TRADE_TO_NBT.get(_as_str(doc.get("tradeType")), TRADE_BUY)
        merchant = make_currency_merchant(
            item_id,
            money=_as_float(doc.get("money")),
            trade_type=trade,
            stock=stock,
            merchant_id=merchant_id,
        )
    return merchant


def _apply_merchant(merchant: Compound, doc: dict[str, Any], shop_type: str) -> None:
    merchant["id"] = String(_as_str(doc.get("id")) or _as_str(merchant.get("id")) or _uid())
    merchant["stock"] = Int(_as_int(doc.get("stock"), 99999))
    merchant["money"] = Double(_as_float(doc.get("money")))
    trade = _TRADE_TO_NBT.get(_as_str(doc.get("tradeType")), TRADE_BUY)
    merchant["tradeType"] = String(trade)

    result_slot = _ensure_compound(merchant, "itemResult")
    result = doc.get("itemResult") if isinstance(doc.get("itemResult"), dict) else {}
    _apply_stack(result_slot, result)

    if shop_type == SHOP_TYPE_BARTER:
        _apply_stack(_ensure_compound(merchant, "itemA"), doc.get("itemA"))
        _apply_stack(_ensure_compound(merchant, "itemB"), doc.get("itemB"))
    else:
        _apply_stack(_ensure_compound(merchant, "itemA"), None)
        _apply_stack(_ensure_compound(merchant, "itemB"), None)


def _apply_category(category: Compound, doc: dict[str, Any]) -> None:
    shop_type = shop_type_short(doc.get("shopType"))
    category["id"] = String(_as_str(doc.get("id")) or _as_str(category.get("id")) or _uid())
    category["name"] = String(_as_str(doc.get("name")) or "未命名分类")
    category["shopType"] = String(_SHOP_TYPE_TO_NBT.get(shop_type, SHOP_CURRENCY))
    icon = doc.get("iconItem") if isinstance(doc.get("iconItem"), dict) else {}
    icon_id = _as_str(icon.get("id")).strip() or "minecraft:chest"
    icon_count = max(_as_int(icon.get("count"), 1), 1)
    category["iconItem"] = Compound({"count": Int(icon_count), "id": String(icon_id)})

    old_merchants = _index_by_id(category.get("merchants"))
    next_merchants: list[Compound] = []
    for merchant_doc in doc.get("merchants") or []:
        if not isinstance(merchant_doc, dict):
            continue
        merchant_id = _as_str(merchant_doc.get("id"))
        if merchant_id and merchant_id in old_merchants:
            merchant = old_merchants[merchant_id]
        else:
            merchant = _new_merchant_nbt(merchant_doc, shop_type)
        _apply_merchant(merchant, merchant_doc, shop_type)
        next_merchants.append(merchant)
    category["merchants"] = nbtlib.tag.List[Compound](next_merchants)


def apply_document(shop: nbtlib.File, document: dict[str, Any]) -> nbtlib.File:
    if not isinstance(document, dict):
        raise ShopCodecError("商店文档格式无效")
    cloned = clone_shop(shop)
    root = _root_of(cloned)
    root["name"] = String(_as_str(document.get("name")) or "未命名商店")
    root["isQuickOpening"] = Byte(1 if _as_bool(document.get("isQuickOpening")) else 0)
    if "version_num" not in root:
        root["version_num"] = Int(7)

    old_cats = _index_by_id(root.get("categoryInfos"))
    next_cats: list[Compound] = []
    for cat_doc in document.get("categoryInfos") or []:
        if not isinstance(cat_doc, dict):
            continue
        cat_id = _as_str(cat_doc.get("id"))
        if cat_id and cat_id in old_cats:
            category = old_cats[cat_id]
        else:
            category = make_category(
                _as_str(cat_doc.get("name")) or "未命名分类",
                "minecraft:chest",
                [],
                category_id=cat_id or None,
                shop_type=_SHOP_TYPE_TO_NBT.get(
                    shop_type_short(cat_doc.get("shopType")), SHOP_CURRENCY
                ),
            )
        _apply_category(category, cat_doc)
        next_cats.append(category)
    root["categoryInfos"] = nbtlib.tag.List[Compound](next_cats)
    return cloned


def validate_document(document: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(document, dict):
        return ["商店文档格式无效"]
    name = _as_str(document.get("name")).strip()
    if not name:
        errors.append("商店名称不能为空")
    cats = document.get("categoryInfos")
    if not isinstance(cats, list):
        errors.append("缺少分类列表")
        return errors
    seen_cat: set[str] = set()
    reserved_count = 0
    for i, cat in enumerate(cats):
        prefix = f"分类 {i + 1}"
        if not isinstance(cat, dict):
            errors.append(f"{prefix} 格式无效")
            continue
        cat_name = _as_str(cat.get("name")).strip() or prefix
        prefix = f"分类「{cat_name}」"
        if cat_name == EXCHANGE_CATEGORY_NAME:
            reserved_count += 1
            if reserved_count > 1:
                errors.append(f"「{EXCHANGE_CATEGORY_NAME}」是保留分类名，只能有一个")
            if shop_type_short(cat.get("shopType")) != SHOP_TYPE_BARTER:
                errors.append(f"「{EXCHANGE_CATEGORY_NAME}」必须是以物换物分类")
        cat_id = _as_str(cat.get("id")).strip()
        if not cat_id:
            errors.append(f"{prefix} 缺少 ID")
        elif cat_id in seen_cat:
            errors.append(f"{prefix} ID 重复")
        else:
            seen_cat.add(cat_id)
        shop_type = shop_type_short(cat.get("shopType"))
        if shop_type not in (SHOP_TYPE_CURRENCY, SHOP_TYPE_BARTER):
            errors.append(f"{prefix} 商店类型无效")
        merchants = cat.get("merchants")
        if not isinstance(merchants, list):
            errors.append(f"{prefix} 缺少商品列表")
            continue
        seen_m: set[str] = set()
        for j, merchant in enumerate(merchants):
            mpre = f"{prefix} 商品 {j + 1}"
            if not isinstance(merchant, dict):
                errors.append(f"{mpre} 格式无效")
                continue
            mid = _as_str(merchant.get("id")).strip()
            if not mid:
                errors.append(f"{mpre} 缺少 ID")
            elif mid in seen_m:
                errors.append(f"{mpre} ID 重复")
            else:
                seen_m.add(mid)
            result = merchant.get("itemResult") if isinstance(merchant.get("itemResult"), dict) else {}
            result_id = _as_str(result.get("id")).strip()
            if not result_id or ":" not in result_id:
                errors.append(f"{mpre} 需要有效的结果物品 ID")
            if _as_int(result.get("count"), 0) < 1:
                errors.append(f"{mpre} 结果物品数量须 ≥ 1")
            if shop_type == SHOP_TYPE_CURRENCY:
                trade = trade_type_short(merchant.get("tradeType"))
                if trade not in (TRADE_BUY_SHORT, TRADE_SELL_SHORT):
                    errors.append(f"{mpre} 交易方向无效")
                if _as_float(merchant.get("money"), -1) < 0:
                    errors.append(f"{mpre} 价格不能为负数")
            elif shop_type == SHOP_TYPE_BARTER:
                a = merchant.get("itemA") if isinstance(merchant.get("itemA"), dict) else None
                b = merchant.get("itemB") if isinstance(merchant.get("itemB"), dict) else None
                a_id = _as_str((a or {}).get("id")).strip()
                b_id = _as_str((b or {}).get("id")).strip()
                if not a_id and not b_id:
                    errors.append(f"{mpre} 以物换物至少需要支付物品 A 或 B")
                for label, slot in (("A", a), ("B", b)):
                    slot_id = _as_str((slot or {}).get("id")).strip()
                    if slot_id and ":" not in slot_id:
                        errors.append(f"{mpre} 支付物品 {label} ID 无效")
                    if slot_id and _as_int((slot or {}).get("count"), 0) < 1:
                        errors.append(f"{mpre} 支付物品 {label} 数量须 ≥ 1")
    return errors


def document_summary(document: dict[str, Any]) -> dict[str, Any]:
    cats = document.get("categoryInfos") or []
    merchant_count = 0
    if isinstance(cats, list):
        for cat in cats:
            if isinstance(cat, dict):
                merchant_count += len(cat.get("merchants") or [])
    return {
        "name": _as_str(document.get("name")),
        "categoryCount": len(cats) if isinstance(cats, list) else 0,
        "merchantCount": merchant_count,
        "hasAdvanced": bool(document.get("hasAdvanced")),
        "version_num": _as_int(document.get("version_num"), 7),
    }


def copy_document(document: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(document)
