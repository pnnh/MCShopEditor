"""Shared catalog helpers: JEI query parse, categorize, enrich (price + category)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from filters import accept_cost, is_excluded
from fusion_client import FusionClient
from pricing import DEFAULT_DENOMS, Denom, buy_and_sell, denoms_from_config
from pricing_rules import (
    PRICING_SOURCE_LABELS,
    PricingRules,
    apply_pricing_rules,
    buy_and_sell_from_vss,
    rules_from_config,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "default_pricing.toml"


@dataclass
class JeiQuery:
    query: str | None = None
    namespace: str | None = None
    tag: str | None = None


@dataclass
class PricingConfig:
    scale: float = 10.0
    min_vss: float = 1.0
    fee: float = 0.20
    sell_prefer_low: bool = True
    denoms: Sequence[Denom] = field(default_factory=lambda: DEFAULT_DENOMS)
    exclude_prefixes: list[str] = field(default_factory=list)
    exclude_suffixes: list[str] = field(default_factory=list)
    exclude_contains: list[str] = field(default_factory=list)
    exclude_mod_ids: list[str] = field(default_factory=list)
    exclude_exact_ids: list[str] = field(default_factory=list)
    require_ca_valid: bool = True
    rules: PricingRules = field(default_factory=PricingRules)


def load_toml(path: Path) -> dict[str, Any]:
    try:
        import tomllib
    except ModuleNotFoundError:
        import tomli as tomllib  # type: ignore
    return tomllib.loads(path.read_text(encoding="utf-8"))


def load_pricing_config(path: Path | None = None) -> PricingConfig:
    cfg_path = path or DEFAULT_CONFIG
    cfg = load_toml(cfg_path) if cfg_path.exists() else {}
    denoms = denoms_from_config(cfg.get("denominations") or [])
    if not denoms:
        denoms = DEFAULT_DENOMS
    filt = cfg.get("filters") or {}
    scale = float(cfg.get("score_to_vss_scale", 10.0))
    if scale < 1.0:
        scale = 1.0
    return PricingConfig(
        scale=scale,
        min_vss=float(cfg.get("min_vss", 1.0)),
        fee=float(cfg.get("sell_fee", 0.20)),
        sell_prefer_low=bool(cfg.get("sell_prefer_low", True)),
        denoms=denoms,
        exclude_prefixes=list(filt.get("exclude_id_prefixes") or []),
        exclude_suffixes=list(filt.get("exclude_id_suffixes") or []),
        exclude_contains=list(filt.get("exclude_id_contains") or []),
        exclude_mod_ids=list(filt.get("exclude_mod_ids") or []),
        exclude_exact_ids=list(filt.get("exclude_exact_ids") or []),
        require_ca_valid=bool(filt.get("require_ca_valid", True)),
        rules=rules_from_config(cfg.get("pricing_rules")),
    )


BRIDGE_LIST_PAGE_SIZE = 256


def unique_items_by_id(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the first JEI stack for each registry id.

    JEI ``getAllItemStacks()`` includes NBT/component subtypes (potions, tipped
    arrows, enchanted books, …) that share one item id. The shop editor keys
    items by registry id, so list APIs must collapse those variants.
    """
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in items:
        item_id = item.get("id")
        if not item_id or item_id in seen:
            continue
        seen.add(str(item_id))
        out.append(item)
    return out


def paginate_items(
    items: list[dict[str, Any]],
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int, int]:
    """Slice a full item list. Returns (page_items, total, total_pages)."""
    size = max(1, int(page_size))
    p = max(0, int(page))
    total = len(items)
    total_pages = 0 if total == 0 else (total + size - 1) // size
    start = min(p * size, total)
    end = min(start + size, total)
    return items[start:end], total, total_pages


