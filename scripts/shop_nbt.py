"""Build ViScriptShop .shop NBT from priced catalog rows (schema from data/new.shop)."""

from __future__ import annotations

import uuid
from typing import Any, Sequence

import nbtlib
from nbtlib.tag import Byte, Compound, Double, Int, List, String

from pricing import DEFAULT_DENOMS


RENDER_ITEM = "viscript_shop.data.merchant.itemDisplay.renderMode.item"
COMPARE_ALL = "viscript_lib.item_stack_compare_mode.all_components"
# Category shop types (from ViScriptShop 1.2.5 CategoryInfo$ShopType):
# - item_for_item: barter; itemA/itemB cannot both be empty on Upload
# - currency: VSS built-in money; itemA/B unused, price lives in ``money``
SHOP_BARTER = "viscript_shop.data.category.shopType.item_for_item"
SHOP_CURRENCY = "viscript_shop.data.category.shopType.currency"
TRADE_BUY = "viscript_shop.data.merchant.tradeType.buy"
TRADE_SELL = "viscript_shop.data.merchant.tradeType.sell"
ICON_ITEM = "viscript_shop.data.category.iconType.item"
AGG_INHERIT = "viscript_shop.data.promotion.aggregation.inherit"
AGG_ADD = "viscript_shop.data.promotion.aggregation.add"
FLAG_OR = "viscript_shop.data.flag_group.group_mode.or"
LOCK_SHOW = "viscript_shop.data.shop.lockedItemVisibility.show_with_lock"
EXCHANGE_CATEGORY_NAME = "货币兑换"
EXCHANGE_CATEGORY_ID = "currency_exchange"
EXCHANGE_ICON_ID = "lightmanscurrency:coin_gold"


def _uid() -> str:
    return str(uuid.uuid4())


def _empty_item_slot() -> Compound:
    return Compound(
        {
            "item": Compound({}),
            "display": Compound(
                {
                    "renderMode": String(RENDER_ITEM),
                    "resourcePath": String(""),
                    "resourceName": String(""),
                    "renderItem": Compound({}),
                }
            ),
            "matchRule": Compound(
                {
                    "compareMode": String(COMPARE_ALL),
                    "components": List[Compound]([]),
                }
            ),
        }
    )


def _stack_slot(item_id: str, count: int) -> Compound:
    return Compound(
        {
            "item": Compound({"count": Int(count), "id": String(item_id)}),
            "display": Compound(
                {
                    "renderMode": String(RENDER_ITEM),
                    "resourcePath": String(""),
                    "resourceName": String(""),
                    "renderItem": Compound({}),
                }
            ),
            "matchRule": Compound(
                {
                    "compareMode": String(COMPARE_ALL),
                    "components": List[Compound]([]),
                }
            ),
        }
    )


def _result_slot(item_id: str, count: int = 1) -> Compound:
    return Compound(
        {
            "item": Compound({"count": Int(count), "id": String(item_id)}),
            "display": Compound(
                {
                    "renderMode": String(RENDER_ITEM),
                    "resourcePath": String(""),
                    "resourceName": String(""),
                    "renderItem": Compound({}),
                }
            ),
        }
    )


def tiers_to_payment(tiers: Sequence[dict[str, Any]]) -> tuple[float, Compound, Compound]:
    """Map up to 2 tiers → (vss_money, itemA, itemB) for **item_for_item** categories.

    Virtual → money; physical → A/B. Money-only (empty A+B) is valid only under
    ``shopType.currency`` — use :func:`make_currency_merchant` for that case.
    """
    money = 0.0
    items: list[tuple[str, int]] = []
    for t in tiers[:2]:
        if t.get("kind") == "virtual" or t.get("denom_id") == "vss_gold":
            money += float(t["count"])
        else:
            items.append((str(t["denom_id"]), int(t["count"])))
    item_a = _stack_slot(items[0][0], items[0][1]) if len(items) >= 1 else _empty_item_slot()
    item_b = _stack_slot(items[1][0], items[1][1]) if len(items) >= 2 else _empty_item_slot()
    return money, item_a, item_b


def _merchant_base(
    item_id: str,
    *,
    money: float,
    item_a: Compound,
    item_b: Compound,
    trade_type: str,
    stock: int,
    merchant_id: str | None,
) -> Compound:
    return Compound(
        {
            "itemResult": _result_slot(item_id, 1),
            "promotionAggregation": String(AGG_INHERIT),
            "inheritParentPromotions": Byte(1),
            "promotionEnabled": Byte(0),
            "itemResultMatchRule": Compound(
                {"compareMode": String(COMPARE_ALL), "components": List[Compound]([])}
            ),
            "itemB": item_b,
            "itemA": item_a,
            "flagGroupMode": String(FLAG_OR),
            "money": Double(float(money)),
            "promotionRules": List[Compound]([]),
            "stageRestrictionEnabled": Byte(0),
            "xp": Int(0),
            "flagGroups": List[Compound]([]),
            "id": String(merchant_id or _uid()),
            "stock": Int(stock),
            "lockMessages": List[String]([]),
            "tradeType": String(trade_type),
            "commands": List[Compound]([]),
        }
    )


