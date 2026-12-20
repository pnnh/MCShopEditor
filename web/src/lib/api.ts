import type { PricingConfigPublic } from "./pricing";
import type {
  CacheOverview,
  HealthResponse,
  ItemDetail,
  ItemsPage,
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
