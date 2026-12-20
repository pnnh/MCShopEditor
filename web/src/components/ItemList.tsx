"use client";

import type { ItemSummary } from "@/lib/types";
import { ItemIcon } from "./ItemIcon";
import styles from "./ItemList.module.css";

type Props = {
  items: ItemSummary[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  page: number;
  totalPages: number;
  total: number;
  loading: boolean;
  error: string | null;
  onPageChange: (page: number) => void;
  onAddToShop?: (item: ItemSummary) => void;
};

export function ItemList({
  items,
  selectedId,
  onSelect,
  page,
  totalPages,
  total,
  loading,
  error,
  onPageChange,
  onAddToShop,
}: Props) {
  return (
    <section className={styles.panel}>
      <div className={styles.header}>
        <span>搜索结果</span>
        <span className={styles.meta}>
          {loading ? "加载中…" : `共 ${total} 项`}
        </span>
      </div>
      {error ? <div className={styles.error}>{error}</div> : null}
      <ul className={styles.list}>
        {!loading && items.length === 0 && !error ? (
          <li className={styles.empty}>无匹配物品</li>
        ) : null}
        {items.map((it) => {
          const active = it.id === selectedId;
          return (
            <li key={it.id} className={`${styles.rowWrap} ${active ? styles.active : ""}`}>
              <button
                type="button"
                className={styles.row}
                onClick={() => onSelect(it.id)}
              >
                <ItemIcon
                  displayName={it.displayName}
                  id={it.id}
                  modId={it.modId}
                  iconUrl={it.iconUrl}
                />
                <span className={styles.text}>
                  <span className={styles.name}>{it.displayName}</span>
                  <span className={styles.id}>{it.id}</span>
                </span>
              </button>
              {onAddToShop ? (
                <button
                  type="button"
                  className={styles.addBtn}
                  onClick={() => onAddToShop(it)}
                >
                  加入
                </button>
              ) : null}
            </li>
          );
        })}
      </ul>
      <div className={styles.pager}>
        <button
          type="button"
          disabled={page <= 0 || loading}
          onClick={() => onPageChange(page - 1)}
        >
          上一页
        </button>
        <span>
          {totalPages === 0 ? 0 : page + 1} / {Math.max(totalPages, 1)}
        </span>
        <button
          type="button"
          disabled={page + 1 >= totalPages || loading}
          onClick={() => onPageChange(page + 1)}
        >
          下一页
        </button>
      </div>
    </section>
  );
}
