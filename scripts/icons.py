"""Map MCFusionAgent iconUrl / item ids to local FastAPI proxy paths."""

from __future__ import annotations

import re

_ICONCACHE = "/iconscache/"
# Bridge IconPaths: lowercase alnum + . _ - (path may contain /)
_SAFE_SEG = re.compile(r"^[a-z0-9._\-]+$", re.IGNORECASE)


def item_id_to_icon_rel(item_id: str) -> str | None:
    """minecraft:diamond → minecraft/diamond.png"""
    item_id = (item_id or "").strip()
    if ":" not in item_id:
        return None
    ns, _, path = item_id.partition(":")
    if not ns or not path or ".." in path or path.startswith("/"):
        return None
    return f"{ns}/{path}.png"


def icon_rel_from_url(icon_url: str) -> str | None:
    """Extract relative path after /iconscache/ from an absolute bridge URL."""
    url = (icon_url or "").strip()
    if not url:
        return None
    idx = url.find(_ICONCACHE)
    if idx < 0:
        return None
    rel = url[idx + len(_ICONCACHE) :].split("?", 1)[0].lstrip("/")
    if not rel or ".." in rel or not rel.lower().endswith(".png"):
        return None
    return rel


def public_icon_url(*, icon_url: str | None = None, item_id: str | None = None) -> str | None:
    """Prefer rewriting bridge iconUrl; only then fall back to item id.

    When the bridge omits iconUrl (icons disabled), returns None so the UI
    keeps placeholders instead of hammering a dead proxy.
    """
    rel = icon_rel_from_url(icon_url) if icon_url else None
    if not rel:
        return None
    # item_id unused for inventing URLs — kept for call-site clarity / future use
    _ = item_id
    return f"/api/icons/{rel}"


def validate_icon_rel(rel: str) -> str:
    """Normalize and validate icon cache relative path; raise ValueError if bad."""
    rel = (rel or "").strip().lstrip("/")
    if not rel or ".." in rel or "//" in rel or not rel.lower().endswith(".png"):
        raise ValueError("图标路径无效")
    parts = rel.split("/")
    if len(parts) < 2:
        raise ValueError("图标路径须为 namespace/path.png")
    for i, part in enumerate(parts):
        if not part:
            raise ValueError("图标路径含空段")
        check = part[:-4] if i == len(parts) - 1 and part.lower().endswith(".png") else part
        if not check or not _SAFE_SEG.match(check):
            raise ValueError(f"非法路径段：{part}")
    return rel
