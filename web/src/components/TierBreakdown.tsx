"use client";

import type { TierPay } from "@/lib/types";
import { currencyMeta } from "@/lib/currency";
import styles from "./TierBreakdown.module.css";

type Props = {
  tiers: TierPay[] | undefined;
};

export function TierBreakdown({ tiers }: Props) {
  if (!tiers || tiers.length === 0) {
    return <span>—</span>;
  }

  return (
    <ul className={styles.list}>
      {tiers.map((t) => {
        const meta = currencyMeta(t.denom_id);
        return (
          <li key={`${t.denom_id}-${t.count}`} className={styles.item}>
            <span className={styles.count}>{t.count}×</span>
            <span className={styles.coin} title={meta.id}>
              {meta.iconSrc ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  className={styles.icon}
                  src={meta.iconSrc}
                  alt=""
                  width={20}
                  height={20}
                  draggable={false}
                />
              ) : (
                <span className={styles.fallback} aria-hidden>
                  ◆
                </span>
              )}
              <span className={styles.name}>{meta.nameZh}</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}
