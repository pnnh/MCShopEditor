import type { TierPay } from "./types";

export type Denom = {
  id: string;
  kind: string;
  value: number;
  aliases?: string[];
};

export type PricingConfigPublic = {
  scale: number;
  min_vss: number;
  fee: number;
  sell_prefer_low: boolean;
  min_scale: number;
  max_scale: number;
  preset_scales: number[];
  denominations: Denom[];
};

export const SCALE_STORAGE_KEY = "mcshopeditor.vssScale";
export const DEFAULT_PRESETS = [1, 5, 10, 20, 50, 100];
export const DEFAULT_MAX_SCALE = 1000;
export const DEFAULT_MIN_SCALE = 1;
/** Cap packed VSS to keep UI / Number safe */
export const MAX_VSS = 1_000_000_000_000;

export const FALLBACK_DENOMS: Denom[] = [
  { id: "vss_gold", kind: "virtual", value: 1 },
  { id: "lightmanscurrency:coin_copper", kind: "item", value: 10 },
  { id: "lightmanscurrency:coin_iron", kind: "item", value: 100 },
  { id: "lightmanscurrency:coin_gold", kind: "item", value: 1000 },
  { id: "lightmanscurrency:coin_emerald", kind: "item", value: 10000 },
  { id: "lightmanscurrency:coin_diamond", kind: "item", value: 100000 },
  { id: "lightmanscurrency:coin_netherite", kind: "item", value: 1000000 },
];

export function clampScale(
  raw: number,
  min = DEFAULT_MIN_SCALE,
  max = DEFAULT_MAX_SCALE,
): number {
  if (!Number.isFinite(raw)) return 10;
  return Math.min(max, Math.max(min, raw));
}

export function readStoredScale(fallback = 10): number {
  if (typeof window === "undefined") return fallback;
  try {
    const raw = window.localStorage.getItem(SCALE_STORAGE_KEY);
    if (raw == null || raw === "") return fallback;
    return clampScale(Number(raw));
  } catch {
    return fallback;
  }
}

export function writeStoredScale(scale: number): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(SCALE_STORAGE_KEY, String(clampScale(scale)));
  } catch {
    /* ignore quota */
  }
}

export function scoreToVss(
  score: number,
  scale: number,
  minVss: number,
): number {
  if (!Number.isFinite(score) || score <= 0) return 0;
  const s = clampScale(scale);
  const v = Math.max(Math.floor(minVss), Math.floor(score * s));
  return Math.min(MAX_VSS, v);
}

function packHighFirst(amount: number, denoms: Denom[]): {
  tiers: TierPay[];
  truncated: number;
} {
  let remaining = amount;
  const tiers: TierPay[] = [];
  const ordered = [...denoms].sort((a, b) => b.value - a.value);
  for (const d of ordered) {
    if (remaining < d.value) continue;
    const count = Math.floor(remaining / d.value);
    if (count <= 0) continue;
    tiers.push({ denom_id: d.id, kind: d.kind, count });
    remaining -= count * d.value;
    if (tiers.length === 2) break;
  }
  return { tiers, truncated: remaining };
}

function packPreferLow(amount: number, denoms: Denom[]): {
  tiers: TierPay[];
  truncated: number;
} {
  const ascending = [...denoms].sort((a, b) => a.value - b.value);
  const usable = ascending.filter((d) => d.value <= amount);
  if (usable.length === 0) return { tiers: [], truncated: amount };
  if (usable.length === 1) {
    const high = usable[0];
    const count = Math.floor(amount / high.value);
    return {
      tiers: [{ denom_id: high.id, kind: high.kind, count }],
      truncated: amount - count * high.value,
    };
  }
  const primary = usable[usable.length - 1];
  const secondary = usable[usable.length - 2];
  const c1 = Math.floor(amount / primary.value);
  let rem = amount - c1 * primary.value;
  const c2 = Math.floor(rem / secondary.value);
  rem -= c2 * secondary.value;
  const tiers: TierPay[] = [{ denom_id: primary.id, kind: primary.kind, count: c1 }];
  if (c2 > 0) {
    tiers.push({ denom_id: secondary.id, kind: secondary.kind, count: c2 });
  }
  return { tiers: tiers.filter((t) => t.count > 0).slice(0, 2), truncated: rem };
}

