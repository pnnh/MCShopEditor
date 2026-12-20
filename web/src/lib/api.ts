import type { PricingConfigPublic } from "./pricing";
import type {
  AppendShopMerchantsResult,
  CacheOverview,
  HealthResponse,
  ItemDetail,
  ItemsPage,
  ShopCategory,
  ShopDocument,
  ShopSummary,
} from "./types";

async function readError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) {
      return body.detail.map((d: { msg?: string }) => d.msg || JSON.stringify(d)).join("; ");
    }
    return JSON.stringify(body);
  } catch {
    return res.statusText || `HTTP ${res.status}`;
  }
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch("/api/health", { cache: "no-store" });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function fetchItems(
  q: string,
  page: number,
  pageSize = 64,
): Promise<ItemsPage> {
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  params.set("page", String(page));
  params.set("pageSize", String(pageSize));
  const res = await fetch(`/api/items?${params}`, { cache: "no-store" });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function fetchItemDetail(id: string): Promise<ItemDetail> {
  const res = await fetch(`/api/items/${encodeURIComponent(id)}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function fetchPricingConfig(): Promise<PricingConfigPublic> {
  const res = await fetch("/api/config/pricing", { cache: "no-store" });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function fetchExchangeCategory(): Promise<ShopCategory> {
  const res = await fetch("/api/config/exchange", { cache: "no-store" });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function fetchCacheStatus(): Promise<CacheOverview> {
  const res = await fetch("/api/cache/status", { cache: "no-store" });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function startCacheRefresh(): Promise<{
  started?: boolean;
  pid?: number;
  cache?: CacheOverview;
}> {
  const res = await fetch("/api/cache/refresh", {
    method: "POST",
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export function iconUrlFromItemId(id?: string | null): string | null {
  const text = (id || "").trim();
  const idx = text.indexOf(":");
  if (idx <= 0 || idx === text.length - 1) return null;
  const ns = text.slice(0, idx);
  const path = text.slice(idx + 1);
  return `/api/icons/${encodeURIComponent(ns)}/${path
    .split("/")
    .map(encodeURIComponent)
    .join("/")}.png`;
}

export async function fetchShops(): Promise<{ dir?: string; shops: ShopSummary[] }> {
  const res = await fetch("/api/shops", { cache: "no-store" });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function createShop(id: string, name?: string): Promise<ShopDocument> {
  const res = await fetch("/api/shops", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, name }),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function uploadShop(
  file: File,
  filename: string,
  overwrite = false,
): Promise<ShopDocument> {
  const params = new URLSearchParams({ filename, overwrite: overwrite ? "true" : "false" });
  const res = await fetch(`/api/shops/upload?${params}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function fetchShop(id: string): Promise<ShopDocument> {
  const res = await fetch(`/api/shops/${encodeURIComponent(id)}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function saveShop(id: string, doc: ShopDocument): Promise<ShopDocument> {
  const res = await fetch(`/api/shops/${encodeURIComponent(id)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(doc),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}

export async function deleteShop(id: string): Promise<void> {
  const res = await fetch(`/api/shops/${encodeURIComponent(id)}`, {
    method: "DELETE",
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readError(res));
}

export function shopDownloadUrl(id: string): string {
  return `/api/shops/${encodeURIComponent(id)}/download`;
}

export async function appendShopMerchants(
  shopId: string,
  payload: {
    categoryId: string;
    itemId: string;
    trades: { tradeType: "buy" | "sell"; money: number }[];
    count?: number;
  },
): Promise<AppendShopMerchantsResult> {
  const res = await fetch(`/api/shops/${encodeURIComponent(shopId)}/merchants`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await readError(res));
  return res.json();
}
