"""Item inclusion filters for shop export."""

from __future__ import annotations

from typing import Any, Sequence


def is_excluded(
    item_id: str,
    *,
    prefixes: Sequence[str] = (),
    suffixes: Sequence[str] = (),
    contains: Sequence[str] = (),
    mod_ids: Sequence[str] = (),
    exact_ids: Sequence[str] = (),
) -> bool:
    """Return True if item_id matches any exclusion rule.

    Matching rules (any hit → excluded):
    - exact_ids: full registry id equality
    - mod_ids: namespace before ':' (e.g. ``jei`` matches ``jei:…``)
    - prefixes: startswith (also matches exact equal)
    - suffixes: endswith
    - contains: substring anywhere in the full id (use sparingly)
    """
    if item_id in exact_ids:
        return True
    ns, _, _rest = item_id.partition(":")
    if ns and ns in mod_ids:
        return True
    for p in prefixes:
        if item_id == p or item_id.startswith(p):
            return True
    for s in suffixes:
        if item_id.endswith(s):
            return True
    for c in contains:
        if c and c in item_id:
            return True
    return False


def accept_cost(cost: dict[str, Any] | None, *, require_valid: bool = True) -> bool:
    if not cost:
        return False
    if cost.get("error"):
        return False
    if require_valid and cost.get("valid") is False:
        return False
    score = cost.get("score")
    if score is None:
        return False
    try:
        s = float(score)
    except (TypeError, ValueError):
        return False
    return s == s and s > 0