def make_merchant(
    item_id: str,
    *,
    tiers: Sequence[dict[str, Any]],
    trade_type: str,
    stock: int = 99999,
    merchant_id: str | None = None,
) -> Compound:
    """Barter / hybrid merchant (for ``item_for_item`` categories)."""
    money, item_a, item_b = tiers_to_payment(tiers)
    return _merchant_base(
        item_id,
        money=money,
        item_a=item_a,
        item_b=item_b,
        trade_type=trade_type,
        stock=stock,
        merchant_id=merchant_id,
    )


def make_currency_merchant(
    item_id: str,
    *,
    money: float,
    trade_type: str,
    stock: int = 99999,
    merchant_id: str | None = None,
) -> Compound:
    """VSS money-only merchant (for ``shopType.currency`` categories). itemA/B stay empty."""
    return _merchant_base(
        item_id,
        money=money,
        item_a=_empty_item_slot(),
        item_b=_empty_item_slot(),
        trade_type=trade_type,
        stock=stock,
        merchant_id=merchant_id,
    )


def make_category(
    name: str,
    icon_id: str,
    merchants: list[Compound],
    *,
    category_id: str | None = None,
    shop_type: str = SHOP_CURRENCY,
) -> Compound:
    return Compound(
        {
            "promotionAggregation": String(AGG_INHERIT),
            "inheritParentPromotions": Byte(1),
            "promotionEnabled": Byte(1),
            "iconItem": Compound({"count": Int(1), "id": String(icon_id)}),
            "flagGroupMode": String(FLAG_OR),
            "promotionRules": List[Compound]([]),
            "stageRestrictionEnabled": Byte(0),
            "iconTexture": String(""),
            "iconType": String(ICON_ITEM),
            "name": String(name),
            "flagGroups": List[Compound]([]),
            "id": String(category_id or _uid()),
            "shopType": String(shop_type),
            "lockMessages": List[String]([]),
            "merchants": List[Compound](merchants),
        }
    )


def _denom_fields(raw: Any) -> tuple[str, str, int, tuple[str, ...]]:
    if isinstance(raw, dict):
        aliases = tuple(str(a) for a in (raw.get("aliases") or ()) if str(a).strip())
        return (
            str(raw.get("id") or ""),
            str(raw.get("kind") or "item"),
            int(raw.get("value") or 0),
            aliases,
        )
    aliases = tuple(str(a) for a in (getattr(raw, "aliases", ()) or ()) if str(a).strip())
    return (
        str(getattr(raw, "id", "") or ""),
        str(getattr(raw, "kind", "item") or "item"),
        int(getattr(raw, "value", 0) or 0),
        aliases,
    )


