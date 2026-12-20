"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  createShop,
  deleteShop,
  fetchShops,
  shopDownloadUrl,
  uploadShop,
} from "@/lib/api";
import type { ShopSummary } from "@/lib/types";
import styles from "./shops.module.css";

export default function ShopsPage() {
  const router = useRouter();
  const [shops, setShops] = useState<ShopSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [newId, setNewId] = useState("");
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(false);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchShops();
      setShops(data.shops || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function onCreate() {
    const id = newId.trim();
    if (!id) {
      setError("请填写商店文件名");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await createShop(id, newName.trim() || id);
      router.push(`/shops/${encodeURIComponent(created.id || id)}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function onUpload(file: File | undefined) {
    if (!file) return;
    const filename = file.name.replace(/\.shop$/i, "") || "uploaded_shop";
    setBusy(true);
    setError(null);
    try {
      const imported = await uploadShop(file, filename, false);
      router.push(`/shops/${encodeURIComponent(imported.id || filename)}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(id: string) {
    if (!window.confirm(`删除商店 ${id}？`)) return;
    setBusy(true);
    setError(null);
    try {
      await deleteShop(id);
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <div>
          <h1>商店列表</h1>
          <p>管理 `data/shops/` 中的 `.shop` 文件</p>
        </div>
      </header>

      <section className={styles.toolbar}>
        <label>
          文件名
          <input
            value={newId}
            onChange={(e) => setNewId(e.target.value)}
            placeholder="例如 village_market"
          />
        </label>
        <label>
          商店名
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="显示名称，可空"
          />
        </label>
        <button type="button" onClick={() => void onCreate()} disabled={busy}>
          新建商店
        </button>
        <label className={styles.upload}>
          上传 .shop
          <input
            type="file"
            accept=".shop"
            disabled={busy}
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              void onUpload(file);
            }}
          />
        </label>
      </section>

      {error ? <div className={styles.error}>{error}</div> : null}
      {loading ? <div className={styles.muted}>加载中…</div> : null}

      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>文件</th>
              <th>商店名</th>
              <th>分类</th>
              <th>商品</th>
              <th>更新时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {shops.map((shop) => (
              <tr key={shop.id}>
                <td>
                  <Link href={`/shops/${encodeURIComponent(shop.id)}`}>
                    {shop.filename}
                  </Link>
                  {shop.ok === false ? (
                    <div className={styles.bad}>{shop.error || "无法读取"}</div>
                  ) : null}
                </td>
                <td>{shop.name || "—"}</td>
                <td>{shop.categoryCount ?? "—"}</td>
                <td>{shop.merchantCount ?? "—"}</td>
                <td>{shop.updatedAt || "—"}</td>
                <td className={styles.actions}>
                  <Link href={`/shops/${encodeURIComponent(shop.id)}`}>打开</Link>
                  <a href={shopDownloadUrl(shop.id)}>下载</a>
                  <button
                    type="button"
                    onClick={() => void onDelete(shop.id)}
                    disabled={busy}
                  >
                    删除
                  </button>
                </td>
              </tr>
            ))}
            {!loading && shops.length === 0 ? (
              <tr>
                <td colSpan={6} className={styles.muted}>
                  还没有商店。可以新建，或上传本地 `.shop` 文件。
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}
