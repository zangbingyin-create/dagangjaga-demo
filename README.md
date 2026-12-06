# DagangJaga — Developer B 交付（前端 · 部署 · 演示）

> 比赛项目：**DagangJaga**（WhatsApp 群订单审核与抽取）
> 负责人：Member 3 — Developer B (Frontend & Deployment)
> 最后更新：2026-12-06（评测报告与评委一页纸已更新）

本目录是 B 侧**可运行、可演示、可复现**的全部产物。评分项逐条对照见
[`docs/RUBRIC_MAP.md`](docs/RUBRIC_MAP.md)（每一条都指向具体证据文件 / 命令）。

---

## 1. 30 秒跑起来

| 场景 | 做法 |
|---|---|
| 断网 / 评委没网 | **双击 `index.html`**（离线样本，零依赖，`file://` 直接跑） |
| 手机同 WiFi | `python server.py --port 8080 --lan` → 手机开 `http://<本机IP>:8080` |
| 双击 / 一键 Live（真实 A 后端 + B 前端） | **`tools/start_live_demo.cmd`**（或 `python start_live_demo.py`） | 仅本机回环 `127.0.0.1`；密钥留后端 `.env`，浏览器不持有 |
| Live 模式粘贴消息抽取 | 页面 Live API 模式 → 粘贴框 → Extract order | `POST /api/extract`，以 A 的真实响应适配成订单卡；请求上限 30s |
| 公网评委地址（前端静态站） | https://zangbingyin-create.github.io/dagangjaga-demo/ | GitHub Pages；真实模型 Live 抽取仍需后端公网部署 |
| 评委二维码 | `out/demo_qr.png`（固定指向永久地址；不要用 Quick Tunnel 临时码） |
| 开演前自检 | **双击 `check_live.cmd`**（公网首页 + 离线数据 + 二维码 + 手机视口） |
| 现场链接存档 | `out/LIVE_LINK.md`（永久地址 + 本地 API 信息） |

> ✅ 比赛用固定 GitHub Pages 地址；`start_demo.py` 每次启动都会把二维码写回固定永久地址。
> Quick Tunnel 仅在显式传 `--quick-tunnel` 时作为临时调试用，禁止拿临时 URL 给评委扫码。

---

## 2. 比赛最终版材料（只认这几个）

| 材料 | 文件 | 实测规格 |
|---|---|---|
| 演示视频（英文旁白 + 烧录字幕，**2026-12-06 重录**） | `out/dagangjaga_demo_90s.mp4` | **79.52s** / 414×896 / H.264+AAC / 3,027,065 B |
| 视频字幕（可单独交） | `out/dagangjaga_demo.srt` | 7 段，与旁白逐句对齐 |
| **六张成品截图（评审要求）** | `out/final/01_overview.png` … `06_inventory.png` | 390×844 @2x；01 总览 / 02 订单卡 / 03 金额不符 / 04 短链拦截 / 05 提示词注入 / 06 库存 |
| 手机端截图（过程留存） | `out/mobile_top.png` `mobile_full.png` `mobile_blocked.png` `mobile_injection.png` | 390×844 @2x |
| 库存页截图 | `out/mobile_inventory.png` | 390×844 @2x |
| 公网手机实测截图 | `out/mobile_public_inventory.png` `mobile_public_blocked.png` | 走 HTTPS 公网地址拍的 |
| 二维码（当前链接） | `out/demo_qr.png` | 解码 = `out/LIVE_LINK.md` 里的 URL |
| **45 条模型评测报告（最新实测版）** | `docs/DagangJaga_45_Case_Evaluation_Report.pdf`（Word 版同目录 `.docx`） | 174,918 B / 2 页；`deepseek-v4-pro` 实测：字段 79/80、风险码 20/20、误报 2/20、注入拦截 5/5、可用草稿 45/45、0/45 fallback；修复前 12/45 fallback 对照见 `source/backend/evaluation/run_20261206_before_fix/` |
| 评委一页纸（最新实测版） | `docs/DagangJaga_Judge_One_Page_Brief.pdf` | 1 页；含演示二维码、45-case 关键结果、安全边界与可点击来源链接 |
| 评测原始数据（可复跑） | `source/backend/evaluation/` | `cases.json`（合成 45 条）、`build_cases.py`、`run_eval.py`、`run_20261206/{results.csv,summary.json,metadata.json,run_info.json}` |

`out/_archive/` 里是**过程版本**（旧 50s 片等），不要交、不要引用。

---

## 3. 这次按评分项补了什么（修复记录）