def exchange_pairs(denoms: Sequence[Any] | None = None) -> list[tuple[str, int, str, int]]:
    """Adjacent item-denom barters plus alias ↔ denom interchange."""
    rows = [_denom_fields(d) for d in (denoms if denoms is not None else DEFAULT_DENOMS)]
    items = sorted(
        [row for row in rows if row[1] == "item" and row[0] and row[2] > 0],
        key=lambda row: row[2],
    )
    pairs: list[tuple[str, int, str, int]] = []
    for low, high in zip(items, items[1:]):
        if high[2] % low[2] != 0:
            continue
        pairs.append((low[0], high[2] // low[2], high[0], 1))
    for denom_id, _kind, _value, aliases in items:
        for alias in aliases:
            if alias != denom_id:
                pairs.append((alias, 1, denom_id, 1))
    return pairs


def exchange_merchants(denoms: Sequence[Any] | None = None) -> list[Compound]:
    """Barter lines for LC coin ladder + alias interchange (item_for_item)."""
    out: list[Compound] = []
    for a_id, a_n, b_id, b_n in exchange_pairs(denoms):
        out.append(
            make_merchant(
                b_id,
                tiers=[{"denom_id": a_id, "kind": "item", "count": a_n}],
                trade_type=TRADE_BUY,
                stock=-1,
            )
        )
        out.append(
            make_merchant(
                a_id,
                tiers=[{"denom_id": b_id, "kind": "item", "count": b_n}],
                trade_type=TRADE_BUY,
                stock=-1,
            )
        )
    return out


def exchange_icon_id(denoms: Sequence[Any] | None = None) -> str:
    items = [
        _denom_fields(d)
        for d in (denoms if denoms is not None else DEFAULT_DENOMS)
        if _denom_fields(d)[1] == "item"
    ]
    ids = [row[0] for row in items]
    if EXCHANGE_ICON_ID in ids:
        return EXCHANGE_ICON_ID
    return ids[-1] if ids else EXCHANGE_ICON_ID


def _merchant_signature(merchant: dict[str, Any]) -> tuple[Any, ...]:
    result = merchant.get("itemResult") if isinstance(merchant.get("itemResult"), dict) else {}
    item_a = merchant.get("itemA") if isinstance(merchant.get("itemA"), dict) else {}
    item_b = merchant.get("itemB") if isinstance(merchant.get("itemB"), dict) else {}
    return (
        str(result.get("id") or ""),
        int(result.get("count") or 1),
        str(item_a.get("id") or ""),
        int(item_a.get("count") or 0),
        str(item_b.get("id") or ""),
        int(item_b.get("count") or 0),
    )


def exchange_category_document(
    denoms: Sequence[Any] | None = None,
    *,
    category_id: str | None = None,
    previous_merchants: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Editable JSON for the reserved 货币兑换 category."""
    old_ids: dict[tuple[Any, ...], str] = {}
    for merchant in previous_merchants or []:
        if isinstance(merchant, dict) and merchant.get("id"):
            old_ids[_merchant_signature(merchant)] = str(merchant["id"])
    merchants: list[dict[str, Any]] = []
    for a_id, a_n, b_id, b_n in exchange_pairs(denoms):
        for result_id, result_n, pay_id, pay_n in (
            (b_id, b_n, a_id, a_n),
            (a_id, a_n, b_id, b_n),
        ):
            row = {
                "id": "",
                "tradeType": "buy",
                "money": 0,
                "stock": -1,
                "itemResult": {"id": result_id, "count": result_n},
                "itemA": {"id": pay_id, "count": pay_n},
                "itemB": None,
                "hasAdvanced": False,
            }
            row["id"] = old_ids.get(_merchant_signature(row)) or _uid()
            merchants.append(row)
    return {
        "id": category_id or EXCHANGE_CATEGORY_ID,
        "name": EXCHANGE_CATEGORY_NAME,
        "shopType": "item_for_item",
        "iconItem": {"id": exchange_icon_id(denoms), "count": 1},
        "merchants": merchants,
        "hasAdvanced": False,
        "reserved": True,
    }


def build_shop(
    rows: Sequence[dict[str, Any]],
    *,
    shop_name: str = "MCFusion 导出商店",
    include_sell: bool = True,
    max_per_category: int | None = None,
    denoms: Sequence[Any] | None = None,
) -> nbtlib.File:
    """rows: {id, buy_vss, sell_vss, buy_tiers?, sell_tiers?, category?}

    Catalog categories use **currency** shopType (VSS ``money``, empty A/B).
    「货币兑换」uses **item_for_item** for LC coin barters.
    """
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        cat = row.get("category") or "杂项"
        by_cat.setdefault(cat, []).append(row)

    categories: list[Compound] = []
    for cat_name, items in by_cat.items():
        if max_per_category is not None and max_per_category >= 0:
            items = items[:max_per_category]
        merchants: list[Compound] = []
        icon = items[0]["id"]
        for row in items:
            buy_money = float(row.get("buy_vss") or 0)
            if buy_money <= 0 and row.get("buy_tiers"):
                # Fallback: sum virtual tier counts if buy_vss missing
                buy_money = sum(
                    float(t["count"])
                    for t in row["buy_tiers"]
                    if t.get("kind") == "virtual" or t.get("denom_id") == "vss_gold"
                )
            merchants.append(
                make_currency_merchant(row["id"], money=buy_money, trade_type=TRADE_BUY)
            )
            if include_sell:
                sell_money = float(row.get("sell_vss") or 0)
                if sell_money <= 0 and row.get("sell_tiers"):
                    sell_money = sum(
                        float(t["count"])
                        for t in row["sell_tiers"]
                        if t.get("kind") == "virtual" or t.get("denom_id") == "vss_gold"
                    )
                if sell_money > 0:
                    merchants.append(
                        make_currency_merchant(
                            row["id"], money=sell_money, trade_type=TRADE_SELL
                        )
                    )
        categories.append(
            make_category(cat_name, icon, merchants, shop_type=SHOP_CURRENCY)
        )

    categories.append(
        make_category(
            EXCHANGE_CATEGORY_NAME,
            exchange_icon_id(denoms),
            exchange_merchants(denoms),
            category_id=EXCHANGE_CATEGORY_ID,
            shop_type=SHOP_BARTER,
        )
    )

    root = Compound(
        {
            "promotionAggregation": String(AGG_ADD),
            "promotionRules": List[Compound]([]),
            "isQuickOpening": Byte(1),
            "name": String(shop_name),
            "version_num": Int(7),
            "promotionEnabled": Byte(1),
            "lockedMerchantVisibility": String(LOCK_SHOW),
            "categoryInfos": List[Compound](categories),
        }
    )
    return nbtlib.File({"": root}, gzipped=True)


def save_shop(path: str, shop: nbtlib.File) -> None:
    shop.save(path, gzipped=True)
