"""Post-CA pricing rules: exact overrides, multipliers, soft tag adjusts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence


@dataclass(frozen=True)
class ExactOverride:
    """Force absolute buy_vss and/or replace CA score before conversion."""

    item_id: str
    buy_vss: int | None = None
    score: float | None = None
    note: str = ""


@dataclass(frozen=True)
class MultiplierRule:
    """Multiply effective CA score. Match by id, namespace, or tag (substring or full)."""

    multiplier: float
    item_id: str | None = None
    namespace: str | None = None
    tag: str | None = None  # exact tag id
    tag_contains: str | None = None  # substring in any tag
    note: str = ""


@dataclass(frozen=True)
class SoftMultiplierRule:
    """Multiplier that only applies when CA score is at or below max_ca_score."""

    multiplier: float
    max_ca_score: float
    tag_contains: str | None = None
    tag: str | None = None
    note: str = ""


@dataclass
class PricingRules:
    overrides: dict[str, ExactOverride] = field(default_factory=dict)
    multipliers: list[MultiplierRule] = field(default_factory=list)
    soft_multipliers: list[SoftMultiplierRule] = field(default_factory=list)


@dataclass
class RuleApplication:
    """Result of applying rules to a CA score."""

    ca_score: float
    effective_score: float
    buy_vss_override: int | None
    pricing_source: str  # ca_only | override | adjusted
    pricing_notes: list[str] = field(default_factory=list)
    applied_multiplier: float = 1.0


def _parse_override(entry: dict[str, Any]) -> ExactOverride | None:
    item_id = str(entry.get("id") or "").strip()
    if not item_id:
        return None
    buy_raw = entry.get("buy_vss", None)
    score_raw = entry.get("score", None)
    buy_vss = int(buy_raw) if buy_raw is not None else None
    score = float(score_raw) if score_raw is not None else None
    if buy_vss is None and score is None:
        return None
    return ExactOverride(
        item_id=item_id,
        buy_vss=buy_vss,
        score=score,
        note=str(entry.get("note") or ""),
    )


def _parse_multiplier(entry: dict[str, Any]) -> MultiplierRule | None:
    try:
        mult = float(entry.get("multiplier", 1.0))
    except (TypeError, ValueError):
        return None
    if mult == 1.0 and not entry.get("note"):
        # still allow explicit 1.0 with note; skip noop without match keys
        pass
    item_id = (entry.get("id") or None) and str(entry["id"]).strip() or None
    namespace = (entry.get("namespace") or None) and str(entry["namespace"]).strip() or None
    tag = (entry.get("tag") or None) and str(entry["tag"]).strip() or None
    tag_contains = (
        (entry.get("tag_contains") or None) and str(entry["tag_contains"]).strip() or None
    )
    if not any((item_id, namespace, tag, tag_contains)):
        return None
    return MultiplierRule(
        multiplier=mult,
        item_id=item_id,
        namespace=namespace,
        tag=tag,
        tag_contains=tag_contains,
        note=str(entry.get("note") or ""),
    )


def _parse_soft(entry: dict[str, Any]) -> SoftMultiplierRule | None:
    try:
        mult = float(entry.get("multiplier", 1.0))
        max_score = float(entry.get("max_ca_score", 0.0))
    except (TypeError, ValueError):
        return None
    tag = (entry.get("tag") or None) and str(entry["tag"]).strip() or None
    tag_contains = (
        (entry.get("tag_contains") or None) and str(entry["tag_contains"]).strip() or None
    )
    if not tag and not tag_contains:
        return None
    return SoftMultiplierRule(
        multiplier=mult,
        max_ca_score=max_score,
        tag=tag,
        tag_contains=tag_contains,
        note=str(entry.get("note") or ""),
    )


def rules_from_config(section: dict[str, Any] | None) -> PricingRules:
    section = section or {}
    rules = PricingRules()
    for raw in section.get("overrides") or []:
        if isinstance(raw, dict):
            ov = _parse_override(raw)
            if ov:
                rules.overrides[ov.item_id] = ov
    for raw in section.get("multipliers") or []:
        if isinstance(raw, dict):
            m = _parse_multiplier(raw)
            if m:
                rules.multipliers.append(m)
    for raw in section.get("soft_multipliers") or []:
        if isinstance(raw, dict):
            s = _parse_soft(raw)
            if s:
                rules.soft_multipliers.append(s)
    return rules


def _tag_match(tags: Sequence[str], tag: str | None, tag_contains: str | None) -> bool:
    if tag and tag in tags:
        return True
    if tag_contains:
        return any(tag_contains in t for t in tags)
    return False


def _multiplier_matches(
    rule: MultiplierRule, item_id: str, mod_id: str | None, tags: Sequence[str]
) -> bool:
    if rule.item_id and rule.item_id == item_id:
        return True
    if rule.namespace and mod_id and rule.namespace == mod_id:
        return True
    if rule.tag or rule.tag_contains:
        return _tag_match(tags, rule.tag, rule.tag_contains)
    return False


def apply_pricing_rules(
    *,
    item_id: str,
    mod_id: str | None,
    tags: Sequence[str],
    ca_score: float,
    rules: PricingRules,
) -> RuleApplication:
    """Apply override → multipliers → soft multipliers.

    Exact override with buy_vss short-circuits score conversion (caller uses override).
    Exact override with only score replaces CA score, then multipliers still apply
    unless buy_vss is also set (full short-circuit).
    """
    notes: list[str] = []
    ov = rules.overrides.get(item_id)

    if ov and ov.buy_vss is not None:
        note = ov.note or f"override buy_vss={ov.buy_vss}"
        notes.append(note)
        base = float(ov.score) if ov.score is not None else ca_score
        return RuleApplication(
            ca_score=ca_score,
            effective_score=base,
            buy_vss_override=int(ov.buy_vss),
            pricing_source="override",
            pricing_notes=notes,
            applied_multiplier=1.0,
        )

    score = float(ov.score) if (ov and ov.score is not None) else float(ca_score)
    if ov and ov.score is not None:
        notes.append(ov.note or f"override score={ov.score}")

    product = 1.0
    for m in rules.multipliers:
        if not _multiplier_matches(m, item_id, mod_id, tags):
            continue
        product *= m.multiplier
        notes.append(m.note or f"×{m.multiplier}")

    for s in rules.soft_multipliers:
        if ca_score > s.max_ca_score:
            continue
        if not _tag_match(list(tags), s.tag, s.tag_contains):
            continue
        product *= s.multiplier
        notes.append(s.note or f"soft ×{s.multiplier} (score≤{s.max_ca_score})")

    effective = score * product
    if ov and ov.score is not None:
        source = "override" if product == 1.0 else "adjusted"
    elif product != 1.0:
        source = "adjusted"
    else:
        source = "ca_only"

    return RuleApplication(
        ca_score=ca_score,
        effective_score=effective,
        buy_vss_override=None,
        pricing_source=source,
        pricing_notes=notes,
        applied_multiplier=product,
    )


def buy_and_sell_from_vss(
    buy_vss: int,
    *,
    fee: float,
    denoms: Sequence[Any],
    sell_prefer_low: bool,
    ca_score: float,
) -> dict[str, Any]:
    """Pack tiers from an absolute buy_vss (used by overrides)."""
    from pricing import pack_two_tiers

    buy_vss = max(0, int(buy_vss))
    buy = pack_two_tiers(buy_vss, denoms, prefer_low=False)
    sell_vss = int(buy_vss * (1.0 - fee))
    sell = pack_two_tiers(sell_vss, denoms, prefer_low=sell_prefer_low)
    return {
        "score": ca_score,
        "buy_vss": buy.vss_units,
        "buy_tiers": [t.__dict__ for t in buy.tiers],
        "buy_truncated_vss": buy.truncated_vss,
        "sell_vss": sell.vss_units,
        "sell_tiers": [t.__dict__ for t in sell.tiers],
        "sell_truncated_vss": sell.truncated_vss,
        "fee": fee,
    }


PRICING_SOURCE_LABELS = {
    "ca_only": "仅 CA",
    "override": "已覆盖",
    "adjusted": "CA + 规则调整",
}