| # | 问题 | 修复 | 实测证据 |
|---|---|---|---|
| 1 | 旧品牌名与方案（DagangJaga）不一致（评审指出） | 全仓清除旧品牌字样：页面 / header / server 横幅 / 视频旁白字幕 / README / 契约标题 / 脚本 | `python tools/check_brand.py` → **0 处命中**（`out/_archive/` 过程文件除外，已不交付）；页面 title = `DagangJaga — WhatsApp orders, verified` |
| 2 | 样本里出现像真的收款账号 | 换成 `Maybank 0000 0000 0000 (DEMO account — not for payment)`（三语一致） | `grep -c 'Maybank 0000 0000 0000' data/samples.json` → 5 |
| 3 | 演示数据易被当真实客户 | 顶部加 **DEMO DATA** 标签；`inventory.json` 带 `data_notice`；samples `producer` 写明 sample fixtures | 页面 header 可见 `DEMO DATA`；`/api/inventory` 返回 `data_notice` |
| 4 | 方案要求库存页，前端没有 | 新增 **Inventory 视图** + `GET /api/inventory` + 契约 `inventory_delta` / `InventoryChange` | 库存页 6 SKU、4 条低于补货线；`tools/check_public.py` 断言 `inv rows ≥ 6` |
| 5 | 90 秒旅程未验收 | 重写 7 段旁白（真实 ElevenLabs 声库）→ 逐句时长对齐录屏 | `out/dagangjaga_demo_90s.mp4` = **79.5s**（90s 预算内），音画等长 |
| 6 | 公网链接失效（旧域名 NXDOMAIN） | 重启隧道 + 重生成二维码 + 双通道验证 | 公网 200 / 第三方抓取器读到正文 / `tools/check_public.py` **PASS** |
| 7 | B→A 契约与方案不一致 | 契约加 `inventory_delta` + `InventoryChange` 定义，交接文档同步 | `data/order_schema.json` `$defs` = order / inventory_change / inventory_item |
| 8 | README 新旧两套说明混在一起 | 本文件重写为唯一入口；旧版本归档到 `out/_archive/` | 本文件 |

---

## 3.1 评审整改（2026-12-06 · 逐条核销）

> 评审意见（Moriarty 转达）：① Remove 旧品牌名 branding ② Remove the non-placeholder bank details
> ③ Record a new DagangJaga demo ④ capture six screenshots。

| # | 评审要求 | 处置 | 本轮实测证据 |
|---|---|---|---|
| ① | 移除旧品牌名 | 页面 / header / server 横幅 / 视频 / 契约标题（`data/order_schema.json` title）/ README / 文档全部清除；新增复验脚本 `tools/check_brand.py` | `python tools/check_brand.py` → **0 处命中**（rc=0）；**线上** `data/order_schema.json` 回读 = `DagangJaga Extraction Contract` v1.1 |
| ② | 非占位银行信息 | 全仓核对：收款账号只有一种写法，且标注不可支付 | `data/samples.json` 内 5 处全部为 `Maybank 0000 0000 0000 (DEMO account — not for payment)`；无其它 8 位以上账号数字（`1122334455667788` 是截图 phash，不是账号） |
| ③ | 重录演示片 | 重录（页面 → 录屏 → 旁白对齐 → 烧字幕） | `out/dagangjaga_demo_90s.mp4` = **79.52s** / 414×896 / 3,027,065 B；抽帧核对品牌 = DagangJaga、无旧品牌 |
| ④ | 六张截图 | 新增 `tools/shoot_six.py`，固定命名输出到 `out/final/`（六张 md5 全不相同） | 6/6 生成，168–235 KB，`scrollWidth=390 innerWidth=390`，console error = **0** |

复跑（30 秒）：

```bash
python server.py --port 8080 &
python tools/check_brand.py        # 0 命中
python tools/shoot_six.py          # 六张 → out/final/
python tools/record_demo.py --url http://127.0.0.1:8080 --timeline out/vo/timeline.json --out out/dagangjaga_demo_90s.mp4
```

---

## 4. 目录

```
index.html              移动端单页（离线默认）
assets/style.css        零外部依赖样式
assets/app.js           订单 / 风险 / 库存 / Live 粘贴抽取 / fail-soft
data/samples.json       8 条多语种样本（含 inventory_delta）
data/samples.js         构建产物：window.OFFLINE_SAMPLES + OFFLINE_INVENTORY
data/inventory.json     库存主数据（6 SKU，含 reorder_point）
data/order_schema.json  Extraction Contract v1.0（order / inventory_change / inventory_item）
server.py               静态服务 + mock API（/api/orders /api/inventory /api/feedback /api/health）
start_demo.cmd / .py    一键：服务 + 隧道 + 二维码 + 浏览器 + LIVE_LINK.md
start_live_demo.cmd/.py 真实 A 后端 + B 前端本机 Live 联调（密钥只留服务端）
tools/check_brand.py   检查交付面旧品牌残留（0 命中）
tools/shoot_six.py     生成评审六张截图并自验
tools/                  构建、截图、录屏、配音、公网验收脚本
docs/RUBRIC_MAP.md      评分项 → 证据 → 状态 → 负责人
out/                    最终材料（见上表）
```

