#!/usr/bin/env python3
"""Dump MCFusionAgent catalog data into local SQLite + PNG cache."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from catalog_cache import (  # noqa: E402
    cache_dir,
    cache_overview,
    current_is_complete,
    run_cache_refresh,
)
from fusion_client import FusionClient, FusionError  # noqa: E402

LOG = logging.getLogger("cache_catalog")


def setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="将 MCFusionAgent 物品数据缓存到本地 SQLite")
    p.add_argument("--base-url", default=None, help="桥接地址，默认 MCFUSION_BASE_URL 或 25610")
    p.add_argument("--token", default=None, help="Bearer 令牌，默认 MCFUSION_TOKEN")
    p.add_argument("--discovery", default=None, help="discovery JSON 路径")
    p.add_argument("--refresh", action="store_true", help="丢弃未完成暂存，重新全量同步")
    p.add_argument("--no-resume", action="store_true", help="不续跑未完成暂存")
    p.add_argument(
        "--allow-incomplete-geo",
        action="store_true",
        help="允许在 GEO 未完成时缓存（分数可能尚未纳入世界采样）",
    )
    p.add_argument("--status", action="store_true", help="只打印当前缓存状态")
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    setup_logging(args.verbose)
    if args.status:
        overview = cache_overview()
        current = overview["current"]
        LOG.info("cache dir: %s", cache_dir())
        LOG.info(
            "current: complete=%s status=%s items=%s/%s icons=%s geo=%s finished=%s",
            current.get("complete"),
            current.get("status"),
            current.get("itemCount"),
            current.get("expectedCount"),
            current.get("iconOk"),
            current.get("geoComplete"),
            current.get("finishedAt"),
        )
        staging = overview["staging"]
        if staging.get("present"):
            LOG.info(
                "staging: status=%s items=%s processed=%s error=%s",
                staging.get("status"),
                staging.get("itemCount"),
                staging.get("processedCount"),
                staging.get("error"),
            )
        return 0 if current.get("complete") else 1

    if current_is_complete() and not args.refresh and not args.no_resume:
        overview = cache_overview()
        staging = overview["staging"]
        if not (
            staging.get("present")
            and staging.get("status") in ("running", "failed")
        ):
            LOG.info(
                "本地缓存已完整（%s 项）。如需从游戏重新同步，请加 --refresh",
                overview["current"].get("itemCount"),
            )
            return 0

    try:
        client = FusionClient.from_args(args.base_url, args.token, args.discovery)
        client.timeout = 120.0
    except FusionError as e:
        LOG.error("%s", e)
        return 2

    try:
        run_cache_refresh(
            client,
            refresh=args.refresh,
            resume=not args.no_resume,
            allow_incomplete_geo=args.allow_incomplete_geo,
        )
    except Exception as e:
        LOG.error("缓存失败：%s", e)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
