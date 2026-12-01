#!/usr/bin/env python3
"""Export JEI items + CA scores into JSON/CSV and optional ViScriptShop .shop NBT."""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from filters import accept_cost, is_excluded  # noqa: E402
from fusion_client import (  # noqa: E402
    FusionClient,
    FusionConnectionError,
    FusionError,
    FusionRpcError,
)
from pricing import buy_and_sell, denoms_from_config  # noqa: E402
from shop_nbt import build_shop, save_shop  # noqa: E402

LOG = logging.getLogger("export_shop")


def setup_logging(log_file: Path | None, verbose: bool = False) -> Path:
    """Console + file logging. Returns the log file path used."""
    out_logs = ROOT / "out" / "logs"
    out_logs.mkdir(parents=True, exist_ok=True)
    if log_file is None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        log_file = out_logs / f"export_shop-{stamp}.log"
    else:
        log_file = log_file.expanduser()
        log_file.parent.mkdir(parents=True, exist_ok=True)

    level = logging.DEBUG if verbose else logging.INFO
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level)
    console.setFormatter(fmt)
    root.addHandler(console)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    root.addHandler(file_handler)

    # Also keep a stable "latest" pointer for quick tailing.
    latest = out_logs / "latest.log"
    try:
        if latest.exists() or latest.is_symlink():
            latest.unlink()
        latest.symlink_to(log_file.name)
    except OSError:
        # Fallback: copy path note if symlink unsupported
        latest.write_text(f"{log_file}\n", encoding="utf-8")

    return log_file


def load_toml(path: Path) -> dict[str, Any]:
    try:
        import tomllib
    except ModuleNotFoundError:
        import tomli as tomllib  # type: ignore
    return tomllib.loads(path.read_text(encoding="utf-8"))


def categorize(item: dict[str, Any]) -> str:
    tags = item.get("tags") or []
    tid = item.get("id", "")
    tagset = set(tags)
    if any(t.startswith("minecraft:logs") or "planks" in t for t in tagset):
        return "木材与植物"
    if any("foods" in t or t.endswith("_foods") for t in tagset):
        return "食物"
    if any("tools" in t or "weapons" in t or "armors" in t for t in tagset):
        return "工具装备"
    if tid.startswith("minecraft:") and ("ore" in tid or "ingot" in tid or "gem" in tid):
        return "材料"
    if item.get("modId") and item["modId"] != "minecraft":
        return f"模组:{item['modId']}"
    return "杂项"


def collect_items(client: FusionClient, args: argparse.Namespace) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    skipped = 0
    page = 0
    page_size = 64
    list_total = None
    target = args.limit  # None = unlimited accepted rows
    while True:
        result = client.list_items(
            query=args.query,
            namespace=args.namespace,
            page=page,
            page_size=page_size,
        )
        if list_total is None:
            list_total = int(result.get("total") or 0)
            total_pages = int(result.get("totalPages") or 0)
            LOG.info(
                "JEI list matches=%s pages=%s query=%r namespace=%r accept_limit=%s",
                list_total,
                total_pages,
                args.query,
                args.namespace,
                target if target else "none (full)",
            )
        batch = result.get("items") or []
        if not batch:
            break
        total_pages = int(result.get("totalPages") or 0)
        for i, summary in enumerate(batch):
            item_id = summary["id"]
            scanned = page * page_size + i + 1
            if is_excluded(
                item_id,
                prefixes=args.exclude_prefixes,
                suffixes=args.exclude_suffixes,
                contains=args.exclude_contains,
                mod_ids=args.exclude_mod_ids,
                exact_ids=args.exclude_exact_ids,
            ):
                skipped += 1
                continue
            try:
                detail = client.get_item(item_id)
                cost = client.get_cost(item_id)
            except FusionConnectionError:
                raise
            except Exception as e:
                skipped += 1
                LOG.warning("skip %s: %s", item_id, e)
                continue
            if not accept_cost(cost, require_valid=args.require_ca_valid):
                skipped += 1
                continue
            priced = buy_and_sell(
                float(cost["score"]),
                scale=args.scale,
                min_vss=args.min_vss,
                fee=args.fee,
                denoms=args.denoms,
                sell_prefer_low=args.sell_prefer_low,
            )
            cat = categorize(detail)
            rows.append(
                {
                    "id": item_id,
                    "displayName": detail.get("displayName") or summary.get("displayName"),
                    "modId": detail.get("modId") or summary.get("modId"),
                    "tags": detail.get("tags") or [],
                    "score": cost.get("score"),
                    "tier": cost.get("tier"),
                    "category": cat,
                    **priced,
                }
            )
            accepted = len(rows)
            if accepted <= 30 or accepted % 10 == 0 or (target and accepted >= target):
                pct = ""
                if list_total:
                    pct = f" list~{min(100.0, 100.0 * scanned / list_total):.1f}%"
                lim = f"/{target}" if target else ""
                LOG.info(
                    "accepted=%s%s skipped=%s page=%s/%s last=%s cat=%s%s",
                    accepted,
                    lim,
                    skipped,
                    page + 1,
                    max(total_pages, 1),
                    item_id,
                    cat,
                    pct,
                )
            if target and accepted >= target:
                LOG.info("reached --limit %s, stopping.", target)
                return rows
        page += 1
        if page >= total_pages:
            break
    LOG.info("done. accepted=%s skipped=%s pages_scanned=%s", len(rows), skipped, page)
    return rows


