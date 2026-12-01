"""Unit tests for shop export exclusion rules."""

from __future__ import annotations

import unittest

from filters import is_excluded


class FilterTests(unittest.TestCase):
    def test_prefix_suffix(self):
        self.assertTrue(
            is_excluded("minecraft:structure_block", prefixes=["minecraft:structure_"])
        )
        self.assertTrue(is_excluded("minecraft:cow_spawn_egg", suffixes=["_spawn_egg"]))
        self.assertFalse(is_excluded("minecraft:iron_ingot", suffixes=["_spawn_egg"]))

    def test_mod_id(self):
        self.assertTrue(is_excluded("jei:ingredient", mod_ids=["jei"]))
        self.assertFalse(is_excluded("minecraft:dirt", mod_ids=["jei"]))

    def test_contains_creative(self):
        self.assertTrue(
            is_excluded("mekanism:creative_bin", contains=[":creative_", "_creative_"])
        )
        self.assertTrue(
            is_excluded(
                "bigreactors:basic_turbinecreativesteamgenerator",
                contains=["creative"],
            )
        )
        self.assertFalse(
            is_excluded("minecraft:iron_ingot", contains=[":creative_", "_creative_"])
        )

    def test_exact(self):
        self.assertTrue(
            is_excluded(
                "twilightforest:uncrafting_table",
                exact_ids=["twilightforest:uncrafting_table"],
            )
        )


if __name__ == "__main__":
    unittest.main()
