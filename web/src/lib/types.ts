export type ItemSummary = {
  id: string;
  displayName: string;
  modId: string;
  /** Proxied path e.g. /api/icons/minecraft/diamond.png */
  iconUrl?: string | null;
};

export type TierPay = {
  denom_id: string;
  kind: string;
  count: number;
};

export type ItemDetail = {
  id: string;
  displayName: string;
  modId?: string;
  modName?: string;
  iconUrl?: string | null;
  tags?: string[];
  creativeTabs?: string[];
  category?: string;
  score?: number | null;
  tier?: string | null;
  valid?: boolean | null;
  ready?: boolean | null;
  cost_error?: string;
  geo_complete?: boolean | null;
  geo_scanned?: boolean | null;
  geo_scanning?: boolean | null;
  geo_phase?: string | null;
  geo_progress?: number | null;
  buy_vss?: number;
  sell_vss?: number;
  buy_tiers?: TierPay[];
  sell_tiers?: TierPay[];
  buy_truncated_vss?: number;
  sell_truncated_vss?: number;
  fee?: number;
  /** CA score after multipliers (before VSS scale/floor), when priced */
  effective_score?: number;
  /** buy_vss if priced from raw CA only (no rules) */
  ca_buy_vss?: number;
  /** ca_only | adjusted | override */
  pricing_source?: string | null;
  pricing_source_label?: string | null;
  pricing_notes?: string[];
  applied_multiplier?: number;
  /** score = from CA×rules; absolute_vss = fixed buy override */
  pricing_basis?: string | null;
  config_scale?: number;
  min_vss?: number;
};

export type ItemsPage = {
  items: ItemSummary[];
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
  parsedQuery?: {
    query: string | null;
    namespace: string | null;
    tag: string | null;
  };
};

export type CacheSnapshotStatus = {
  present?: boolean;
  complete?: boolean;
  status?: string;
  itemCount?: number;
  expectedCount?: number;
  detailOk?: number;
  costOk?: number;
  iconOk?: number;
  iconFail?: number;
  processedCount?: number;
  phase?: string | null;
  startedAt?: string | null;
  finishedAt?: string | null;
  error?: string | null;
  geoComplete?: boolean | null;
  geoPhase?: string | null;
  geoProgress?: number | null;
  caReady?: boolean | null;
};

export type CacheOverview = {
  dir?: string;
  current?: CacheSnapshotStatus;
  staging?: CacheSnapshotStatus;
  running?: boolean;
  readable?: boolean;
};

export type ShopItemStack = {
  id: string;
  count: number;
};

export type ShopMerchant = {
  id: string;
  tradeType: "buy" | "sell" | string;
  money: number;
  stock: number;
  itemResult: ShopItemStack;
  itemA?: ShopItemStack | null;
  itemB?: ShopItemStack | null;
  hasAdvanced?: boolean;
};

export type ShopCategory = {
  id: string;
  name: string;
  shopType: "currency" | "item_for_item" | string;
  iconItem: ShopItemStack;
  merchants: ShopMerchant[];
  hasAdvanced?: boolean;
  reserved?: boolean;
};

export type ShopDocument = {
  id?: string;
  filename?: string;
  name: string;
  version_num?: number;
  isQuickOpening: boolean;
  categoryInfos: ShopCategory[];
  hasAdvanced?: boolean;
  updatedAt?: string;
};

export type AppendShopMerchantsResult = ShopDocument & {
  added: { id: string; tradeType: string; money: number }[];
  skipped: { itemId: string; tradeType: string; reason: string }[];
};

export type ShopSummary = {
  id: string;
  filename: string;
  name?: string;
  size?: number;
  updatedAt?: string;
  categoryCount?: number;
  merchantCount?: number;
  hasAdvanced?: boolean;
  ok?: boolean;
  error?: string;
};

export type HealthResponse = {
  ok: boolean;
  service?: string;
  source?: "sqlite" | "live" | string;
  cache?: CacheOverview;
  bridge?: {
    url?: string;
    reachable?: boolean;
    error?: string;
    iconsAvailable?: boolean;
    capabilities?: Record<string, unknown>;
    cost?: {
      ready?: boolean | null;
      geoComplete?: boolean | null;
      geoScanning?: boolean | null;
      geoPhase?: string | null;
      geoProgress?: number | null;
    };
  };
};
