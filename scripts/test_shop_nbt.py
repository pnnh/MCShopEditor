"""Unit tests for .shop payment mapping / shopType (no game required)."""

from __future__ import annotations

import unittest

from shop_nbt import (
    SHOP_BARTER,
    SHOP_CURRENCY,
    TRADE_BUY,
    build_shop,
    make_currency_merchant,
    make_merchant,
    tiers_to_payment,
)


class ShopNbtTests(unittest.TestCase):
    def test_tiers_money_only_keeps_empty_ab(self):
        # Barter helper may produce money-only; currency categories use make_currency_merchant.
        money, a, b = tiers_to_payment(
            [{"denom_id": "vss_gold", "kind": "virtual", "count": 6}]
        )
        self.assertEqual(money, 6.0)
        self.assertFalse(bool(a["item"].get("id")))
        self.assertFalse(bool(b["item"].get("id")))

    def test_tiers_physical(self):
        money, a, b = tiers_to_payment(
            [
                {"denom_id": "lightmanscurrency:coin_iron", "kind": "item", "count": 3},
                {"denom_id": "lightmanscurrency:coin_copper", "kind": "item", "count": 2},
            ]
        )
        self.assertEqual(money, 0.0)
        self.assertEqual(str(a["item"]["id"]), "lightmanscurrency:coin_iron")
        self.assertEqual(int(a["item"]["count"]), 3)
        self.assertEqual(str(b["item"]["id"]), "lightmanscurrency:coin_copper")

    def test_currency_merchant_empty_ab(self):
        m = make_currency_merchant("minecraft:oak_log", money=6.0, trade_type=TRADE_BUY)
        self.assertEqual(float(m["money"]), 6.0)
        self.assertFalse(bool(m["itemA"]["item"].get("id")))
        self.assertFalse(bool(m["itemB"]["item"].get("id")))

    def test_build_shop_catalog_is_currency_exchange_is_barter(self):
        rows = [
            {
                "id": "minecraft:oak_log",
                "category": "木材与植物",
                "buy_vss": 6,
                "sell_vss": 4,
            }
        ]
        shop = build_shop(rows, include_sell=True)
        cats = shop[""]["categoryInfos"]
        types = {str(c["name"]): str(c["shopType"]) for c in cats}
        self.assertEqual(types["木材与植物"], SHOP_CURRENCY)
        self.assertEqual(types["货币兑换"], SHOP_BARTER)
        exchange = next(c for c in cats if str(c["name"]) == "货币兑换")
        self.assertEqual(len(exchange["merchants"]), 12)
        wood = next(c for c in cats if str(c["name"]) == "木材与植物")
        self.assertEqual(len(wood["merchants"]), 2)  # buy + sell
        buy = wood["merchants"][0]
        self.assertEqual(float(buy["money"]), 6.0)
        self.assertFalse(bool(buy["itemA"]["item"].get("id")))

    def test_barter_merchant_has_item_a(self):
        m = make_merchant(
            "lightmanscurrency:coin_iron",
            tiers=[{"denom_id": "lightmanscurrency:coin_copper", "kind": "item", "count": 10}],
            trade_type=TRADE_BUY,
        )
        self.assertEqual(str(m["itemA"]["item"]["id"]), "lightmanscurrency:coin_copper")
        self.assertEqual(int(m["itemA"]["item"]["count"]), 10)


if __name__ == "__main__":
    unittest.main()
