"use client";

import styles from "./SearchToolbar.module.css";

type Props = {
  value: string;
  onChange: (v: string) => void;
  bridgeOk: boolean | null;
  bridgeLabel: string;
  onRefreshHealth: () => void;
  cacheActionLabel: string;
  cacheActionDisabled?: boolean;
  onCacheAction: () => void;
};

export function SearchToolbar({
  value,
  onChange,
  bridgeOk,
  bridgeLabel,
  onRefreshHealth,
  cacheActionLabel,
  cacheActionDisabled,
  onCacheAction,
}: Props) {
  const statusClass =
    bridgeOk === null ? styles.warn : bridgeOk ? styles.ok : styles.bad;

  return (
    <header className={styles.bar}>
      <div className={styles.brand}>
        <span className={styles.title}>MCShopEditor</span>
        <span className={styles.subtitle}>物品搜索 · 价格建议</span>
      </div>
      <div className={styles.searchWrap}>
        <input
          className={styles.input}
          type="search"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="搜索… 支持 @模组  #标签  关键词"
          spellCheck={false}
          autoComplete="off"
        />
        {value ? (
          <button
            type="button"
            className={styles.clear}
            onClick={() => onChange("")}
            aria-label="清空"
          >
            ×
          </button>
        ) : null}
      </div>
      <div className={styles.actions}>
        <button
          type="button"
          className={styles.cacheBtn}
          onClick={onCacheAction}
          disabled={cacheActionDisabled}
          title="从 MCFusionAgent 同步完整物品、分数与图标到本地 SQLite"
        >
          {cacheActionLabel}
        </button>
        <button
          type="button"
          className={`${styles.status} ${statusClass}`}
          onClick={onRefreshHealth}
          title="点击刷新状态"
        >
          {bridgeLabel}
        </button>
      </div>
      <p className={styles.hint}>
        语法：普通文本 · <code>@modid</code> · <code>#tag</code> 或{" "}
        <code>#ns:path</code>（多条件 AND）
      </p>
    </header>
  );
}