def collect_unique_item_summaries(
    client: Any,
    *,
    query: str | None = None,
    namespace: str | None = None,
    tag: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch every matching bridge page and collapse duplicate registry ids."""
    collected: list[dict[str, Any]] = []
    page = 0
    while True:
        result = client.list_items(
            query=query,
            namespace=namespace,
            tag=tag,
            page=page,
            page_size=BRIDGE_LIST_PAGE_SIZE,
        )
        batch = result.get("items") or []
        collected.extend(batch)
        total_pages = int(result.get("totalPages") or 0)
        page += 1
        if not batch or page >= total_pages:
            break
    return unique_items_by_id(collected)


def parse_jei_query(raw: str | None) -> JeiQuery:
    """Parse a JEI-like search string into bridge list params.

    Supported:
      - plain text → query (substring)
      - @modid → namespace
      - #namespace:path or #path → tag (default namespace minecraft)
    Multiple tokens are AND-ed. Unsupported tokens ($ %, …) join the query text.
    """
    if raw is None:
        return JeiQuery()
    text = raw.strip()
    if not text:
        return JeiQuery()

    namespace: str | None = None
    tag: str | None = None
    query_parts: list[str] = []

    for token in text.split():
        if token.startswith("@") and len(token) > 1:
            namespace = token[1:]
        elif token.startswith("#") and len(token) > 1:
            body = token[1:]
            if ":" not in body:
                body = f"minecraft:{body}"
            tag = body
        else:
            query_parts.append(token)

    query = " ".join(query_parts) if query_parts else None
    return JeiQuery(query=query, namespace=namespace, tag=tag)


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


def item_excluded(item_id: str, cfg: PricingConfig) -> bool:
    return is_excluded(
        item_id,
        prefixes=cfg.exclude_prefixes,
        suffixes=cfg.exclude_suffixes,
        contains=cfg.exclude_contains,
        mod_ids=cfg.exclude_mod_ids,
        exact_ids=cfg.exclude_exact_ids,
    )


def enrich_item(
    client: FusionClient,
    item_id: str,
    cfg: PricingConfig,
    *,
    summary: dict[str, Any] | None = None,
    skip_excluded: bool = True,
    require_cost: bool = True,
) -> dict[str, Any] | None:
    """Fetch detail + cost and attach buy/sell suggestion + category.

    Returns None when excluded or cost rejected (if require_cost).
    When require_cost is False, still returns metadata; pricing fields may be absent
    or marked with cost_error.
    """
    if skip_excluded and item_excluded(item_id, cfg):
        return None

    detail = client.get_item(item_id)
    cost = client.get_cost(item_id)
    return enrich_records(
        item_id,
        detail,
        cost,
        cfg,
        summary=summary,
        skip_excluded=False,
        require_cost=require_cost,
    )


def enrich_records(
    item_id: str,
    detail: dict[str, Any],
    cost: dict[str, Any] | None,
    cfg: PricingConfig,
    *,
    summary: dict[str, Any] | None = None,
    skip_excluded: bool = True,
    require_cost: bool = True,
) -> dict[str, Any] | None:
    """Attach category + pricing from already-fetched detail/cost payloads."""
    if skip_excluded and item_excluded(item_id, cfg):
        return None

    row: dict[str, Any] = {
        "id": item_id,
        "displayName": detail.get("displayName")
        or (summary or {}).get("displayName")
        or item_id,
        "modId": detail.get("modId") or (summary or {}).get("modId"),
        "modName": detail.get("modName"),
        "tags": detail.get("tags") or [],
        "creativeTabs": detail.get("creativeTabs") or [],
        "category": categorize(detail),
    }
    # Raw bridge iconUrl (absolute); API layer may rewrite to /api/icons/...
    icon = detail.get("iconUrl") or (summary or {}).get("iconUrl")
    if icon:
        row["iconUrl"] = icon

    if not accept_cost(cost, require_valid=cfg.require_ca_valid):
        if require_cost:
            return None
        row["score"] = cost.get("score") if cost else None
        row["tier"] = cost.get("tier") if cost else None
        row["valid"] = cost.get("valid") if cost else None
        row["cost_error"] = (cost or {}).get("error") or "COST_REJECTED"
        row["ready"] = (cost or {}).get("ready")
        _attach_geo(row, cost)
        row["pricing_source"] = None
        row["pricing_source_label"] = None
        row["pricing_notes"] = []
        return row

    ca_score = float(cost["score"])
    applied = apply_pricing_rules(
        item_id=item_id,
        mod_id=row.get("modId"),
        tags=row.get("tags") or [],
        ca_score=ca_score,
        rules=cfg.rules,
    )

    pricing_basis = "score"
    if applied.buy_vss_override is not None:
        pricing_basis = "absolute_vss"
        priced = buy_and_sell_from_vss(
            applied.buy_vss_override,
            fee=cfg.fee,
            denoms=cfg.denoms,
            sell_prefer_low=cfg.sell_prefer_low,
            ca_score=ca_score,
        )
    else:
        priced = buy_and_sell(
            applied.effective_score,
            scale=cfg.scale,
            min_vss=cfg.min_vss,
            fee=cfg.fee,
            denoms=cfg.denoms,
            sell_prefer_low=cfg.sell_prefer_low,
        )

    row["score"] = cost.get("score")
    row["tier"] = cost.get("tier")
    row["valid"] = cost.get("valid")
    row["ready"] = cost.get("ready")
    _attach_geo(row, cost)
    row.update(priced)
    row["score"] = cost.get("score")
    row["effective_score"] = applied.effective_score
    row["ca_buy_vss"] = buy_and_sell(
        ca_score,
        scale=cfg.scale,
        min_vss=cfg.min_vss,
        fee=cfg.fee,
        denoms=cfg.denoms,
        sell_prefer_low=cfg.sell_prefer_low,
    )["buy_vss"]
    row["pricing_source"] = applied.pricing_source
    row["pricing_source_label"] = PRICING_SOURCE_LABELS.get(
        applied.pricing_source, applied.pricing_source
    )
    row["pricing_notes"] = list(applied.pricing_notes)
    row["applied_multiplier"] = applied.applied_multiplier
    row["pricing_basis"] = pricing_basis
    row["config_scale"] = cfg.scale
    row["min_vss"] = cfg.min_vss
    return row


def _attach_geo(row: dict[str, Any], cost: dict[str, Any] | None) -> None:
    geo = (cost or {}).get("geo") if isinstance(cost, dict) else None
    if not isinstance(geo, dict):
        row["geo_complete"] = None
        row["geo_scanned"] = None
        row["geo_scanning"] = None
        row["geo_phase"] = None
        row["geo_progress"] = None
        return
    row["geo_complete"] = geo.get("complete")
    row["geo_scanned"] = geo.get("scanned")
    row["geo_scanning"] = geo.get("scanning")
    row["geo_phase"] = geo.get("phase")
    row["geo_progress"] = geo.get("progressPercent")
