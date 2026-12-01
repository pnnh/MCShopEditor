"""Build ViScriptShop .shop NBT from priced catalog rows (schema from data/new.shop)."""

from __future__ import annotations

import uuid
from typing import Any, Sequence

import nbtlib
from nbtlib.tag import Byte, Compound, Double, Int, List, String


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


def exchange_merchants() -> list[Compound]:
    """Barter lines for LC coin ladder + emerald ↔ emerald coin (item_for_item)."""
    pairs = [
        ("lightmanscurrency:coin_copper", 10, "lightmanscurrency:coin_iron", 1),
        ("lightmanscurrency:coin_iron", 10, "lightmanscurrency:coin_gold", 1),
        ("lightmanscurrency:coin_gold", 10, "lightmanscurrency:coin_emerald", 1),
        ("lightmanscurrency:coin_emerald", 10, "lightmanscurrency:coin_diamond", 1),
        ("lightmanscurrency:coin_diamond", 10, "lightmanscurrency:coin_netherite", 1),
        ("minecraft:emerald", 1, "lightmanscurrency:coin_emerald", 1),
    ]
    out: list[Compound] = []
    for a_id, a_n, b_id, b_n in pairs:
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


def build_shop(
    rows: Sequence[dict[str, Any]],
    *,
    shop_name: str = "MCFusion 导出商店",
    include_sell: bool = True,
    max_per_category: int | None = None,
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
            "货币兑换",
            "lightmanscurrency:coin_gold",
            exchange_merchants(),
            category_id="currency_exchange",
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
