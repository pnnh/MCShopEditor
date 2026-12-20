"""Unit tests for local catalog cache search and snapshot bookkeeping."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from catalog import JeiQuery
from catalog_cache import (
    PNG_MAGIC,
    STATUS_COMPLETE,
    fallback_icon_png,
    init_schema,
    load_cached_records,
    open_db,
    search_cached_items,
    set_meta,
    snapshot_status,
)


PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    b"\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
    b"\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _seed(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    icons = folder / "icons" / "minecraft"
    icons.mkdir(parents=True, exist_ok=True)
    (icons / "oak_log.png").write_bytes(PNG)
    (icons / "apple.png").write_bytes(PNG)
    with open_db(folder) as conn:
        init_schema(conn)
        rows = [
            (
                "minecraft:oak_log",
                0,
                "oak_log",
                "Oak Log",
                "minecraft",
                ["minecraft:logs"],
                "minecraft/oak_log.png",
            ),
            (
                "minecraft:apple",
                1,
                "apple",
                "Apple",
                "minecraft",
                ["minecraft:foods"],
                "minecraft/apple.png",
            ),
            (
                "ae2:certus_quartz_crystal",
                2,
                "certus_quartz_crystal",
                "Certus Quartz Crystal",
                "ae2",
                ["c:gems"],
                None,
            ),
        ]
        for item_id, idx, path, name, mod, tags, icon_rel in rows:
            detail = {
                "id": item_id,
                "displayName": name,
                "modId": mod,
                "modName": mod,
                "tags": tags,
            }
            cost = {"item": item_id, "score": 1.5, "tier": "TRIVIAL", "valid": True, "ready": True}
            conn.execute(
                """
                INSERT INTO items(
                    id, sort_index, path, display_name, mod_id, tags_json, icon_rel,
                    detail_json, cost_json, list_ok, detail_ok, cost_ok, icon_ok
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, 1, ?)
                """,
                (
                    item_id,
                    idx,
                    path,
                    name,
                    mod,
                    json.dumps(tags),
                    icon_rel,
                    json.dumps(detail),
                    json.dumps(cost),
                    1 if icon_rel else 0,
                ),
            )
            for tag in tags:
                conn.execute(
                    "INSERT INTO item_tags(item_id, tag) VALUES(?, ?)",
                    (item_id, tag),
                )
        set_meta(conn, "status", STATUS_COMPLETE)
        set_meta(conn, "expected_count", 3)
        conn.commit()
    # certus has no icon in this fixture; mark complete snapshot still requires icons
    # in production. Tests for search do not require snapshot_status complete.


class CacheSearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        _seed(self.folder)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_plain_query_matches_name_and_path(self) -> None:
        items, total, pages = search_cached_items(
            JeiQuery(query="oak"), folder=self.folder
        )
        self.assertEqual(total, 1)
        self.assertEqual(pages, 1)
        self.assertEqual(items[0]["id"], "minecraft:oak_log")
        self.assertEqual(items[0]["iconUrl"], "/api/icons/minecraft/oak_log.png")

    def test_namespace_and_tag(self) -> None:
        items, total, _pages = search_cached_items(
            JeiQuery(namespace="minecraft", tag="minecraft:logs"),
            folder=self.folder,
        )
        self.assertEqual(total, 1)
        self.assertEqual(items[0]["id"], "minecraft:oak_log")

    def test_pagination_preserves_registry_order(self) -> None:
        items, total, pages = search_cached_items(
            JeiQuery(), page=1, page_size=2, folder=self.folder
        )
        self.assertEqual(total, 3)
        self.assertEqual(pages, 2)
        self.assertEqual([it["id"] for it in items], ["ae2:certus_quartz_crystal"])

    def test_load_records(self) -> None:
        loaded = load_cached_records("minecraft:apple", folder=self.folder)
        self.assertIsNotNone(loaded)
        detail, cost = loaded  # type: ignore[misc]
        self.assertEqual(detail["displayName"], "Apple")
        self.assertEqual(cost["score"], 1.5)

    def test_snapshot_status_counts(self) -> None:
        status = snapshot_status(self.folder)
        self.assertTrue(status["present"])
        self.assertEqual(status["itemCount"], 3)
        self.assertEqual(status["iconOk"], 2)

    def test_fallback_icon_is_png(self) -> None:
        data = fallback_icon_png("oritech:portable_laser")
        self.assertTrue(data.startswith(PNG_MAGIC))
        self.assertGreater(len(data), 32)


if __name__ == "__main__":
    unittest.main()
