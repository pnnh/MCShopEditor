"""Unit tests for icon URL rewriting (no game required)."""

from __future__ import annotations

import unittest

from icons import (
    icon_rel_from_url,
    item_id_to_icon_rel,
    public_icon_url,
    validate_icon_rel,
)


class IconPathTests(unittest.TestCase):
    def test_item_id(self) -> None:
        self.assertEqual(item_id_to_icon_rel("minecraft:diamond"), "minecraft/diamond.png")

    def test_from_url(self) -> None:
        self.assertEqual(
            icon_rel_from_url("http://127.0.0.1:25610/iconscache/minecraft/diamond.png"),
            "minecraft/diamond.png",
        )

    def test_public_rewrites(self) -> None:
        self.assertEqual(
            public_icon_url(
                icon_url="http://127.0.0.1:25610/iconscache/ae2/certus.png",
                item_id="ae2:certus",
            ),
            "/api/icons/ae2/certus.png",
        )

    def test_public_omits_without_url(self) -> None:
        self.assertIsNone(public_icon_url(item_id="minecraft:diamond"))

    def test_validate(self) -> None:
        self.assertEqual(validate_icon_rel("minecraft/diamond.png"), "minecraft/diamond.png")
        with self.assertRaises(ValueError):
            validate_icon_rel("../etc/passwd.png")
        with self.assertRaises(ValueError):
            validate_icon_rel("minecraft/diamond")


if __name__ == "__main__":
    unittest.main()
