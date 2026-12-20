"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ItemIcon } from "@/components/ItemIcon";
import {
  fetchItemDetail,
  fetchItems,
  fetchShop,
  iconUrlFromItemId,
  saveShop,
  shopDownloadUrl,
} from "@/lib/api";
import type {
  ItemSummary,
  ShopCategory,
  ShopDocument,
  ShopItemStack,
  ShopMerchant,
} from "@/lib/types";
import styles from "./editor.module.css";

function newId(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `id-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function emptyMerchant(shopType: string): ShopMerchant {
  return {
    id: newId(),
    tradeType: "buy",
    money: shopType === "currency" ? 1 : 0,
    stock: 99999,
    itemResult: { id: "", count: 1 },
    itemA: shopType === "item_for_item" ? { id: "", count: 1 } : null,
    itemB: null,
  };
}

function cloneDoc(doc: ShopDocument): ShopDocument {
  return JSON.parse(JSON.stringify(doc)) as ShopDocument;
}

export default function ShopEditorPage() {
  const params = useParams<{ shopId: string }>();
  const shopId = decodeURIComponent(params.shopId || "");

  const [doc, setDoc] = useState<ShopDocument | null>(null);
  const [savedSnap, setSavedSnap] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [catId, setCatId] = useState<string | null>(null);
  const [merchantId, setMerchantId] = useState<string | null>(null);

  const dirty = useMemo(
    () => Boolean(doc) && JSON.stringify(doc) !== savedSnap,
    [doc, savedSnap],
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchShop(shopId);
      setDoc(data);
      setSavedSnap(JSON.stringify(data));
      setCatId(data.categoryInfos[0]?.id || null);
      setMerchantId(data.categoryInfos[0]?.merchants[0]?.id || null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [shopId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const onLeave = (e: BeforeUnloadEvent) => {
      if (!dirty) return;
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onLeave);
    return () => window.removeEventListener("beforeunload", onLeave);
  }, [dirty]);

  const category = doc?.categoryInfos.find((c) => c.id === catId) || null;
  const merchant =
    category?.merchants.find((m) => m.id === merchantId) || null;

  function updateDoc(mutator: (draft: ShopDocument) => void) {
    setDoc((prev) => {
      if (!prev) return prev;
      const next = cloneDoc(prev);
      mutator(next);
      return next;
    });
  }

  async function onSave() {
    if (!doc) return;
    setSaving(true);
    setError(null);
    try {
      const saved = await saveShop(shopId, doc);
      setDoc(saved);
      setSavedSnap(JSON.stringify(saved));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  }

  function confirmLeave() {
    if (!dirty) return true;
    return window.confirm("有未保存的修改，确定离开？");
  }

  if (loading) {
    return <div className={styles.page}>加载商店…</div>;
  }
  if (!doc) {
    return (
      <div className={styles.page}>
        <div className={styles.error}>{error || "无法打开商店"}</div>
        <Link href="/shops">返回列表</Link>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <header className={styles.top}>
        <div className={styles.topLeft}>
          <Link
            href="/shops"
            onClick={(e) => {
              if (!confirmLeave()) e.preventDefault();
            }}
          >
            返回列表
          </Link>
          <input
            className={styles.nameInput}
            value={doc.name}
            onChange={(e) =>
              updateDoc((d) => {
                d.name = e.target.value;
              })
            }
          />
          <label className={styles.check}>
            <input
              type="checkbox"
              checked={doc.isQuickOpening}
              onChange={(e) =>
                updateDoc((d) => {
                  d.isQuickOpening = e.target.checked;
                })
              }
            />
            快捷打开
          </label>
          {doc.hasAdvanced ? (
            <span className={styles.badge}>含高级配置（保存时保留）</span>
          ) : null}
          {dirty ? <span className={styles.dirty}>未保存</span> : null}
        </div>
        <div className={styles.topRight}>
          <a href={shopDownloadUrl(shopId)}>下载</a>
          <button type="button" onClick={() => void onSave()} disabled={saving}>
            {saving ? "保存中…" : "保存"}
          </button>
        </div>
      </header>
      {error ? <div className={styles.error}>{error}</div> : null}

      <div className={styles.workspace}>
        <aside className={styles.cats}>
          <div className={styles.paneHead}>
            <span>分类</span>
            <button
              type="button"
              onClick={() =>
                updateDoc((d) => {
                  const cat: ShopCategory = {
                    id: newId(),
                    name: "新分类",
                    shopType: "currency",
                    iconItem: { id: "minecraft:chest", count: 1 },
                    merchants: [],
                  };
                  d.categoryInfos.push(cat);
                  setCatId(cat.id);
                  setMerchantId(null);
                })
              }
            >
              新增
            </button>
          </div>
          <ul>
            {doc.categoryInfos.map((cat, index) => (
              <li key={cat.id}>
                <button
                  type="button"
                  className={
                    cat.id === catId ? `${styles.catBtn} ${styles.active}` : styles.catBtn
                  }
                  onClick={() => {
                    setCatId(cat.id);
                    setMerchantId(cat.merchants[0]?.id || null);
                  }}
                >
                  <strong>{cat.name}</strong>
                  <span>
                    {cat.shopType === "item_for_item" ? "以物换物" : "通用货币"} ·{" "}
                    {cat.merchants.length}
                  </span>
                </button>
                <div className={styles.miniActions}>
                  <button
                    type="button"
                    disabled={index === 0}
                    onClick={() =>
                      updateDoc((d) => {
                        const i = d.categoryInfos.findIndex((c) => c.id === cat.id);
                        if (i > 0) {
                          const [row] = d.categoryInfos.splice(i, 1);
                          d.categoryInfos.splice(i - 1, 0, row);
                        }
                      })
                    }
                  >
                    上移
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      updateDoc((d) => {
                        d.categoryInfos = d.categoryInfos.filter((c) => c.id !== cat.id);
                        if (catId === cat.id) {
                          setCatId(d.categoryInfos[0]?.id || null);
                          setMerchantId(d.categoryInfos[0]?.merchants[0]?.id || null);
                        }
                      })
                    }
                  >
                    删除
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </aside>

        <section className={styles.merchants}>
          {category ? (
            <>
              <div className={styles.catForm}>
                <label>
                  分类名
                  <input
                    value={category.name}
                    onChange={(e) =>
                      updateDoc((d) => {
                        const cat = d.categoryInfos.find((c) => c.id === category.id);
                        if (cat) cat.name = e.target.value;
                      })
                    }
                  />
                </label>
                <label>
                  类型
                  <select
                    value={category.shopType}
                    onChange={(e) =>
                      updateDoc((d) => {
                        const cat = d.categoryInfos.find((c) => c.id === category.id);
                        if (cat) cat.shopType = e.target.value;
                      })
                    }
                  >
                    <option value="currency">通用货币</option>
                    <option value="item_for_item">以物换物</option>
                  </select>
                </label>
                <label>
                  图标物品
                  <input
                    value={category.iconItem.id}
                    onChange={(e) =>
                      updateDoc((d) => {
                        const cat = d.categoryInfos.find((c) => c.id === category.id);
                        if (cat) cat.iconItem = { ...cat.iconItem, id: e.target.value };
                      })
                    }
                  />
                </label>
              </div>
              <div className={styles.paneHead}>
                <span>商品</span>
                <button
                  type="button"
                  onClick={() =>
                    updateDoc((d) => {
                      const cat = d.categoryInfos.find((c) => c.id === category.id);
                      if (!cat) return;
                      const row = emptyMerchant(cat.shopType);
                      cat.merchants.push(row);
                      setMerchantId(row.id);
                    })
                  }
                >
                  新增商品
                </button>
              </div>
              <ul className={styles.merchantList}>
                {category.merchants.map((row) => (
                  <li key={row.id}>
                    <button
                      type="button"
                      className={
                        row.id === merchantId
                          ? `${styles.merchantBtn} ${styles.active}`
                          : styles.merchantBtn
                      }
                      onClick={() => setMerchantId(row.id)}
                    >
                      <ItemIcon
                        displayName={row.itemResult.id || "未设置"}
                        id={row.itemResult.id || "unknown"}
                        iconUrl={iconUrlFromItemId(row.itemResult.id)}
                        size={28}
                      />
                      <span>
                        <strong>{row.itemResult.id || "未设置结果物品"}</strong>
                        <em>
                          {category.shopType === "currency"
                            ? `${row.tradeType === "sell" ? "卖出" : "买入"} · ${row.money}`
                            : `A ${row.itemA?.id || "—"} / B ${row.itemB?.id || "—"}`}
                        </em>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <div className={styles.muted}>请选择或新增分类</div>
          )}
        </section>

        <aside className={styles.detail}>
          {category && merchant ? (
            <MerchantForm
              shopType={category.shopType}
              merchant={merchant}
              onChange={(next) =>
                updateDoc((d) => {
                  const cat = d.categoryInfos.find((c) => c.id === category.id);
                  if (!cat) return;
                  const idx = cat.merchants.findIndex((m) => m.id === merchant.id);
                  if (idx >= 0) cat.merchants[idx] = next;
                })
              }
              onDelete={() =>
                updateDoc((d) => {
                  const cat = d.categoryInfos.find((c) => c.id === category.id);
                  if (!cat) return;
                  cat.merchants = cat.merchants.filter((m) => m.id !== merchant.id);
                  setMerchantId(cat.merchants[0]?.id || null);
                })
              }
            />
          ) : (
            <div className={styles.muted}>选择商品进行编辑</div>
          )}
        </aside>
      </div>
    </div>
  );
}

function MerchantForm({
  shopType,
  merchant,
  onChange,
  onDelete,
}: {
  shopType: string;
  merchant: ShopMerchant;
  onChange: (next: ShopMerchant) => void;
  onDelete: () => void;
}) {
  const [picker, setPicker] = useState<null | "result" | "a" | "b">(null);
  const merchantRef = useRef(merchant);
  merchantRef.current = merchant;

  function patch(partial: Partial<ShopMerchant>) {
    onChange({ ...merchantRef.current, ...partial });
  }

  function setStack(
    key: "itemResult" | "itemA" | "itemB",
    stack: ShopItemStack | null,
  ) {
    patch({ [key]: stack } as Partial<ShopMerchant>);
  }

  return (
    <div className={styles.form}>
      <div className={styles.paneHead}>
        <span>商品编辑</span>
        <button type="button" onClick={onDelete}>
          删除商品
        </button>
      </div>
      {merchant.hasAdvanced ? (
        <div className={styles.badge}>该商品含高级配置，保存时会保留</div>
      ) : null}

      <StackField
        label="结果物品"
        stack={merchant.itemResult}
        onChange={(stack) => setStack("itemResult", stack || { id: "", count: 1 })}
        onPick={() => setPicker("result")}
      />

      {shopType === "currency" ? (
        <>
          <label>
            交易方向
            <select
              value={merchant.tradeType}
              onChange={(e) => patch({ tradeType: e.target.value })}
            >
              <option value="buy">买入（玩家付钱拿物品）</option>
              <option value="sell">卖出（玩家交物品拿钱）</option>
            </select>
          </label>
          <label>
            价格 (VSS)
            <input
              type="number"
              min={0}
              step="0.1"
              value={merchant.money}
              onChange={(e) => patch({ money: Number(e.target.value) })}
            />
          </label>
          <SuggestPrice
            itemId={merchant.itemResult.id}
            tradeType={merchant.tradeType}
            onApply={(money) => patch({ money })}
          />
        </>
      ) : (
        <>
          <StackField
            label="支付物品 A"
            stack={merchant.itemA || { id: "", count: 1 }}
            onChange={(stack) => setStack("itemA", stack)}
            onPick={() => setPicker("a")}
          />
          <StackField
            label="支付物品 B"
            stack={merchant.itemB || { id: "", count: 1 }}
            onChange={(stack) => setStack("itemB", stack)}
            onPick={() => setPicker("b")}
          />
        </>
      )}

      <label>
        库存
        <input
          type="number"
          value={merchant.stock}
          onChange={(e) => patch({ stock: Number(e.target.value) })}
        />
      </label>

      {picker ? (
        <ItemPicker
          onClose={() => setPicker(null)}
          onSelect={(item) => {
            const current = merchantRef.current;
            if (picker === "result") {
              setStack("itemResult", {
                id: item.id,
                count: current.itemResult.count || 1,
              });
            } else if (picker === "a") {
              setStack("itemA", { id: item.id, count: current.itemA?.count || 1 });
            } else {
              setStack("itemB", { id: item.id, count: current.itemB?.count || 1 });
            }
            setPicker(null);
          }}
        />
      ) : null}
    </div>
  );
}

function StackField({
  label,
  stack,
  onChange,
  onPick,
}: {
  label: string;
  stack: ShopItemStack;
  onChange: (stack: ShopItemStack | null) => void;
  onPick: () => void;
}) {
  const stackRef = useRef(stack);
  stackRef.current = stack;
  return (
    <div className={styles.stack}>
      <div className={styles.stackHead}>
        <span>{label}</span>
        <button type="button" onClick={onPick}>
          挑选
        </button>
      </div>
      <div className={styles.stackRow}>
        <ItemIcon
          displayName={stack.id || label}
          id={stack.id || "unknown"}
          iconUrl={iconUrlFromItemId(stack.id)}
          size={28}
        />
        <input
          value={stack.id}
          placeholder="namespace:path"
          onChange={(e) => onChange({ ...stackRef.current, id: e.target.value })}
        />
        <input
          type="number"
          min={1}
          value={stack.count}
          onChange={(e) =>
            onChange({ ...stackRef.current, count: Number(e.target.value) || 1 })
          }
        />
      </div>
    </div>
  );
}

function SuggestPrice({
  itemId,
  tradeType,
  onApply,
}: {
  itemId: string;
  tradeType: string;
  onApply: (money: number) => void;
}) {
  const [hint, setHint] = useState<string | null>(null);
  async function load() {
    if (!itemId.includes(":")) {
      setHint("请先填写结果物品 ID");
      return;
    }
    try {
      const detail = await fetchItemDetail(itemId);
      const value = tradeType === "sell" ? detail.sell_vss : detail.buy_vss;
      if (value == null) {
        setHint("该物品暂无建议价");
        return;
      }
      onApply(value);
      setHint(`已填入建议价 ${value}`);
    } catch (e) {
      setHint(e instanceof Error ? e.message : String(e));
    }
  }
  return (
    <div className={styles.suggest}>
      <button type="button" onClick={() => void load()}>
        填入建议价
      </button>
      {hint ? <span>{hint}</span> : null}
    </div>
  );
}

function ItemPicker({
  onSelect,
  onClose,
}: {
  onSelect: (item: ItemSummary) => void;
  onClose: () => void;
}) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<ItemSummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void fetchItems(q, 0, 32)
        .then((page) => {
          setItems(page.items);
          setError(null);
        })
        .catch((e: Error) => setError(e.message));
    }, 200);
    return () => window.clearTimeout(t);
  }, [q]);

  return (
    <div className={styles.modal}>
      <div className={styles.modalCard}>
        <div className={styles.paneHead}>
          <span>挑选物品</span>
          <button type="button" onClick={onClose}>
            关闭
          </button>
        </div>
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="搜索物品…"
        />
        {error ? <div className={styles.error}>{error}</div> : null}
        <ul>
          {items.map((item) => (
            <li key={item.id}>
              <button type="button" onClick={() => onSelect(item)}>
                <ItemIcon
                  displayName={item.displayName}
                  id={item.id}
                  modId={item.modId}
                  iconUrl={item.iconUrl}
                  size={28}
                />
                <span>
                  {item.displayName}
                  <em>{item.id}</em>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
