"""FastAPI service wrapping scripts/catalog + MCFusionAgent bridge."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from catalog import (  # noqa: E402
    JeiQuery,
    collect_unique_item_summaries,
    enrich_item,
    load_pricing_config,
    paginate_items,
    parse_jei_query,
)
from fusion_client import (  # noqa: E402
    FusionClient,
    FusionConnectionError,
    FusionError,
    FusionRpcError,
)
from icons import public_icon_url, validate_icon_rel  # noqa: E402

app = FastAPI(title="MCShopEditor API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_pricing = None
_LIST_CACHE_TTL_SEC = 20.0
_LIST_CACHE_MAX = 32
_list_cache: dict[tuple[str | None, str | None, str | None], tuple[float, list[dict[str, Any]]]] = {}


def _unique_list_for_query(client: FusionClient, parsed: JeiQuery) -> list[dict[str, Any]]:
    """Cache unique JEI matches briefly so paging does not rescan every request."""
    key = (parsed.query, parsed.namespace, parsed.tag)
    now = time.monotonic()
    hit = _list_cache.get(key)
    if hit and now - hit[0] < _LIST_CACHE_TTL_SEC:
        return hit[1]
    items = collect_unique_item_summaries(
        client,
        query=parsed.query,
        namespace=parsed.namespace,
        tag=parsed.tag,
    )
    _list_cache[key] = (now, items)
    if len(_list_cache) > _LIST_CACHE_MAX:
        oldest = min(_list_cache, key=lambda k: _list_cache[k][0])
        del _list_cache[oldest]
    return items


def get_pricing():
    global _pricing
    if _pricing is None:
        _pricing = load_pricing_config()
    return _pricing


def get_client() -> FusionClient:
    try:
        return FusionClient.from_args()
    except FusionError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e


def raise_bridge(exc: Exception) -> None:
    if isinstance(exc, FusionConnectionError):
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if isinstance(exc, FusionRpcError):
        msg = str(exc)
        code = 502
        if "鉴权" in msg or "401" in msg or "403" in msg or "UNAUTHORIZED" in msg:
            code = 401
        if "不存在" in msg or "404" in msg:
            code = 404
        if "不可用" in msg or "503" in msg:
            code = 503
        raise HTTPException(status_code=code, detail=msg) from exc
    if isinstance(exc, FusionError):
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    raise HTTPException(status_code=500, detail=str(exc)) from exc


def with_public_icon(item: dict[str, Any]) -> dict[str, Any]:
    """Copy item and rewrite bridge iconUrl → /api/icons/... for the browser."""
    out = dict(item)
    proxied = public_icon_url(icon_url=out.get("iconUrl"), item_id=out.get("id"))
    if proxied:
        out["iconUrl"] = proxied
    else:
        out.pop("iconUrl", None)
    return out


@app.get("/api/health")
def health() -> dict[str, Any]:
    out: dict[str, Any] = {"ok": True, "service": "mcshopeditor-api"}
    try:
        client = FusionClient.from_args()
        out["bridge"] = {"url": client.base_url, "reachable": False}
        caps = client.capabilities()
        tools = caps.get("tools") or {}
        icons = tools.get("icons") if isinstance(tools, dict) else None
        out["bridge"]["reachable"] = True
        out["bridge"]["capabilities"] = {
            "tools": tools,
            "side": caps.get("side"),
            "modVersion": caps.get("modVersion") or caps.get("version"),
        }
        out["bridge"]["iconsAvailable"] = bool(
            isinstance(icons, dict) and icons.get("available")
        )
        try:
            cost_status = client.cost_status()
        except FusionError:
            cost_status = None
        if isinstance(cost_status, dict):
            geo = cost_status.get("geo") if isinstance(cost_status.get("geo"), dict) else {}
            out["bridge"]["cost"] = {
                "ready": cost_status.get("ready"),
                "geoComplete": geo.get("complete"),
                "geoScanning": geo.get("scanning"),
                "geoPhase": geo.get("phase"),
                "geoProgress": geo.get("progressPercent"),
            }
    except FusionError as e:
        out["bridge"] = {"reachable": False, "error": str(e), "iconsAvailable": False}
    except Exception as e:
        out["bridge"] = {"reachable": False, "error": str(e), "iconsAvailable": False}
    return out


@app.get("/api/config/pricing")
def pricing_config() -> dict[str, Any]:
    """Public pricing knobs for Web preview (no secrets)."""
    cfg = get_pricing()
    return {
        "scale": cfg.scale,
        "min_vss": cfg.min_vss,
        "fee": cfg.fee,
        "sell_prefer_low": cfg.sell_prefer_low,
        "min_scale": 1.0,
        "max_scale": 1000.0,
        "preset_scales": [1, 5, 10, 20, 50, 100],
        "denominations": [
            {"id": d.id, "kind": d.kind, "value": d.value, "aliases": list(d.aliases)}
            for d in cfg.denoms
        ],
    }


@app.get("/api/items")
def list_items(
    q: str | None = Query(None, description="JEI-like search: text, @mod, #tag"),
    page: int = Query(0, ge=0),
    page_size: int = Query(64, ge=1, le=256, alias="pageSize"),
) -> dict[str, Any]:
    parsed = parse_jei_query(q)
    client = get_client()
    try:
        unique_items = _unique_list_for_query(client, parsed)
    except (FusionConnectionError, FusionRpcError, FusionError) as e:
        raise_bridge(e)
        raise  # pragma: no cover

    page_items, total, total_pages = paginate_items(unique_items, page, page_size)
    return {
        "items": [
            with_public_icon(
                {
                    "id": it.get("id"),
                    "displayName": it.get("displayName"),
                    "modId": it.get("modId"),
                    "iconUrl": it.get("iconUrl"),
                }
            )
            for it in page_items
        ],
        "page": page,
        "pageSize": page_size,
        "total": total,
        "totalPages": total_pages,
        "parsedQuery": {
            "query": parsed.query,
            "namespace": parsed.namespace,
            "tag": parsed.tag,
        },
    }


@app.get("/api/icons/{icon_path:path}")
def get_icon(icon_path: str) -> Response:
    """Proxy bridge /iconscache/... with server-side Bearer (no token in browser)."""
    try:
        rel = validate_icon_rel(icon_path)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    client = get_client()
    try:
        body, hdrs = client.fetch_icon_png(rel)
    except (FusionConnectionError, FusionRpcError, FusionError) as e:
        raise_bridge(e)
        raise  # pragma: no cover

    return Response(
        content=body,
        media_type=hdrs.get("content-type") or "image/png",
        headers={
            "Cache-Control": hdrs.get("cache-control") or "public, max-age=86400",
        },
    )


@app.get("/api/items/{item_id:path}")
def get_item_detail(item_id: str) -> dict[str, Any]:
    """Return enriched item with price/category suggestions.

    item_id may contain a colon (minecraft:diamond); path converter keeps it.
    """
    item_id = item_id.strip()
    if not item_id or ":" not in item_id:
        raise HTTPException(
            status_code=400,
            detail="物品 ID 须为 namespace:path 形式，例如 minecraft:diamond",
        )

    client = get_client()
    cfg = get_pricing()
    try:
        row = enrich_item(
            client,
            item_id,
            cfg,
            skip_excluded=False,
            require_cost=False,
        )
    except (FusionConnectionError, FusionRpcError, FusionError) as e:
        raise_bridge(e)
        raise  # pragma: no cover

    if row is None:
        raise HTTPException(status_code=404, detail=f"未找到物品：{item_id}")
    return with_public_icon(row)
