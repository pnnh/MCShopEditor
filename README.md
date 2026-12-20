# MCShopEditor

基于姊妹项目 **MCFusionAgent**（JEI 元数据 + Complexity Analyzer score）生成 [ViScriptShop](https://doc.mafuyu.moe/wiki/ViScriptShop) `.shop` 商店文件的独立工具仓库。

由 `MCFusionAgent/examples/vssshop` 迁出后在此单独维护；本地默认与 `../MCFusionAgent` 并列。

## 功能概览

- 通过 HTTP `/rpc` 拉取物品列表与 CA 分数
- 可将完整目录、分数和图标缓存到本地 SQLite，之后 Web 可离线查询
- 按 `config/default_pricing.toml` 定价（score → VSS；卖价默认抽成 20%）
- 写出 JSON / CSV / gzip NBT `.shop`
- 目录分类使用 **通用货币**（`shopType.currency`，仅 `money`）
- 追加「货币兑换」分类（`item_for_item`，LC 币阶梯 + 绿宝石互通）
- ATM 向排除规则、进度日志、连接失败友好提示
- **Web UI**（`web/` + FastAPI）：JEI 风格搜索、价格/分类建议，以及本地 `.shop` 商店编辑

## 依赖

| 依赖 | 说明 |
|------|------|
| Python 3.11+ | 导出脚本与 FastAPI |
| Node.js 20+ | Web 前端（`web/`） |
| 运行中的 MCFusionAgent 桥接 | 默认 `http://127.0.0.1:25610`（客户端进世界） |
| JEI + Complexity Analyzer | 由游戏侧提供物品与分数 |
| ViScriptShop（可选） | 游戏内加载/验收 `.shop` |
| Lightman's Currency（可选） | 「货币兑换」与样例支付物 |

Python 包见 `requirements.txt`（`requests`、`nbtlib`、`fastapi`、`uvicorn`）。

## 准备

先启动游戏，并让 MCFusionAgent 客户端进入世界；在 `mcfusionagent-client.toml` 中配置 `bridge.authToken`。桥接默认监听 `http://127.0.0.1:25610`，提供 `/health`、`/rpc` 等接口。Web UI **不会**直接访问这个端口。

本仓库的 FastAPI（默认 `8765`）再去调用模组桥接。浏览器只请求 Next.js（`3000`）上的 `/api/*`，由前端代理到 FastAPI。

### Linux / macOS

```bash
# 1) 游戏：MCFusionAgent 客户端进世界；mcfusionagent-client.toml 配置 bridge.authToken
export MCFUSION_TOKEN='你的令牌'

# 2) 本仓库 Python 环境
cd /path/to/MCShopEditor
# 若 shell 把 uv 写成 alias，请用绝对路径：
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

### Windows（PowerShell）

Windows 上虚拟环境在 `.venv\Scripts\`，没有 `.venv/bin/python`。`uv venv` 默认也不装 `pip`，请继续用 `uv pip`。

```powershell
cd E:\path\to\MCShopEditor

# 若 .venv 已存在，可跳过创建；需要重建时加 --clear
uv venv .venv

# 激活（成功后提示符前会出现 (.venv)）
.\.venv\Scripts\Activate.ps1

# 安装依赖：不要写 .venv/bin/python
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
# 已激活时也可以：uv pip install -r requirements.txt

# PowerShell 用 $env: 设置环境变量，不要用 export
$env:MCFUSION_TOKEN = '你的令牌'
```

若执行 `Activate.ps1` 被策略拦截，可以不激活，后续一律改用 `.venv\Scripts\python.exe`。

Cursor 可在本仓库或 MCFusionAgent 根目录配置 MCP，指向 `http://127.0.0.1:25610/mcp`，Header：`Authorization: Bearer ${env:MCFUSION_TOKEN}`。

## Web UI（搜索 + 商店编辑）

顶部导航分为「物品搜索」和「商店列表」。物品搜索按 JEI 风格语法查看元数据与建议买/卖价、分类，并可把当前物品按搜索页倍率写入商店的通用货币分类。商店列表管理 `data/shops/` 中的 `.shop` 文件，可新建、上传、打开、保存、下载和删除。编辑页支持通用货币与以物换物分类；可一键加入只读的「货币兑换」分类，内容按 `config/default_pricing.toml` 的货币阶梯生成。促销、阶段、指令等高级字段会原样保留。编辑页「填入建议价」使用与搜索页相同的倍率；价格旁会按搜索页同样方式拆成 LC 货币并显示图标。

首次使用或点击「更新缓存」时，需要游戏内 MCFusionAgent 桥接（`25610`）在线，并且 CA 已就绪、GEO 已完成。完成本地缓存后，日常搜索可以只开 FastAPI（`8765`）和 Next.js（`3000`），不必一直开着游戏。

### Linux / macOS

```bash
# 终端 1：API（复用 scripts/，默认端口 8765）
export MCFUSION_TOKEN='你的令牌'
.venv/bin/uvicorn api.main:app --reload --host 127.0.0.1 --port 8765

# 终端 2：前端（开发时代理 /api → 8765）
cd web
npm install
npm run dev
```

### Windows（PowerShell）

```powershell
# 终端 1：API（复用 scripts/，默认端口 8765）
cd E:\path\to\MCShopEditor
.\.venv\Scripts\Activate.ps1
$env:MCFUSION_TOKEN = '你的令牌'
python -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8765

# 终端 2：前端（开发时代理 /api → 8765）
cd E:\path\to\MCShopEditor\web
npm install
npm run dev
```

未激活虚拟环境时，终端 1 可改用：

```powershell
$env:MCFUSION_TOKEN = '你的令牌'
.\.venv\Scripts\python.exe -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8765
```

浏览器打开 `http://localhost:3000`。搜索语法子集：普通关键词、`@modid`、`#tag` / `#ns:path`（AND）。

页面右上角若显示「API 不可用」，通常是 FastAPI 没在 `8765` 监听，或前端把 `/api` 代理到了错误地址。`MCSHOP_API_PROXY` 应指向 FastAPI（`http://127.0.0.1:8765`），不要写成模组桥接端口 `25610`。

物品图标：依赖 MCFusionAgent `bridge.icons.enabled`（list/get 返回 `iconUrl`）。本 API 将桥接地址改写为 `/api/icons/...` 并服务端 Bearer 拉 PNG，浏览器不接触令牌；图标不可用时回退占位图。完成本地缓存后，图标改由 `data/cache/current/icons/` 提供。

### 本地 SQLite 缓存

完整快照包含当前 Web 所需的物品列表、详情 Tags、CA 分数、GEO 状态和 PNG 图标。缓存完整后，`/api/items`、详情和图标都只读 SQLite；游戏可以关闭。

初次缓存或更新缓存都要求客户端桥接在线（25610），并且 CA READY、GEO COMPLETE。专用服务端 25611 不能渲染图标，不能用来灌库。

```powershell
# 查看缓存状态
.\.venv\Scripts\python.exe scripts\cache_catalog.py --status

# 初次落库；若上次中断，再次运行会从暂存续跑
.\.venv\Scripts\python.exe scripts\cache_catalog.py --token $env:MCFUSION_TOKEN

# 从游戏重新全量同步
.\.venv\Scripts\python.exe scripts\cache_catalog.py --token $env:MCFUSION_TOKEN --refresh
```

Web 页右上角提供「初次缓存 / 更新缓存」。写入过程在 `data/cache/staging/`，校验通过后才会替换 `data/cache/current/`。该目录已加入 `.gitignore`。

### 商店文件库

Web「商店列表」只读写 `data/shops/*.shop`。新建商店会生成一个空的通用货币分类。保存为显式操作；下载得到 gzip NBT `.shop`，可再拷到游戏的 `ldlib2/assets/viscript_shop/shop/`。该目录已加入 `.gitignore`。

物品搜索页可把当前物品加入已有商店：在列表点「加入」，或在详情点「加入商店」，再选择商店、通用货币分类和买入/卖出方向。写入价格使用搜索页当前倍率。同一分类里已有相同物品和交易方向时会跳过。

定价：默认以 CA score 为主；`score_to_vss_scale`（默认 **10**，须 ≥1）统一把 score 换成买价。可选 `[pricing_rules]` 做覆盖/倍率。Web 详情在建议买价旁可选临时倍率（1/5/10/20/50/100 或自定义，上限 1000），本地 `localStorage` 记住；买/卖价与拆分会随倍率重算。

可选：`web/.env.local` 中设置 `MCSHOP_API_PROXY=http://127.0.0.1:8765`（见 `.env.local.example`）。默认已是这个地址，一般不必再配。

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

Windows 上将上面命令里的 `.venv/bin/python` 换成 `.venv\Scripts\python.exe`，并把 `"$MCFUSION_TOKEN"` 换成 `$env:MCFUSION_TOKEN`。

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
.venv/bin/python scripts/test_pricing_rules.py
.venv/bin/python scripts/test_filters.py
.venv/bin/python scripts/test_shop_nbt.py
.venv/bin/python scripts/test_catalog.py
.venv/bin/python scripts/test_icons.py
.venv/bin/python scripts/test_catalog_cache.py
.venv/bin/python scripts/test_shop_codec.py
```

Windows：把 `.venv/bin/python` 换成 `.venv\Scripts\python.exe`。

## 游戏内验收

1. 在含 ViScriptShop 的客户端/服务端中，将 `out/mcfusion_export.shop` 放到 `ldlib2/assets/viscript_shop/shop/`（以 VSS 文档为准）
2. `/viscript_shop reload` 后 `/viscript_shop open mcfusion_export`

在 MCFusionAgent 开发环境可用 `./gradlew runClient`（Windows 为 `.\gradlew.bat runClient`；可选 `-PnoVss` / `-PnoLc` 关闭 VSS/LC）。

## 文档

- [DESIGN.md](./DESIGN.md) — schema、定价、体积与过滤策略
- [TASKS.md](./TASKS.md) — 迁移前任务勾选
