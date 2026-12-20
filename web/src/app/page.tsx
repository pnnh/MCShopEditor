"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AddToShopDialog } from "@/components/AddToShopDialog";
import { ItemDetailPanel } from "@/components/ItemDetail";
import { ItemList } from "@/components/ItemList";
import { SearchToolbar } from "@/components/SearchToolbar";
import { SplitPane } from "@/components/SplitPane";
import {
  fetchHealth,
  fetchItemDetail,
  fetchItems,
  fetchPricingConfig,
  startCacheRefresh,
} from "@/lib/api";
import {
  clampScale,
  quoteFromDetail,
  readStoredScale,
  writeStoredScale,
  type PricingConfigPublic,
} from "@/lib/pricing";
import type { CacheOverview, ItemDetail, ItemSummary } from "@/lib/types";

type AddTarget = {
  itemId: string;
  displayName: string;
  buyVss: number;
  sellVss: number;
};
import styles from "./page.module.css";

const PAGE_SIZE = 64;
const DEBOUNCE_MS = 300;

export default function Home() {
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [page, setPage] = useState(0);
  const [items, setItems] = useState<ItemSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(0);
  const [listLoading, setListLoading] = useState(false);
  const [listError, setListError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ItemDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [bridgeOk, setBridgeOk] = useState<boolean | null>(null);
  const [bridgeLabel, setBridgeLabel] = useState("检测桥接…");
  const [cacheInfo, setCacheInfo] = useState<CacheOverview | null>(null);
  const [cacheBusy, setCacheBusy] = useState(false);
  const [cacheError, setCacheError] = useState<string | null>(null);

  const [pricingConfig, setPricingConfig] = useState<PricingConfigPublic | null>(
    null,
  );
  const [vssScale, setVssScale] = useState(10);
  const [addTarget, setAddTarget] = useState<AddTarget | null>(null);
  const [addError, setAddError] = useState<string | null>(null);

  const listReq = useRef(0);
  const detailReq = useRef(0);
  const cacheRunning = Boolean(cacheInfo?.running);
  const cacheReadable = Boolean(cacheInfo?.readable);
  const cacheActionLabel = cacheRunning
    ? "缓存进行中…"
    : cacheReadable
      ? "更新缓存"
      : "初次缓存";

  useEffect(() => {
    setVssScale(readStoredScale(10));
  }, []);

  useEffect(() => {
    void fetchPricingConfig()
      .then((cfg) => {
        setPricingConfig(cfg);
        setVssScale(() => {
          // Prefer stored; if never stored, use server default
          try {
            const raw = window.localStorage.getItem("mcshopeditor.vssScale");
            if (raw == null) {
              writeStoredScale(cfg.scale);
              return clampScale(cfg.scale, cfg.min_scale, cfg.max_scale);
            }
          } catch {
            /* ignore */
          }
          return clampScale(
            readStoredScale(cfg.scale),
            cfg.min_scale,
            cfg.max_scale,
          );
        });
      })
      .catch((e) => console.warn("pricing config:", e));
  }, []);

  const onScaleChange = useCallback(
    (scale: number) => {
      const next = clampScale(
        scale,
        pricingConfig?.min_scale,
        pricingConfig?.max_scale,
      );
      setVssScale(next);
      writeStoredScale(next);
    },
    [pricingConfig],
  );

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedQuery(query), DEBOUNCE_MS);
    return () => window.clearTimeout(t);
  }, [query]);

  useEffect(() => {
    setPage(0);
    setSelectedId(null);
    setDetail(null);
    setDetailError(null);
  }, [debouncedQuery]);

  const refreshHealth = useCallback(async () => {
    try {
      const h = await fetchHealth();
      const cache = h.cache || null;
      setCacheInfo(cache);
      const readable = Boolean(cache?.readable);
      const running = Boolean(cache?.running);
      const staging = cache?.staging;
      const current = cache?.current;
      const bridgeReachable = Boolean(h.bridge?.reachable);
      const usable = readable || bridgeReachable;
      setBridgeOk(usable);

      if (running) {
        const done = staging?.processedCount ?? staging?.iconOk ?? 0;
        const total = staging?.expectedCount ?? current?.expectedCount ?? 0;
        setBridgeLabel(
          total > 0 ? `正在缓存 ${done}/${total}` : "正在写入本地缓存…",
        );
        return;
      }

      if (readable) {
        const count = current?.itemCount ?? 0;
        const geo =
          current?.geoComplete === false
            ? " · GEO 未完成"
            : current?.geoComplete
              ? " · GEO 已完成"
              : "";
        setBridgeLabel(`本地缓存 ${count} 项${geo}`);
        return;
      }

      if (bridgeReachable) {
        const geoComplete = h.bridge?.cost?.geoComplete;
        if (geoComplete === false) {
          const phase = h.bridge?.cost?.geoPhase;
          const progress = h.bridge?.cost?.geoProgress;
          setBridgeLabel(
            `桥接已连接 · 尚未缓存 · GEO 未完成${phase ? ` ${phase}` : ""}${
              progress != null ? ` ${progress}%` : ""
            }`,
          );
        } else {
          setBridgeLabel("桥接已连接 · 尚未缓存");
        }
      } else {
        setBridgeLabel("尚未缓存且桥接断开");
        console.warn("bridge:", h.bridge?.error);
      }
    } catch (e) {
      setBridgeOk(false);
      setBridgeLabel("API 不可用");
      console.warn(e);
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
    const id = window.setInterval(() => void refreshHealth(), 5000);
    return () => window.clearInterval(id);
  }, [refreshHealth]);

  useEffect(() => {
    const id = ++listReq.current;
    setListLoading(true);
    setListError(null);
    void fetchItems(debouncedQuery, page, PAGE_SIZE)
      .then((data) => {
        if (id !== listReq.current) return;
        setItems(data.items || []);
        setTotal(data.total || 0);
        setTotalPages(data.totalPages || 0);
      })
      .catch((e: Error) => {
        if (id !== listReq.current) return;
        setItems([]);
        setTotal(0);
        setTotalPages(0);
        setListError(e.message || String(e));
      })
      .finally(() => {
        if (id === listReq.current) setListLoading(false);
      });
  }, [debouncedQuery, page, cacheReadable]);

  const onCacheAction = useCallback(async () => {
    setCacheBusy(true);
    setCacheError(null);
    try {
      await startCacheRefresh();
      await refreshHealth();
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setCacheError(msg);
      setListError(msg);
    } finally {
      setCacheBusy(false);
    }
  }, [refreshHealth]);

  useEffect(() => {
    if (!cacheRunning) return;
    const id = window.setInterval(() => {
      void refreshHealth();
    }, 2000);
    return () => window.clearInterval(id);
  }, [cacheRunning, refreshHealth]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      setDetailError(null);
      return;
    }
    const id = ++detailReq.current;
    setDetailLoading(true);
    setDetailError(null);
    void fetchItemDetail(selectedId)
      .then((data) => {
        if (id !== detailReq.current) return;
        setDetail(data);
      })
      .catch((e: Error) => {
        if (id !== detailReq.current) return;
        setDetail(null);
        setDetailError(e.message || String(e));
      })
      .finally(() => {
        if (id === detailReq.current) setDetailLoading(false);
      });
  }, [selectedId]);

  const openAddDialog = useCallback(
    async (item: { id: string; displayName?: string }) => {
      setAddError(null);
      try {
        const detailRow =
          detail && detail.id === item.id ? detail : await fetchItemDetail(item.id);
        const quote = quoteFromDetail(detailRow, vssScale, pricingConfig);
        if (!quote) {
          setAddError("该物品暂无建议价，无法加入商店");
          return;
        }
        setAddTarget({
          itemId: detailRow.id,
          displayName: detailRow.displayName || item.displayName || detailRow.id,
          buyVss: quote.buy_vss,
          sellVss: quote.sell_vss,
        });
      } catch (e) {
        setAddError(e instanceof Error ? e.message : String(e));
      }
    },
    [detail, pricingConfig, vssScale],
  );

  return (
    <div className={styles.shell}>
      <SearchToolbar
        value={query}
        onChange={setQuery}
        bridgeOk={bridgeOk}
        bridgeLabel={bridgeLabel}
        onRefreshHealth={() => void refreshHealth()}
        cacheActionLabel={cacheActionLabel}
        cacheActionDisabled={cacheBusy || cacheRunning}
        onCacheAction={() => void onCacheAction()}
      />
      {cacheError ? (
        <div className={styles.cacheError}>{cacheError}</div>
      ) : null}
      {addError ? <div className={styles.cacheError}>{addError}</div> : null}
      <main className={styles.main}>
        <SplitPane
          left={
            <ItemList
              items={items}
              selectedId={selectedId}
              onSelect={setSelectedId}
              page={page}
              totalPages={totalPages}
              total={total}
              loading={listLoading}
              error={listError}
              onPageChange={setPage}
              onAddToShop={(item) => void openAddDialog(item)}
            />
          }
          right={
            <ItemDetailPanel
              detail={detail}
              loading={detailLoading}
              error={detailError}
              scale={vssScale}
              onScaleChange={onScaleChange}
              pricingConfig={pricingConfig}
              onAddToShop={() => {
                if (detail) void openAddDialog(detail);
              }}
            />
          }
        />
      </main>
      {addTarget ? (
        <AddToShopDialog
          itemId={addTarget.itemId}
          displayName={addTarget.displayName}
          buyVss={addTarget.buyVss}
          sellVss={addTarget.sellVss}
          scale={vssScale}
          onClose={() => setAddTarget(null)}
        />
      ) : null}
    </div>
  );
}
