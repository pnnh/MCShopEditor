"""Unit tests for catalog JEI query parse and categorize (no game required)."""

from __future__ import annotations

import unittest

from catalog import (
    categorize,
    collect_unique_item_summaries,
    paginate_items,
    parse_jei_query,
    unique_items_by_id,
)


class ParseJeiQueryTests(unittest.TestCase):
    def test_empty(self) -> None:
        q = parse_jei_query("")
        self.assertIsNone(q.query)
        self.assertIsNone(q.namespace)
        self.assertIsNone(q.tag)

    def test_plain(self) -> None:
        q = parse_jei_query("iron ore")
        self.assertEqual(q.query, "iron ore")
        self.assertIsNone(q.namespace)
        self.assertIsNone(q.tag)

    def test_mod(self) -> None:
        q = parse_jei_query("@ae2 certus")
        self.assertEqual(q.namespace, "ae2")
        self.assertEqual(q.query, "certus")

    def test_tag_short(self) -> None:
        q = parse_jei_query("#logs")
        self.assertEqual(q.tag, "minecraft:logs")

    def test_tag_full(self) -> None:
        q = parse_jei_query("#forge:ingots")
        self.assertEqual(q.tag, "forge:ingots")

    def test_combined(self) -> None:
        q = parse_jei_query("@minecraft #logs oak")
        self.assertEqual(q.namespace, "minecraft")
        self.assertEqual(q.tag, "minecraft:logs")
        self.assertEqual(q.query, "oak")


class UniqueItemsTests(unittest.TestCase):
    def test_keeps_first_variant_per_id(self) -> None:
        items = [
            {"id": "minecraft:tipped_arrow", "displayName": "Arrow of Splashing"},
            {"id": "minecraft:tipped_arrow", "displayName": "Tipped Arrow"},
            {"id": "minecraft:arrow", "displayName": "Arrow"},
            {"id": "minecraft:potion", "displayName": "Potion of Water Breathing"},
            {"id": "minecraft:potion", "displayName": "Potion of Water Breathing"},
        ]
        unique = unique_items_by_id(items)
        self.assertEqual(
            [it["id"] for it in unique],
            ["minecraft:tipped_arrow", "minecraft:arrow", "minecraft:potion"],
        )
        self.assertEqual(unique[0]["displayName"], "Arrow of Splashing")

    def test_paginate_after_dedupe(self) -> None:
        items = [{"id": f"minecraft:item_{i}"} for i in range(5)]
        page_items, total, total_pages = paginate_items(items, page=1, page_size=2)
        self.assertEqual([it["id"] for it in page_items], ["minecraft:item_2", "minecraft:item_3"])
        self.assertEqual(total, 5)
        self.assertEqual(total_pages, 3)

    def test_collect_unique_walks_bridge_pages(self) -> None:
        pages = {
            0: {
                "items": [
                    {"id": "minecraft:tipped_arrow", "displayName": "Arrow of Splashing"},
                    {"id": "minecraft:tipped_arrow", "displayName": "Tipped Arrow"},
                ],
                "totalPages": 2,
            },
            1: {
                "items": [
                    {"id": "minecraft:arrow", "displayName": "Arrow"},
                    {"id": "minecraft:tipped_arrow", "displayName": "Arrow of Poison"},
                ],
                "totalPages": 2,
            },
        }

        class FakeClient:
            def list_items(self, **kwargs):
                return pages[kwargs["page"]]

        unique = collect_unique_item_summaries(FakeClient(), query="arrow")
        self.assertEqual(
            [it["id"] for it in unique],
            ["minecraft:tipped_arrow", "minecraft:arrow"],
        )


class CategorizeTests(unittest.TestCase):
    def test_food(self) -> None:
        self.assertEqual(
            categorize({"id": "minecraft:apple", "tags": ["minecraft:foods"]}),
            "食物",
        )

    def test_mod_fallback(self) -> None:
        self.assertEqual(
            categorize({"id": "ae2:certus_quartz", "modId": "ae2", "tags": []}),
            "模组:ae2",
        )


if __name__ == "__main__":
    unittest.main()