def write_json(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "id",
        "displayName",
        "modId",
        "category",
        "score",
        "tier",
        "buy_vss",
        "sell_vss",
        "buy_tiers",
        "sell_tiers",
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            row = dict(r)
            row["buy_tiers"] = json.dumps(r.get("buy_tiers"), ensure_ascii=False)
            row["sell_tiers"] = json.dumps(r.get("sell_tiers"), ensure_ascii=False)
            w.writerow(row)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default=None, help="HTTP bridge base, default http://127.0.0.1:25610")
    p.add_argument("--token", default=None, help="Bearer token")
    p.add_argument("--discovery", default=None, help="Optional bridge discovery JSON path")
    p.add_argument("--config", type=Path, default=ROOT / "config" / "default_pricing.toml")
    p.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Max accepted items after CA filter (trial). Use 0 for no limit (full export of the filtered list).",
    )
    p.add_argument("--query", default=None, help="JEI text filter; omit for no text filter")
    p.add_argument(
        "--namespace",
        default="minecraft",
        help="Mod namespace filter. Empty string '' = all namespaces. Default: minecraft",
    )
    p.add_argument(
        "--all-namespaces",
        action="store_true",
        help="Same as --namespace '' (scan every mod in JEI)",
    )
    p.add_argument("--format", choices=("json", "csv", "both", "shop", "all"), default="all")
    p.add_argument("--out-dir", type=Path, default=ROOT / "out")
    p.add_argument("--shop-name", default="MCFusion 导出商店")
    p.add_argument("--dry-run", action="store_true", help="Only print counts / sample, write nothing")
    p.add_argument(
        "--buy-only",
        action="store_true",
        help="Only emit buy merchants (skip sell). Halves shop list length; better UX for large packs.",
    )
    p.add_argument(
        "--max-per-category",
        type=int,
        default=None,
        help="Cap items written per category (e.g. 80). Prevents LC/mod categories from flooding the UI.",
    )
    p.add_argument("--fee", type=float, default=None)
    p.add_argument("--scale", type=float, default=None)
    p.add_argument(
        "--log-file",
        type=Path,
        default=None,
        help="Log file path (default: out/logs/export_shop-<timestamp>.log)",
    )
    p.add_argument("-v", "--verbose", action="store_true", help="DEBUG logging to console")
    args = p.parse_args()
    cfg = load_toml(args.config) if args.config.exists() else {}
    args.scale = args.scale if args.scale is not None else float(cfg.get("score_to_vss_scale", 1.0))
    args.min_vss = float(cfg.get("min_vss", 1.0))
    args.fee = args.fee if args.fee is not None else float(cfg.get("sell_fee", 0.20))
    args.sell_prefer_low = bool(cfg.get("sell_prefer_low", True))
    args.denoms = denoms_from_config(cfg.get("denominations") or [])
    if not args.denoms:
        from pricing import DEFAULT_DENOMS

        args.denoms = DEFAULT_DENOMS
    filt = cfg.get("filters") or {}
    args.exclude_prefixes = list(filt.get("exclude_id_prefixes") or [])
    args.exclude_suffixes = list(filt.get("exclude_id_suffixes") or [])
    args.exclude_contains = list(filt.get("exclude_id_contains") or [])
    args.exclude_mod_ids = list(filt.get("exclude_mod_ids") or [])
    args.exclude_exact_ids = list(filt.get("exclude_exact_ids") or [])
    args.require_ca_valid = bool(filt.get("require_ca_valid", True))
    if args.limit == 0:
        args.limit = None
    if args.all_namespaces or args.namespace == "":
        args.namespace = None
    return args


def main() -> int:
    args = parse_args()
    log_path = setup_logging(args.log_file, verbose=args.verbose)
    LOG.info("log file: %s (also out/logs/latest.log)", log_path)

    try:
        client = FusionClient.from_args(args.base_url, args.token, args.discovery)
        LOG.info("connecting to %s …", client.base_url)
        caps = client.capabilities()
    except FusionConnectionError as e:
        LOG.error("%s", e)
        return 2
    except FusionError as e:
        LOG.error("%s", e)
        return 2

    LOG.info("capabilities.tools: %s", json.dumps(caps.get("tools"), ensure_ascii=False))
    LOG.info(
        "start limit=%s query=%r namespace=%r",
        args.limit or "none",
        args.query,
        args.namespace,
    )

    try:
        rows = collect_items(client, args)
    except FusionConnectionError as e:
        LOG.error("导出中途桥接断开（游戏是否已关闭？）\n%s", e)
        return 2
    except FusionRpcError as e:
        LOG.error("%s", e)
        return 3

    cats = sorted({r["category"] for r in rows})
    LOG.info("collected %s items across %s categories: %s", len(rows), len(cats), cats)
    if args.dry_run:
        print(json.dumps(rows[:3], ensure_ascii=False, indent=2))
        return 0

    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    fmt = args.format
    try:
        if fmt in ("json", "both", "all"):
            write_json(out / "items.json", rows)
            LOG.info("wrote %s", out / "items.json")
        if fmt in ("csv", "both", "all"):
            write_csv(out / "items.csv", rows)
            LOG.info("wrote %s", out / "items.csv")
        if fmt in ("shop", "all"):
            shop = build_shop(
                rows,
                shop_name=args.shop_name,
                include_sell=not args.buy_only,
                max_per_category=args.max_per_category,
            )
            shop_path = out / "mcfusion_export.shop"
            save_shop(str(shop_path), shop)
            LOG.info(
                "wrote %s (buy_only=%s max_per_category=%s)",
                shop_path,
                args.buy_only,
                args.max_per_category,
            )
    except OSError as e:
        LOG.error("写入输出文件失败：%s", e)
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
