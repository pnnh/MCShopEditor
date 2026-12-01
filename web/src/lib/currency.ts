/** Lightman's Currency + VSS display metadata for price breakdowns. */

export type CurrencyMeta = {
  id: string;
  nameZh: string;
  /** Public path under /public, or null for text-only */
  iconSrc: string | null;
};

const BY_ID: Record<string, CurrencyMeta> = {
  vss_gold: {
    id: "vss_gold",
    nameZh: "虚拟金币",
    iconSrc: null,
  },
  "lightmanscurrency:coin_copper": {
    id: "lightmanscurrency:coin_copper",
    nameZh: "铜币",
    iconSrc: "/coins/coin_copper.png",
  },
  "lightmanscurrency:coin_iron": {
    id: "lightmanscurrency:coin_iron",
    nameZh: "铁币",
    iconSrc: "/coins/coin_iron.png",
  },
  "lightmanscurrency:coin_gold": {
    id: "lightmanscurrency:coin_gold",
    nameZh: "金币",
    iconSrc: "/coins/coin_gold.png",
  },
  "lightmanscurrency:coin_emerald": {
    id: "lightmanscurrency:coin_emerald",
    nameZh: "绿宝石币",
    iconSrc: "/coins/coin_emerald.png",
  },
  "lightmanscurrency:coin_diamond": {
    id: "lightmanscurrency:coin_diamond",
    nameZh: "钻石币",
    iconSrc: "/coins/coin_diamond.png",
  },
  "lightmanscurrency:coin_netherite": {
    id: "lightmanscurrency:coin_netherite",
    nameZh: "下界合金币",
    iconSrc: "/coins/coin_netherite.png",
  },
  // emerald alias sometimes appears in configs
  "minecraft:emerald": {
    id: "minecraft:emerald",
    nameZh: "绿宝石",
    iconSrc: "/coins/coin_emerald.png",
  },
};

export function currencyMeta(denomId: string): CurrencyMeta {
  return (
    BY_ID[denomId] || {
      id: denomId,
      nameZh: denomId.includes(":") ? denomId.split(":")[1] : denomId,
      iconSrc: null,
    }
  );
}
