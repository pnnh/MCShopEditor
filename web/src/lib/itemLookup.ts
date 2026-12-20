import { fetchItemDetail, iconUrlFromItemId } from "./api";
import type { ItemSummary } from "./types";

const cache = new Map<string, ItemSummary>();
const pending = new Map<string, Promise<ItemSummary>>();

function fallbackSummary(id: string): ItemSummary {
  const ns = id.includes(":") ? id.split(":")[0] : "";
  return {
    id,
    displayName: id,
    modId: ns,
    iconUrl: iconUrlFromItemId(id),
  };
}

export function peekItemSummary(id: string): ItemSummary | null {
  return cache.get(id) || null;
}

export async function lookupItemSummary(id: string): Promise<ItemSummary> {
  const key = id.trim();
  if (!key.includes(":")) return fallbackSummary(key);
  const hit = cache.get(key);
  if (hit) return hit;
  const inflight = pending.get(key);
  if (inflight) return inflight;
  const task = fetchItemDetail(key)
    .then((detail) => {
      const row: ItemSummary = {
        id: detail.id || key,
        displayName: detail.displayName || key,
        modId: detail.modId || key.split(":")[0],
        iconUrl: detail.iconUrl || iconUrlFromItemId(key),
      };
      cache.set(key, row);
      return row;
    })
    .catch(() => {
      const row = fallbackSummary(key);
      cache.set(key, row);
      return row;
    })
    .finally(() => {
      pending.delete(key);
    });
  pending.set(key, task);
  return task;
}

export async function lookupItemSummaries(
  ids: string[],
): Promise<Record<string, ItemSummary>> {
  const unique = [...new Set(ids.map((id) => id.trim()).filter((id) => id.includes(":")))];
  const rows = await Promise.all(unique.map((id) => lookupItemSummary(id)));
  const out: Record<string, ItemSummary> = {};
  for (const row of rows) out[row.id] = row;
  return out;
}
