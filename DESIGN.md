# ViScriptShop 导出设计笔记

## 货币阶梯（低 → 高）

| 档 | 标识 | 种类 | 价值（VSS 单位） |
|----|------|------|------------------|
| 1 | `vss_gold` | VSS 虚拟金币（`money` 字段） | 1 |
| 2 | `lightmanscurrency:coin_copper` | 物品 | 10 |
| 3 | `lightmanscurrency:coin_iron` | 物品 | 100 |
| 4 | `lightmanscurrency:coin_gold` | 物品 | 1000 |
| 5 | `lightmanscurrency:coin_emerald` / `minecraft:emerald` | 物品（同值，ATM 互通） | 10000 |
| 6 | `lightmanscurrency:coin_diamond` | 物品 | 100000 |
| 7 | `lightmanscurrency:coin_netherite` | 物品 | 1000000 |

定价：**主源** CA `score`；统一倍率 `score_to_vss_scale`（默认 10，≥1）；可选 `[pricing_rules]`（精确 `buy_vss`/`score` 覆盖、namespace/tag 倍率、低分 soft 调整）。  
流程：CA score → 规则得到 `effective_score`（或绝对 `buy_vss`）→ `× scale` → VSS 整数 → **高面值优先** 至多 2 档，余数抹零。  
卖价：`floor(buy_vss × (1−fee))`，默认可偏好低面值拆分。  
Web 可用临时倍率预览（localStorage），导出仍用配置文件中的 `score_to_vss_scale`。  
标注 `pricing_source`：`ca_only` / `adjusted` / `override`。不默认因 GeoScan 未完成而拒绝出价；读取 `fusion.cost.status` / `cost.get` 的 `geo.complete`，未完成时提示分数可能尚未纳入世界采样。

落店时按**分类商店类型**分流（ViScriptShop 1.2.5）：

| `shopType` | 用途 | 支付字段 |
|------------|------|----------|
| `…shopType.currency`（通用货币） | CA 定价目录 | 仅 `money`（VSS）；itemA/B 可空 |
| `…shopType.item_for_item`（以物换物） | 「货币兑换」LC 币阶梯 | itemA/B 至少一侧有物；可兼 `money` |

**Upload 报错** `Trade Item A and Trade Item B cannot both be empty`：出现在 **以物换物** 分类里 A/B 皆空时。若目录误标成 `item_for_item` 却只写 `money`，上传会失败——应改为 `currency`。样例 `new.shop` 全是以物换物 + LC 铜币，故从不空 A/B，不代表货币店也要填 A/B。

## `.shop` schema（version_num=7）

根：gzip NBT，外层空名 Compound → 商店字段：

- `name`, `version_num`, `isQuickOpening`, `promotion*`, `lockedMerchantVisibility`
- `categoryInfos[]`：`shopType` = `currency` 或 `item_for_item`，`merchants[]`
- merchant：`itemA`/`itemB`/`itemResult`/`money`/`tradeType`/`stock`/`id`（UUID）

样例解码：`data/new.shop.decoded.json`（本地生成，可 gitignore）。

## NBT 工具

`nbtlib==1.12.1`（`pip` / 本目录 `.venv`）。

## 过滤策略（大型整合包）

仅靠 `exclude_id_prefixes` / `exclude_id_suffixes` **不够**：ATM10 一类包里 creative/infinite 物品命名各异（`mekanism:creative_bin`、`create:creative_motor`、`…creativesteam…`）。推荐组合：

| 规则 | 用途 |
|------|------|
| `require_ca_valid` | 丢掉 CA 无效/无配方分的条目（全量时最有效） |
| `exclude_mod_ids` | 整模组剔除（JEI/Jade/FTB Quests/货币模组本身等） |
| `exclude_id_contains` | 捕获 `:creative_`、`infinite_` 等跨模组模式 |
| `exclude_id_prefixes` / `suffixes` | 原版技术方块、`_spawn_egg`、已知 creative 前缀 |
| `exclude_exact_ids` | 包特有禁用物（解合成台、无限盘等） |

配置见 `config/default_pricing.toml`（按 ATM10 8.x 常见模式整理，非复制官方黑名单）。

## `.shop` 体积与限制

本地实测（gzip NBT）：约 **1930 条商品 → ~140 KB**（≈70 B/条）。线性外推：

| 收录条数 | 约估 `.shop` |
|----------|--------------|
| 5 000 | ~0.35 MB |
| 20 000 | ~1.4 MB |
| 50 000 | ~3.5 MB |

公开文档（[ViScriptShop wiki](https://doc.mafuyu.moe/wiki/ViScriptShop)、主模组 README）**未写**管理员 `.shop` 的硬性条数/体积上限。附属 **ViScriptShop Market** 才有「每店 200 上架」——那是玩家寄售，不是本导出管线。

实际瓶颈更可能是：打开/reload 耗时、编辑器卡顿、**单分类成百上千条**（每个物品还可能有买+卖两行）、分类过多。玩家端搜索能力有限时，ATM 级「全量导出」操作上不可用。建议：

1. **不要全量当运营店**：导出是原料；正式店应人工/脚本精选 SKU。
2. `exclude_mod_ids` 排除 `lightmanscurrency` 等（货币走「货币兑换」，不要当商品分类）。
3. `--buy-only` 去掉卖出行，列表大约减半。
4. `--max-per-category N` 限制每类条数（例如 80）。
5. 按 `--namespace` 拆多文件仍不够时，继续按标签/阶段拆店，而不是按模组堆进一个分类。
