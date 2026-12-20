"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ItemIcon } from "@/components/ItemIcon";
import { TierBreakdown } from "@/components/TierBreakdown";
import {
  fetchExchangeCategory,
  fetchItemDetail,
  fetchItems,
  fetchPricingConfig,
  fetchShop,
  iconUrlFromItemId,
  saveShop,
  shopDownloadUrl,
} from "@/lib/api";
import {
  FALLBACK_DENOMS,
  clampScale,
  packTwoTiers,
  quoteFromDetail,
  readStoredScale,
  type PricingConfigPublic,
} from "@/lib/pricing";
import { lookupItemSummaries } from "@/lib/itemLookup";
import type {
  ItemSummary,
  ShopCategory,
  ShopDocument,
  ShopItemStack,
  ShopMerchant,
} from "@/lib/types";
import styles from "./editor.module.css";

const EXCHANGE_CATEGORY_NAME = "货币兑换";

function isExchangeCategory(cat: ShopCategory | null | undefined): boolean {
  return Boolean(cat && (cat.reserved || cat.name.trim() === EXCHANGE_CATEGORY_NAME));
}

function collectShopItemIds(doc: ShopDocument | null): string[] {
  if (!doc) return [];
  const ids = new Set<string>();
  for (const cat of doc.categoryInfos) {
    for (const merchant of cat.merchants) {
      if (merchant.itemResult?.id) ids.add(merchant.itemResult.id);
      if (merchant.itemA?.id) ids.add(merchant.itemA.id);
      if (merchant.itemB?.id) ids.add(merchant.itemB.id);
    }
  }
  return [...ids];
}

function itemTitle(
  id: string | undefined,
  count: number | undefined,
  items: Record<string, ItemSummary>,
  empty: string,
): string {
  if (!id) return empty;
  const name = items[id]?.displayName || id;
  return count && count > 1 ? `${name} ×${count}` : name;
}

function stackPayLabel(
  stack: ShopItemStack | null | undefined,
  items: Record<string, ItemSummary>,
): string | null {
  if (!stack?.id) return null;
  const name = items[stack.id]?.displayName || stack.id;
  return `${stack.count || 1}× ${name}`;
}

