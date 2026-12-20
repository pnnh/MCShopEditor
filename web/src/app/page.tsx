"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ItemDetailPanel } from "@/components/ItemDetail";
import { ItemList } from "@/components/ItemList";
import { SearchToolbar } from "@/components/SearchToolbar";
import { SplitPane } from "@/components/SplitPane";
import { fetchHealth, fetchItemDetail, fetchItems, fetchPricingConfig } from "@/lib/api";
import {
  clampScale,
  readStoredScale,
  writeStoredScale,
  type PricingConfigPublic,
} from "@/lib/pricing";
import type { ItemDetail, ItemSummary } from "@/lib/types";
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

  const [pricingConfig, setPricingConfig] = useState<PricingConfigPublic | null>(
    null,
  );
  const [vssScale, setVssScale] = useState(10);

  const listReq = useRef(0);
  const detailReq = useRef(0);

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
      const ok = Boolean(h.bridge?.reachable);
      setBridgeOk(ok);
      if (ok) {
        const geoComplete = h.bridge?.cost?.geoComplete;
        if (geoComplete === false) {
          const phase = h.bridge?.cost?.geoPhase;
          const progress = h.bridge?.cost?.geoProgress;
          setBridgeLabel(
            `桥接已连接 · GEO 未完成${phase ? ` ${phase}` : ""}${
              progress != null ? ` ${progress}%` : ""
            }`,
          );
        } else {
          setBridgeLabel("桥接已连接");
        }
      } else {
        setBridgeLabel(`桥接断开`);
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
  }, [debouncedQuery, page]);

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

  return (
    <div className={styles.shell}>
      <SearchToolbar
        value={query}
        onChange={setQuery}
        bridgeOk={bridgeOk}
        bridgeLabel={bridgeLabel}
        onRefreshHealth={() => void refreshHealth()}
      />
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
            />
          }
        />
      </main>
    </div>
  );
}
