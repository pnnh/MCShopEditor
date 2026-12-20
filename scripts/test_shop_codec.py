"""Round-trip tests for .shop codec and shop library (no game required)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from shop_codec import (
    ShopCodecError,
    apply_document,
    dump_shop_nbt,
    load_shop_nbt,
    new_shop_document,
    new_shop_nbt,
    shop_to_document,
    validate_document,
)
from shop_library import (
    ShopLibraryError,
    append_currency_merchants,
    create_shop,
    import_shop_bytes,
    list_shops,
    load_shop,
    normalize_shop_id,
    save_shop,
)
import shop_library

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "new.shop"


class ShopCodecTests(unittest.TestCase):
    def test_new_shop_has_one_currency_category(self):
        doc = new_shop_document(name="测试店")
        self.assertEqual(doc["name"], "测试店")
        self.assertEqual(len(doc["categoryInfos"]), 1)
        self.assertEqual(doc["categoryInfos"][0]["shopType"], "currency")
        self.assertEqual(doc["categoryInfos"][0]["merchants"], [])
        self.assertEqual(validate_document(doc), [])

    def test_sample_roundtrip_keeps_ids_and_prices(self):
        self.assertTrue(SAMPLE.is_file(), "missing data/new.shop")
        original = load_shop_nbt(str(SAMPLE))
        doc = shop_to_document(original)
        self.assertEqual(doc["name"], "系统商店")
        self.assertEqual(doc["version_num"], 7)
        self.assertEqual(len(doc["categoryInfos"]), 4)
        food = doc["categoryInfos"][0]
        self.assertEqual(food["shopType"], "item_for_item")
        bread = food["merchants"][0]
        self.assertEqual(bread["itemResult"]["id"], "minecraft:bread")
        self.assertEqual(bread["itemA"]["id"], "lightmanscurrency:coin_copper")
        self.assertEqual(bread["itemA"]["count"], 8)
        self.assertEqual(bread["money"], 5.0)

        updated = apply_document(original, doc)
        again = shop_to_document(updated)
        self.assertEqual(again["categoryInfos"][0]["id"], food["id"])
        self.assertEqual(again["categoryInfos"][0]["merchants"][0]["id"], bread["id"])
        self.assertEqual(again["categoryInfos"][0]["merchants"][0]["itemA"]["count"], 8)
        self.assertEqual(again["categoryInfos"][0]["merchants"][0]["money"], 5.0)

        raw = dump_shop_nbt(updated)
        reloaded = shop_to_document(load_shop_nbt(raw))
        self.assertEqual(reloaded["name"], "系统商店")
        self.assertEqual(len(reloaded["categoryInfos"][0]["merchants"]), 2)

    def test_edit_preserves_unknown_merchant_fields(self):
        shop = new_shop_nbt(name="保留字段")
        doc = shop_to_document(shop)
        cat = doc["categoryInfos"][0]
        cat["merchants"].append(
            {
                "id": "merchant-1",
                "tradeType": "buy",
                "money": 12,
                "stock": 10,
                "itemResult": {"id": "minecraft:apple", "count": 1},
                "itemA": None,
                "itemB": None,
            }
        )
        shop = apply_document(shop, doc)
        merchant = shop[""]["categoryInfos"][0]["merchants"][0]
        merchant["xp"] = merchant["xp"].__class__(7)
        from nbtlib.tag import Compound, String

        merchant["commands"] = type(merchant["commands"])(
            [Compound({"command": String("say hi")})]
        )
        doc2 = shop_to_document(shop)
        self.assertTrue(doc2["categoryInfos"][0]["merchants"][0]["hasAdvanced"])
        doc2["categoryInfos"][0]["merchants"][0]["money"] = 20
        shop2 = apply_document(shop, doc2)
        kept = shop2[""]["categoryInfos"][0]["merchants"][0]
        self.assertEqual(float(kept["money"]), 20.0)
        self.assertEqual(int(kept["xp"]), 7)
        self.assertEqual(str(kept["commands"][0]["command"]), "say hi")

    def test_validate_barter_requires_payment(self):
        doc = new_shop_document()
        doc["categoryInfos"][0]["shopType"] = "item_for_item"
        doc["categoryInfos"][0]["merchants"].append(
            {
                "id": "m1",
                "tradeType": "buy",
                "money": 0,
                "stock": 1,
                "itemResult": {"id": "minecraft:bread", "count": 1},
                "itemA": None,
                "itemB": None,
            }
        )
        errors = validate_document(doc)
        self.assertTrue(any("以物换物" in e for e in errors))

    def test_invalid_bytes(self):
        with self.assertRaises(ShopCodecError):
            load_shop_nbt(b"not-a-shop")


class ShopLibraryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = shop_library.DEFAULT_SHOPS_DIR
        shop_library.DEFAULT_SHOPS_DIR = Path(self._tmp.name)

    def tearDown(self):
        shop_library.DEFAULT_SHOPS_DIR = self._old
        self._tmp.cleanup()

    def test_reject_path_escape(self):
        with self.assertRaises(ShopLibraryError):
            normalize_shop_id("../secret")

    def test_create_save_reload(self):
        created = create_shop(shop_id="demo", name="演示商店")
        self.assertEqual(created["name"], "演示商店")
        created["categoryInfos"][0]["merchants"].append(
            {
                "id": "m-apple",
                "tradeType": "buy",
                "money": 6,
                "stock": 99999,
                "itemResult": {"id": "minecraft:apple", "count": 1},
                "itemA": None,
                "itemB": None,
            }
        )
        saved = save_shop("demo", created)
        self.assertEqual(saved["categoryInfos"][0]["merchants"][0]["money"], 6)
        listed = list_shops()
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["merchantCount"], 1)
        reloaded = load_shop("demo")
        self.assertEqual(reloaded["id"], "demo")

    def test_import_sample(self):
        data = SAMPLE.read_bytes()
        imported = import_shop_bytes(data, shop_id="sample")
        self.assertEqual(imported["name"], "系统商店")
        self.assertEqual(len(imported["categoryInfos"]), 4)

    def test_append_currency_merchants_skips_duplicates(self):
        created = create_shop(shop_id="join", name="加入测试")
        cat_id = created["categoryInfos"][0]["id"]
        first = append_currency_merchants(
            "join",
            category_id=cat_id,
            item_id="minecraft:apple",
            trades=[
                {"tradeType": "buy", "money": 12},
                {"tradeType": "sell", "money": 6},
            ],
        )
        self.assertEqual(len(first["added"]), 2)
        self.assertEqual(first["skipped"], [])
        merchants = first["categoryInfos"][0]["merchants"]
        self.assertEqual(len(merchants), 2)
        self.assertEqual(merchants[0]["itemResult"]["id"], "minecraft:apple")
        self.assertEqual(merchants[0]["money"], 12)
        second = append_currency_merchants(
            "join",
            category_id=cat_id,
            item_id="minecraft:apple",
            trades=[{"tradeType": "buy", "money": 99}],
        )
        self.assertEqual(second["added"], [])
        self.assertEqual(len(second["skipped"]), 1)
        self.assertEqual(len(second["categoryInfos"][0]["merchants"]), 2)
        self.assertEqual(second["categoryInfos"][0]["merchants"][0]["money"], 12)

    def test_reserved_exchange_name_and_sync(self):
        created = create_shop(shop_id="fx", name="兑换店")
        created["categoryInfos"].append(
            {
                "id": "fx-cat",
                "name": "货币兑换",
                "shopType": "item_for_item",
                "iconItem": {"id": "minecraft:chest", "count": 1},
                "merchants": [
                    {
                        "id": "old",
                        "tradeType": "buy",
                        "money": 0,
                        "stock": 1,
                        "itemResult": {"id": "minecraft:bread", "count": 1},
                        "itemA": {"id": "minecraft:wheat", "count": 1},
                        "itemB": None,
                    }
                ],
            }
        )
        saved = save_shop("fx", created)
        exchange = next(c for c in saved["categoryInfos"] if c["name"] == "货币兑换")
        self.assertTrue(exchange["reserved"])
        self.assertEqual(exchange["shopType"], "item_for_item")
        self.assertGreaterEqual(len(exchange["merchants"]), 12)
        self.assertEqual(exchange["merchants"][0]["itemA"]["id"], "lightmanscurrency:coin_copper")
        created["categoryInfos"][0]["name"] = "货币兑换"
        with self.assertRaises(ShopCodecError):
            save_shop("fx", created)

    def test_append_rejects_barter_category(self):
        created = create_shop(shop_id="barter", name="兑换店")
        created["categoryInfos"][0]["shopType"] = "item_for_item"
        save_shop("barter", created)
        with self.assertRaises(ShopLibraryError):
            append_currency_merchants(
                "barter",
                category_id=created["categoryInfos"][0]["id"],
                item_id="minecraft:bread",
                trades=[{"tradeType": "buy", "money": 8}],
            )


if __name__ == "__main__":
    unittest.main()