function merchantSubtitle(
  shopType: string,
  merchant: ShopMerchant,
  items: Record<string, ItemSummary>,
): string {
  if (shopType === "currency") {
    return `${merchant.tradeType === "sell" ? "卖出" : "买入"} · ${merchant.money}`;
  }
  const pays = [stackPayLabel(merchant.itemA, items), stackPayLabel(merchant.itemB, items)].filter(
    Boolean,
  );
  return pays.length ? `支付 ${pays.join(" + ")}` : "未设置支付物品";
}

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
  const [pricingConfig, setPricingConfig] = useState<PricingConfigPublic | null>(null);
  const [itemMeta, setItemMeta] = useState<Record<string, ItemSummary>>({});
  const itemIds = useMemo(() => collectShopItemIds(doc), [doc]);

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
    void fetchPricingConfig()
      .then(setPricingConfig)
      .catch((e) => console.warn("pricing config:", e));
  }, []);

  useEffect(() => {
    if (itemIds.length === 0) return;
    let cancelled = false;
    void lookupItemSummaries(itemIds).then((rows) => {
      if (!cancelled) setItemMeta((prev) => ({ ...prev, ...rows }));
    });
    return () => {
      cancelled = true;
    };
  }, [itemIds]);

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
  const hasExchange = Boolean(doc?.categoryInfos.some((c) => isExchangeCategory(c)));
  const categoryLocked = isExchangeCategory(category);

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
    if (doc.categoryInfos.some((c) => c.name.trim() === EXCHANGE_CATEGORY_NAME && !isExchangeCategory(c))) {
      setError(`「${EXCHANGE_CATEGORY_NAME}」是保留分类名`);
      return;
    }
    if (doc.categoryInfos.filter((c) => c.name.trim() === EXCHANGE_CATEGORY_NAME).length > 1) {
      setError(`「${EXCHANGE_CATEGORY_NAME}」是保留分类名，只能有一个`);
      return;
    }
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
            <div className={styles.paneActions}>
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
                新增分类
              </button>
              <button
                type="button"
                disabled={hasExchange}
                title={hasExchange ? "当前商店已有货币兑换分类" : "按配置生成只读货币兑换分类"}
                onClick={() => {
                  if (hasExchange) return;
                  void fetchExchangeCategory()
                    .then((cat) => {
                      updateDoc((d) => {
                        if (d.categoryInfos.some((c) => isExchangeCategory(c))) return;
                        d.categoryInfos.push(cat);
                        setCatId(cat.id);
                        setMerchantId(cat.merchants[0]?.id || null);
                      });
                    })
                    .catch((e) => setError(e instanceof Error ? e.message : String(e)));
                }}
              >
                新增货币兑换
              </button>
            </div>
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
                    {isExchangeCategory(cat)
                      ? "货币兑换 · 只读"
                      : cat.shopType === "item_for_item"
                        ? "以物换物"
                        : "通用货币"}{" "}
                    · {cat.merchants.length}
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
                {categoryLocked ? (
                  <div className={styles.badge}>货币兑换分类由配置生成，保存时会按当前配置刷新，不可编辑。</div>
                ) : null}
                <label>
                  分类名
                  <input
                    value={category.name}
                    disabled={categoryLocked}
                    onChange={(e) => {
                      const next = e.target.value;
                      if (next.trim() === EXCHANGE_CATEGORY_NAME) {
                        setError(`「${EXCHANGE_CATEGORY_NAME}」是保留分类名`);
                        return;
                      }
                      setError(null);
                      updateDoc((d) => {
                        const cat = d.categoryInfos.find((c) => c.id === category.id);
                        if (cat) cat.name = next;
                      });
                    }}
                  />
                </label>
                <label>
                  类型
                  <select
                    value={category.shopType}
                    disabled={categoryLocked}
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
                    disabled={categoryLocked}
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
                {categoryLocked ? null : (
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
                )}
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
                        displayName={
                          itemMeta[row.itemResult.id]?.displayName ||
                          row.itemResult.id ||
                          "未设置"
                        }
                        id={row.itemResult.id || "unknown"}
                        modId={itemMeta[row.itemResult.id]?.modId}
                        iconUrl={
                          itemMeta[row.itemResult.id]?.iconUrl ||
                          iconUrlFromItemId(row.itemResult.id)
                        }
                        size={36}
                      />
                      <span className={styles.merchantText}>
                        <strong className={styles.merchantName}>
                          {itemTitle(
                            row.itemResult.id,
                            row.itemResult.count,
                            itemMeta,
                            "未设置结果物品",
                          )}
                        </strong>
                        <em className={styles.merchantId}>
                          {row.itemResult.id || "未设置物品 ID"}
                        </em>
                        <em>{merchantSubtitle(category.shopType, row, itemMeta)}</em>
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
              readOnly={categoryLocked}
              pricingConfig={pricingConfig}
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
  readOnly = false,
  pricingConfig,
  onChange,
  onDelete,
}: {
  shopType: string;
  merchant: ShopMerchant;
  readOnly?: boolean;
  pricingConfig: PricingConfigPublic | null;
  onChange: (next: ShopMerchant) => void;
  onDelete: () => void;
}) {
  const [picker, setPicker] = useState<null | "result" | "a" | "b">(null);
  const merchantRef = useRef(merchant);
  merchantRef.current = merchant;
  const priceTiers = useMemo(() => {
    const amount = Math.max(0, Math.floor(Number(merchant.money) || 0));
    if (amount <= 0) return [];
    const denoms = pricingConfig?.denominations?.length
      ? pricingConfig.denominations
      : FALLBACK_DENOMS;
    const preferLow =
      merchant.tradeType === "sell" ? Boolean(pricingConfig?.sell_prefer_low ?? true) : false;
    return packTwoTiers(amount, denoms, preferLow).tiers;
  }, [merchant.money, merchant.tradeType, pricingConfig]);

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
        {readOnly ? null : (
          <button type="button" onClick={onDelete}>
            删除商品
          </button>
        )}
      </div>
      {readOnly ? (
        <div className={styles.badge}>货币兑换商品只读，内容来自配置中的货币阶梯。</div>
      ) : null}
      {merchant.hasAdvanced ? (
        <div className={styles.badge}>该商品含高级配置，保存时会保留</div>
      ) : null}

      <StackField
        label="结果物品"
        stack={merchant.itemResult}
        readOnly={readOnly}
        onChange={(stack) => setStack("itemResult", stack || { id: "", count: 1 })}
        onPick={() => setPicker("result")}
      />

      {shopType === "currency" ? (
        <>
          <label>
            交易方向
            <select
              value={merchant.tradeType}
              disabled={readOnly}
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
              disabled={readOnly}
              onChange={(e) => patch({ money: Number(e.target.value) })}
            />
          </label>
          <div className={styles.priceBreak}>
            <span>货币拆分</span>
            <TierBreakdown tiers={priceTiers} />
          </div>
          {readOnly ? null : (
            <SuggestPrice
              itemId={merchant.itemResult.id}
              tradeType={merchant.tradeType}
              onApply={(money) => patch({ money })}
            />
          )}
        </>
      ) : (
        <>
          <StackField
            label="支付物品 A"
            stack={merchant.itemA || { id: "", count: 1 }}
            readOnly={readOnly}
            onChange={(stack) => setStack("itemA", stack)}
            onPick={() => setPicker("a")}
          />
          <StackField
            label="支付物品 B"
            stack={merchant.itemB || { id: "", count: 1 }}
            readOnly={readOnly}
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
          disabled={readOnly}
          onChange={(e) => patch({ stock: Number(e.target.value) })}
        />
      </label>

      {picker && !readOnly ? (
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
  readOnly = false,
  onChange,
  onPick,
}: {
  label: string;
  stack: ShopItemStack;
  readOnly?: boolean;
  onChange: (stack: ShopItemStack | null) => void;
  onPick: () => void;
}) {
  const stackRef = useRef(stack);
  stackRef.current = stack;
  return (
    <div className={styles.stack}>
      <div className={styles.stackHead}>
        <span>{label}</span>
        {readOnly ? null : (
          <button type="button" onClick={onPick}>
            挑选
          </button>
        )}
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
          disabled={readOnly}
          onChange={(e) => onChange({ ...stackRef.current, id: e.target.value })}
        />
        <input
          type="number"
          min={1}
          value={stack.count}
          disabled={readOnly}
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
      const [detail, cfg] = await Promise.all([
        fetchItemDetail(itemId),
        fetchPricingConfig().catch(() => null as PricingConfigPublic | null),
      ]);
      const scale = clampScale(
        readStoredScale(cfg?.scale ?? 10),
        cfg?.min_scale,
        cfg?.max_scale,
      );
      const quote = quoteFromDetail(detail, scale, cfg);
      const value = tradeType === "sell" ? quote?.sell_vss : quote?.buy_vss;
      if (value == null) {
        setHint("该物品暂无建议价");
        return;
      }
      onApply(value);
      setHint(`已填入建议价 ${value}（倍率 ${scale}）`);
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
