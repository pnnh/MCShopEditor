"""Map Complexity Analyzer scores to ViScriptShop payment tiers (max 2, truncate remainder)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Sequence


@dataclass(frozen=True)
class Denom:
    id: str
    kind: str  # virtual | item
    value: int
    aliases: tuple[str, ...] = ()


DEFAULT_DENOMS: tuple[Denom, ...] = (
    Denom("vss_gold", "virtual", 1),
    Denom("lightmanscurrency:coin_copper", "item", 10),
    Denom("lightmanscurrency:coin_iron", "item", 100),
    Denom("lightmanscurrency:coin_gold", "item", 1000),
    Denom("lightmanscurrency:coin_emerald", "item", 10000, ("minecraft:emerald",)),
    Denom("lightmanscurrency:coin_diamond", "item", 100000),
    Denom("lightmanscurrency:coin_netherite", "item", 1000000),
)


@dataclass(frozen=True)
class TierPay:
    denom_id: str
    kind: str
    count: int


@dataclass(frozen=True)
class PricedOffer:
    vss_units: int
    tiers: tuple[TierPay, ...]
    truncated_vss: int


def score_to_vss(score: float, scale: float = 10.0, min_vss: float = 1.0) -> int:
    if score != score or score <= 0:
        return 0
    if scale < 1.0:
        scale = 1.0
    return max(int(min_vss), int(score * scale))


def pack_two_tiers(
    amount_vss: int,
    denoms: Sequence[Denom] = DEFAULT_DENOMS,
    *,
    prefer_low: bool = False,
) -> PricedOffer:
    """Greedy into at most 2 tiers; remainder below the 2nd tier is discarded (抹零)."""
    if amount_vss <= 0:
        return PricedOffer(0, (), 0)
    if prefer_low:
        return _pack_prefer_low(amount_vss, list(denoms))

    remaining = amount_vss
    tiers: list[TierPay] = []
    for d in sorted(denoms, key=lambda x: x.value, reverse=True):
        if remaining < d.value:
            continue
        count = remaining // d.value
        if count <= 0:
            continue
        tiers.append(TierPay(d.id, d.kind, int(count)))
        remaining -= count * d.value
        if len(tiers) == 2:
            break
    return PricedOffer(amount_vss, tuple(tiers), remaining)


def _pack_prefer_low(amount_vss: int, denoms: Sequence[Denom]) -> PricedOffer:
    ascending = sorted(denoms, key=lambda x: x.value)
    usable = [d for d in ascending if d.value <= amount_vss]
    if not usable:
        return PricedOffer(amount_vss, (), amount_vss)
    if len(usable) == 1:
        high = usable[0]
        count = amount_vss // high.value
        rem = amount_vss - count * high.value
        return PricedOffer(amount_vss, (TierPay(high.id, high.kind, count),), rem)

    primary = usable[-1]
    secondary = usable[-2]
    c1 = amount_vss // primary.value
    rem = amount_vss - c1 * primary.value
    c2 = rem // secondary.value
    truncated = rem - c2 * secondary.value
    tiers = [TierPay(primary.id, primary.kind, c1)]
    if c2 > 0:
        tiers.append(TierPay(secondary.id, secondary.kind, c2))
    return PricedOffer(amount_vss, tuple(t for t in tiers if t.count > 0)[:2], truncated)


def buy_and_sell(
    score: float,
    *,
    scale: float = 10.0,
    min_vss: float = 1.0,
    fee: float = 0.20,
    denoms: Sequence[Denom] = DEFAULT_DENOMS,
    sell_prefer_low: bool = True,
) -> dict[str, Any]:
    buy_vss = score_to_vss(score, scale, min_vss)
    buy = pack_two_tiers(buy_vss, denoms, prefer_low=False)
    sell_vss = int(buy_vss * (1.0 - fee))
    sell = pack_two_tiers(sell_vss, denoms, prefer_low=sell_prefer_low)
    return {
        "score": score,
        "buy_vss": buy.vss_units,
        "buy_tiers": [t.__dict__ for t in buy.tiers],
        "buy_truncated_vss": buy.truncated_vss,
        "sell_vss": sell.vss_units,
        "sell_tiers": [t.__dict__ for t in sell.tiers],
        "sell_truncated_vss": sell.truncated_vss,
        "fee": fee,
    }


def denoms_from_config(entries: Iterable[dict[str, Any]]) -> tuple[Denom, ...]:
    out: list[Denom] = []
    for e in entries:
        out.append(
            Denom(
                id=str(e["id"]),
                kind=str(e.get("kind", "item")),
                value=int(e["value"]),
                aliases=tuple(e.get("aliases") or ()),
            )
        )
    return tuple(out)
