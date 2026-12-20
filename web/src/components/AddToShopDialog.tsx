"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  appendShopMerchants,
  fetchShop,
  fetchShops,
} from "@/lib/api";
import type { ShopCategory, ShopSummary } from "@/lib/types";
import styles from "./AddToShopDialog.module.css";

const STORAGE_KEY = "mcshopeditor.addToShop";

type TradeMode = "buy" | "sell" | "both";

type StoredTarget = {
  shopId?: string;
  categoryId?: string;
  tradeMode?: TradeMode;
};

type Props = {
  itemId: string;
  displayName: string;
  buyVss: number;
  sellVss: number;
  scale: number;
  onClose: () => void;
};

function readStored(): StoredTarget {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    return JSON.parse(raw) as StoredTarget;
  } catch {
    return {};
  }
}

function writeStored(value: StoredTarget) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(value));
  } catch {
    /* ignore quota */
  }
}

export function AddToShopDialog({
  itemId,
  displayName,
  buyVss,
  sellVss,
  scale,
  onClose,
}: Props) {
  const [shops, setShops] = useState<ShopSummary[]>([]);
  const [shopId, setShopId] = useState("");
  const [categories, setCategories] = useState<ShopCategory[]>([]);
  const [categoryId, setCategoryId] = useState("");
  const [tradeMode, setTradeMode] = useState<TradeMode>("buy");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);

  const selectedCategory = useMemo(
    () => categories.find((cat) => cat.id === categoryId) || null,
    [categories, categoryId],
  );
  const currencyCategory = selectedCategory?.shopType === "currency";

  useEffect(() => {
    const stored = readStored();
    if (stored.tradeMode) setTradeMode(stored.tradeMode);
    let cancelled = false;
    void fetchShops()
      .then((data) => {
        if (cancelled) return;
        const rows = (data.shops || []).filter((shop) => shop.ok !== false);
        setShops(rows);
        const preferred =
          rows.find((shop) => shop.id === stored.shopId)?.id || rows[0]?.id || "";
        setShopId(preferred);
      })
      .catch((e: Error) => {
        if (!cancelled) setError(e.message || String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!shopId) {
      setCategories([]);
      setCategoryId("");
      return;
    }
    let cancelled = false;
    void fetchShop(shopId)
      .then((doc) => {
        if (cancelled) return;
        const cats = doc.categoryInfos || [];
        setCategories(cats);
        const stored = readStored();
        const preferred =
          cats.find((cat) => cat.id === stored.categoryId && cat.shopType === "currency")
            ?.id ||
          cats.find((cat) => cat.shopType === "currency")?.id ||
          cats[0]?.id ||
          "";
        setCategoryId(preferred);
      })
      .catch((e: Error) => {
        if (!cancelled) setError(e.message || String(e));
      });
    return () => {
      cancelled = true;
    };
  }, [shopId]);

  async function onSubmit() {
    if (!shopId || !categoryId) {
      setError("请选择商店和分类");
      return;
    }
    if (!currencyCategory) {
      setError("只能加入通用货币分类");
      return;
    }
    const trades: { tradeType: "buy" | "sell"; money: number }[] = [];
    if (tradeMode === "buy" || tradeMode === "both") {
      trades.push({ tradeType: "buy", money: buyVss });
    }
    if (tradeMode === "sell" || tradeMode === "both") {
      trades.push({ tradeType: "sell", money: sellVss });
    }
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const saved = await appendShopMerchants(shopId, {
        categoryId,
        itemId,
        trades,
      });
      writeStored({ shopId, categoryId, tradeMode });
      const added = saved.added?.length || 0;
      const skipped = saved.skipped?.length || 0;
      if (added && skipped) {
        setResult(`已加入 ${added} 条，跳过 ${skipped} 条已有商品`);
      } else if (added) {
        setResult(`已加入 ${added} 条商品`);
      } else {
        setResult("该分类已有相同商品，未重复加入");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={styles.overlay} onClick={onClose}>
      <div
        className={styles.card}
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-labelledby="add-to-shop-title"
      >
        <div className={styles.head}>
          <strong id="add-to-shop-title">加入商店</strong>
          <button type="button" onClick={onClose}>
            关闭
          </button>
        </div>
        <p className={styles.item}>
          {displayName}
          <span>{itemId}</span>
        </p>
        <p className={styles.price}>
          建议买价 {buyVss} · 建议卖价 {sellVss} · 倍率 {scale}
        </p>

        {loading ? <div className={styles.muted}>加载商店…</div> : null}
        {!loading && shops.length === 0 ? (
          <div className={styles.muted}>
            还没有商店。请先到 <Link href="/shops">商店列表</Link> 新建或上传。
          </div>
        ) : null}

        {shops.length > 0 ? (
          <div className={styles.form}>
            <label>
              商店
              <select
                value={shopId}
                onChange={(e) => {
                  setShopId(e.target.value);
                  setError(null);
                  setResult(null);
                }}
                disabled={busy}
              >
                {shops.map((shop) => (
                  <option key={shop.id} value={shop.id}>
                    {shop.name || shop.filename}（{shop.filename}）
                  </option>
                ))}
              </select>
            </label>
            <label>
              分类
              <select
                value={categoryId}
                onChange={(e) => {
                  setCategoryId(e.target.value);
                  setError(null);
                  setResult(null);
                }}
                disabled={busy || categories.length === 0}
              >
                {categories.map((cat) => (
                  <option key={cat.id} value={cat.id}>
                    {cat.name}（
                    {cat.shopType === "item_for_item" ? "以物换物" : "通用货币"}）
                  </option>
                ))}
              </select>
            </label>
            <label>
              交易方向
              <select
                value={tradeMode}
                onChange={(e) => {
                  setTradeMode(e.target.value as TradeMode);
                  setError(null);
                  setResult(null);
                }}
                disabled={busy}
              >
                <option value="buy">买入（建议买价）</option>
                <option value="sell">卖出（建议卖价）</option>
                <option value="both">买入和卖出</option>
              </select>
            </label>
            {selectedCategory && !currencyCategory ? (
              <div className={styles.warn}>以物换物分类不能按建议价加入，请改选通用货币分类。</div>
            ) : null}
            <div className={styles.actions}>
              {shopId ? (
                <Link href={`/shops/${encodeURIComponent(shopId)}`}>打开商店</Link>
              ) : null}
              <button
                type="button"
                onClick={() => void onSubmit()}
                disabled={busy || !currencyCategory}
              >
                {busy ? "加入中…" : "加入"}
              </button>
            </div>
          </div>
        ) : null}

        {error ? <div className={styles.error}>{error}</div> : null}
        {result ? <div className={styles.ok}>{result}</div> : null}
      </div>
    </div>
  );
}