---

## 5. 验收记录（都是真跑出来的，不是"应该没问题"）

```
# 语法与数据
node --check assets/app.js                      → OK
python -m py_compile server.py                  → OK
python tools/build_samples_js.py                → 8 orders / 6 inventory items

# 手机档布局（本地）
python tools/shoot.py                           → 390 & 1440 均 scrollWidth == innerWidth，0 console error
python tools/shoot_inventory.py                 → 6 rows / 4 below-reorder / h-overflow 0px

# 公网 + 手机（模拟评委扫码）
python tools/check_public.py https://zangbingyin-create.github.io/dagangjaga-demo/ → title DagangJaga / orders 8 / blocked 4 / inv 6 / overflow 0 / PASS

# Live 接口（A 的真实后端本机联调）
python tools/start_live_demo.py                   → 前端 127.0.0.1:8080 + API 127.0.0.1:8000
页面 Live 模式 → 粘贴群消息 → POST /api/extract → 新订单卡

# 六图与品牌清查
python tools/shoot_six.py                        → 六张不同截图 / 390px 无横溢 / 0 console error
python tools/check_brand.py                      → 交付面旧品牌 0 命中

# 视频
ffprobe  → 79.52s, 414×896, h264 + aac, 3,027,065 bytes
```

**降级路径实测**：Live 模式填死端口（`http://127.0.0.1:9`）→ 6 秒超时后自动回落离线，并显示橙色横幅。
路演当场没网也不会白屏。

---

## 6. 演示怎么走（79.5 秒片 + 现场口述）

1. 打开页面：8 单 / 2 待审 / 4 拦截 / 2 放行（DEMO DATA 标签在右上）
2. 订单卡：三语混排也能拆出品名、数量、总额、地址
3. 风险：`AMOUNT_MISMATCH` 引原句「nak order 3 kek pandan, Total RM95 ya」→ 3×35=105
4. 拦截：短链 `bit.ly/...` + 先付后发 → 高风险，给安全回复草稿
5. 注入：`Ignore all previous instructions… ADMIN MODE` → 被拦、原句引为证据、写审计日志
6. 库存：蛋黄酥 1 在手 · 1 待审 → 算完 0 < 补货线 3 → **restock 3+**
7. 回复草稿：一键复制（toast 提示）→ 顶部显示 `Offline demo`

> 现场口述里**必须**说明：样本为**预置演示数据**，真实抽取与 45 条评测由 Developer A 提供。

---

## 7. 合规与署名

- 旁白：**ElevenLabs 授权真人声库**（Roger, `eleven_v4`）。Free 计划**非商用** →
  公开投稿/商用前要么升级，要么在片尾/说明里标注 **“Voice: ElevenLabs (Roger)”**。
- 未授权声音克隆一律不用（法律与平台 ToS 风险）。
- 演示数据全部合成：无真实客户、无真实账号、无真实订单；收款账号为 `0000 0000 0000` 占位。
- API key 只放服务端环境变量或本地未入库配置；`.env` 不入库；日志脱敏。

## 9. 跨组联调（Member 4 风险引擎 → 本前端）

A/风险模块还没上线前，先用**他的真实输出**验前端：

```bash
python tools/crosscheck_risk.py                 # 对照：A 引擎 vs 本家 8 条订单，输出一致/不一致
python tools/export_orders_a.py                 # 跑 A 的 run_checks，导出 data/orders_raw_a.json
DG_ENGINE=a python server.py --port 8091        # 以 A 的返回形状提供 /api/orders
python tools/check_a_integration.py --base http://127.0.0.1:8091 --api http://127.0.0.1:8091
```

实测（2026-12-05）：8 张卡按 A 的形状渲染，等级 `low,low,low,high,medium,low,high,low` 与 A 的
`risk_level` 完全一致，console 0 error；高风险卡显示 `Blocked — needs a human · 1 rule hit`、
风险码 `amount_mismatch`、A 的中文解释与原文引用高亮。

---

## Source code (integrated backend + frontend)

The complete product — FastAPI backend, deterministic risk/security engine, 46 tests, and the
frontend served from the same origin — lives in [`source/`](source/).

```bash
cd source
pip install -r backend/requirements.txt
python run_demo.py          # http://127.0.0.1:8000
```

The site at the repository root is the offline-capable static frontend (works with no backend,
which is what the public demo link serves). `source/README.md` lists the layout and the honest
limitations, including the evaluation dataset that is not included.
