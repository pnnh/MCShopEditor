"""Unit tests for catalog JEI query parse and categorize (no game required)."""

from __future__ import annotations

import unittest

from catalog import categorize, parse_jei_query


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