export function packTwoTiers(
  amountVss: number,
  denoms: Denom[],
  preferLow: boolean,
): { vss: number; tiers: TierPay[]; truncated: number } {
  const amount = Math.min(MAX_VSS, Math.max(0, Math.floor(amountVss)));
  if (amount <= 0) return { vss: 0, tiers: [], truncated: 0 };
  const packed = preferLow
    ? packPreferLow(amount, denoms)
    : packHighFirst(amount, denoms);
  return { vss: amount, tiers: packed.tiers, truncated: packed.truncated };
}

export type ScaledQuote = {
  buy_vss: number;
  sell_vss: number;
  buy_tiers: TierPay[];
  sell_tiers: TierPay[];
  buy_truncated_vss: number;
  sell_truncated_vss: number;
  ca_buy_vss: number;
  scale: number;
};

export function quoteFromDetail(
  detail: {
    buy_vss?: number;
    fee?: number;
    min_vss?: number;
    effective_score?: number;
    score?: number | null;
    pricing_basis?: string | null;
    config_scale?: number;
  } | null,
  scale: number,
  pricingConfig: PricingConfigPublic | null,
): ScaledQuote | null {
  if (!detail || detail.buy_vss == null) return null;
  const fee = detail.fee ?? pricingConfig?.fee ?? 0.2;
  const minVss = detail.min_vss ?? pricingConfig?.min_vss ?? 1;
  const denoms = pricingConfig?.denominations?.length
    ? pricingConfig.denominations
    : FALLBACK_DENOMS;
  return quoteAtScale({
    effectiveScore: detail.effective_score,
    caScore: detail.score,
    fee,
    minVss,
    scale,
    denoms,
    sellPreferLow: pricingConfig?.sell_prefer_low ?? true,
    pricingBasis: detail.pricing_basis,
    serverBuyVss: detail.buy_vss,
    configScale: detail.config_scale ?? pricingConfig?.scale ?? 10,
  });
}

export function quoteAtScale(opts: {
  effectiveScore: number | null | undefined;
  caScore: number | null | undefined;
  fee: number;
  minVss: number;
  scale: number;
  denoms: Denom[];
  sellPreferLow: boolean;
  /** Absolute override buy at config_scale; rescale by user/config */
  pricingBasis?: string | null;
  serverBuyVss?: number | null;
  configScale?: number | null;
}): ScaledQuote {
  const scale = clampScale(opts.scale);
  const denoms = opts.denoms.length ? opts.denoms : FALLBACK_DENOMS;
  const fee = opts.fee ?? 0.2;
  const minVss = opts.minVss ?? 1;

  let buyVss: number;
  if (
    opts.pricingBasis === "absolute_vss" &&
    opts.serverBuyVss != null &&
    opts.configScale != null &&
    opts.configScale > 0
  ) {
    buyVss = Math.min(
      MAX_VSS,
      Math.max(
        Math.floor(minVss),
        Math.floor((opts.serverBuyVss * scale) / opts.configScale),
      ),
    );
  } else {
    const eff =
      opts.effectiveScore != null && Number.isFinite(opts.effectiveScore)
        ? opts.effectiveScore
        : opts.caScore;
    buyVss = scoreToVss(Number(eff) || 0, scale, minVss);
  }

  const sellVss = Math.min(MAX_VSS, Math.floor(buyVss * (1 - fee)));
  const buy = packTwoTiers(buyVss, denoms, false);
  const sell = packTwoTiers(sellVss, denoms, opts.sellPreferLow);

  const caBuy = scoreToVss(Number(opts.caScore) || 0, scale, minVss);

  return {
    buy_vss: buy.vss,
    sell_vss: sell.vss,
    buy_tiers: buy.tiers,
    sell_tiers: sell.tiers,
    buy_truncated_vss: buy.truncated,
    sell_truncated_vss: sell.truncated,
    ca_buy_vss: caBuy,
    scale,
  };
}
