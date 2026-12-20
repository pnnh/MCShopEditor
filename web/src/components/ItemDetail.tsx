"use client";

import { useMemo, type ReactNode } from "react";
import type { ItemDetail as ItemDetailType } from "@/lib/types";
import {
  FALLBACK_DENOMS,
  quoteAtScale,
  type PricingConfigPublic,
} from "@/lib/pricing";
import { ItemIcon } from "./ItemIcon";
import { ScaleSelect } from "./ScaleSelect";
import { TierBreakdown } from "./TierBreakdown";
import styles from "./ItemDetail.module.css";

type Props = {
  detail: ItemDetailType | null;
  loading: boolean;
  error: string | null;
  scale: number;
  onScaleChange: (scale: number) => void;
  pricingConfig: PricingConfigPublic | null;
};

function Row({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className={styles.row}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

export function ItemDetailPanel({
  detail,
  loading,
  error,
  scale,
  onScaleChange,
  pricingConfig,
}: Props) {
  const quote = useMemo(() => {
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
  }, [detail, scale, pricingConfig]);

  if (!detail && !loading && !error) {
    return (
      <section className={styles.panel}>
        <div className={styles.empty}>选择左侧物品查看元数据与价格建议</div>
      </section>
    );
  }

  return (
    <section className={styles.panel}>
      <div className={styles.header}>属性与建议</div>
      {error ? <div className={styles.error}>{error}</div> : null}
      {loading && !detail ? (
        <div className={styles.empty}>加载详情…</div>
      ) : null}
      {detail ? (
        <>
          <div className={styles.hero}>
            <ItemIcon
              displayName={detail.displayName}
              id={detail.id}
              modId={detail.modId}
              iconUrl={detail.iconUrl}
              size={48}
            />
            <div>
              <h2 className={styles.name}>{detail.displayName}</h2>
              <p className={styles.id}>{detail.id}</p>
            </div>
          </div>
          <dl className={styles.props}>
            <Row label="模组 ID" value={detail.modId || "—"} />
            <Row label="模组名" value={detail.modName || "—"} />
            <Row label="建议分类" value={detail.category || "—"} />
            <Row
              label="CA score"
              value={detail.score == null ? "—" : String(detail.score)}
            />
            <Row label="CA tier" value={detail.tier || "—"} />
            <Row
              label="CA valid"
              value={
                detail.valid == null ? "—" : detail.valid ? "true" : "false"
              }
            />
            {detail.cost_error ? (
              <Row label="定价状态" value={detail.cost_error} />
            ) : null}
            {detail.geo_complete === false ? (
              <Row
                label="GEO 扫描"
                value={`未完成${
                  detail.geo_phase ? ` · ${detail.geo_phase}` : ""
                }${
                  detail.geo_progress != null ? ` · ${detail.geo_progress}%` : ""
                }；当前分数可能尚未纳入世界采样`}
              />
            ) : detail.geo_complete === true ? (
              <Row label="GEO 扫描" value="已完成" />
            ) : null}
            <Row
              label="定价来源"
              value={
                detail.pricing_source_label ||
                detail.pricing_source ||
                (detail.buy_vss != null ? "仅 CA" : "—")
              }
            />
            {detail.pricing_notes && detail.pricing_notes.length > 0 ? (
              <Row
                label="规则说明"
                value={
                  <ul className={styles.tags}>
                    {detail.pricing_notes.map((n) => (
                      <li key={n}>{n}</li>
                    ))}
                  </ul>
                }
              />
            ) : null}
            <Row
              label="有效 score"
              value={
                detail.effective_score == null
                  ? "—"
                  : String(detail.effective_score)
              }
            />
            <Row
              label="建议买价 (VSS)"
              value={
                quote ? (
                  <span className={styles.priceWithScale}>
                    <strong>{quote.buy_vss}</strong>
                    <ScaleSelect
                      value={scale}
                      onChange={onScaleChange}
                      presets={pricingConfig?.preset_scales}
                      minScale={pricingConfig?.min_scale}
                      maxScale={pricingConfig?.max_scale}
                      configScale={pricingConfig?.scale}
                    />
                  </span>
                ) : (
                  "—"
                )
              }
            />
            <Row
              label="纯 CA 买价 (VSS)"
              value={
                !quote
                  ? "—"
                  : quote.ca_buy_vss === quote.buy_vss
                    ? "（同建议买价）"
                    : String(quote.ca_buy_vss)
              }
            />
            <Row label="建议卖价 (VSS)" value={quote?.sell_vss ?? "—"} />
            <Row label="抽成 fee" value={detail.fee ?? "—"} />
            <Row
              label="配置默认倍率"
              value={
                detail.config_scale ?? pricingConfig?.scale ?? "—"
              }
            />
            <Row label="买价拆分" value={<TierBreakdown tiers={quote?.buy_tiers} />} />
            <Row label="卖价拆分" value={<TierBreakdown tiers={quote?.sell_tiers} />} />
            <Row
              label="Tags"
              value={
                detail.tags && detail.tags.length > 0 ? (
                  <ul className={styles.tags}>
                    {detail.tags.map((t) => (
                      <li key={t}>{t}</li>
                    ))}
                  </ul>
                ) : (
                  "—"
                )
              }
            />
          </dl>
          {loading ? <p className={styles.refreshing}>刷新中…</p> : null}
        </>
      ) : null}
    </section>
  );
}
