# MCShopEditor

基于姊妹项目 **MCFusionAgent**（JEI 元数据 + Complexity Analyzer score）生成 [ViScriptShop](https://doc.mafuyu.moe/wiki/ViScriptShop) `.shop` 商店文件的独立工具仓库。

由 `MCFusionAgent/examples/vssshop` 迁出后在此单独维护；本地默认与 `../MCFusionAgent` 并列。

## 功能概览

- 通过 HTTP `/rpc` 拉取物品列表与 CA 分数
- 按 `config/default_pricing.toml` 定价（score → VSS；卖价默认抽成 20%）
- 写出 JSON / CSV / gzip NBT `.shop`
- 目录分类使用 **通用货币**（`shopType.currency`，仅 `money`）
- 追加「货币兑换」分类（`item_for_item`，LC 币阶梯 + 绿宝石互通）
- ATM 向排除规则、进度日志、连接失败友好提示

## 依赖

| 依赖 | 说明 |
|------|------|
| Python 3.11+ | 导出脚本 |
| 运行中的 MCFusionAgent 桥接 | 默认 `http://127.0.0.1:25610`（客户端进世界） |
| JEI + Complexity Analyzer | 由游戏侧提供物品与分数 |
| ViScriptShop（可选） | 游戏内加载/验收 `.shop` |
| Lightman's Currency（可选） | 「货币兑换」与样例支付物 |

Python 包见 `requirements.txt`（`requests`、`nbtlib`）。

## 准备

```bash
# 1) 游戏：MCFusionAgent 客户端进世界；mcfusionagent-client.toml 配置 bridge.authToken
export MCFUSION_TOKEN='你的令牌'

# 2) 本仓库 Python 环境
cd /path/to/MCShopEditor
# 若 shell 把 uv 写成 alias，请用绝对路径：
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

Cursor 可在本仓库或 MCFusionAgent 根目录配置 MCP，指向 `http://127.0.0.1:25610/mcp`，Header：`Authorization: Bearer ${env:MCFUSION_TOKEN}`。

## 试运行 vs 全量

| 命令 | 效果 |
|------|------|
| `--query ore --limit 15` | 只搜含 ore 的物品，最多 15 条 |
| **不加参数** | **不是全量**：默认 `--limit 20`、`--namespace minecraft` |
| `--limit 0` | 当前过滤下不截断条数 |
| `--limit 0 --all-namespaces` | JEI 全模组列表（仍受 CA/排除表约束） |

```bash
# 小样本
.venv/bin/python scripts/export_shop.py \
  --token "$MCFUSION_TOKEN" \
  --namespace minecraft \
  --query ore \
  --limit 15 \
  --format all

# 较大导出（建议限制体验）
.venv/bin/python scripts/export_shop.py \
  --token "$MCFUSION_TOKEN" \
  --limit 0 \
  --all-namespaces \
  --buy-only \
  --max-per-category 80 \
  --format all
```

输出：`out/items.json`、`out/items.csv`、`out/mcfusion_export.shop`。  
日志：`out/logs/export_shop-<时间戳>.log` 与 `out/logs/latest.log`。

游戏未开时桥接 Connection refused，脚本以中文提示退出（码 2）。

仅预览：

```bash
.venv/bin/python scripts/export_shop.py --token "$MCFUSION_TOKEN" --limit 5 --dry-run
```

## 货币与商店类型

1. VSS 虚拟金币（目录商品的 `money`）
2. LC 铜 → 铁 → 金 → 绿宝石币 → 钻石币 → 下界合金币（默认 ×10；用于「货币兑换」）
3. 原版 `minecraft:emerald` 与 LC 绿宝石币同值

| 分类类型 | `shopType` | 支付 |
|----------|------------|------|
| 目录（材料/食物/…） | `currency` | 仅 VSS `money`，itemA/B 可空 |
| 货币兑换 | `item_for_item` | LC 币以物换物 |

若 Upload 报 `Trade Item A and Trade Item B cannot both be empty`，说明货币商品被放进了以物换物分类——请使用本仓库当前写出逻辑重新导出。

## 过滤（大型整合包）

见 `config/default_pricing.toml` 的 `[filters]`：`exclude_mod_ids` / `contains` / `exact` / prefix / suffix，默认 `require_ca_valid = true`。

ATM 级全量不宜当作运营店：导出是原料；用 `--buy-only`、`--max-per-category`、按 namespace 拆店。细节见 [DESIGN.md](./DESIGN.md)。

## 单测（无需游戏）

```bash
.venv/bin/python scripts/test_pricing.py
.venv/bin/python scripts/test_filters.py
.venv/bin/python scripts/test_shop_nbt.py
```

## 游戏内验收

1. 在含 ViScriptShop 的客户端/服务端中，将 `out/mcfusion_export.shop` 放到 `ldlib2/assets/viscript_shop/shop/`（以 VSS 文档为准）
2. `/viscript_shop reload` 后 `/viscript_shop open mcfusion_export`

在 MCFusionAgent 开发环境可用 `./gradlew runClient`（可选 `-PnoVss` / `-PnoLc` 关闭 VSS/LC）。

## 文档

- [DESIGN.md](./DESIGN.md) — schema、定价、体积与过滤策略
- [TASKS.md](./TASKS.md) — 迁移前任务勾选
