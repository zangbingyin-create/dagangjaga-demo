# DagangJaga 前后端融合 · 最终版作品说明

版本：2026-12-06 · contract v1.1
交付入口：项目根目录 `run_demo.cmd`（本机 loopback 运行）

## 融合范围

将开发者 S 提供的 FastAPI 后端（已含网络安全/风险部分，即 Member 4 引擎）与既有前端单页
整合为一个"一个进程、一个源"的本机可运行作品。最终目录结构：

- `backend/` —— 后端源码 + 契约 + 测试（来自开发者 S 的 `dagangjaga_backend_integrated`）
- `frontend/` —— 页面 / 样式 / 浏览器端适配 / 离线样本（来自既有前端工作区）
- `run_demo.py` / `run_demo.cmd` —— 一体化本机启动入口
- `deliverables/` —— 演示录屏与字幕、本说明

## 实现了什么（前后端真正的融合，而非并列两份）

1. **同源部署**：FastAPI 同时提供 API 与前端静态页（`app.mount("/")`）。浏览器访问
   `/api/orders`、`/api/inventory`、`/api/extract`、`/api/feedback` 都是同源请求，
   不需要再在页面设置里填跨域 API 地址。前端有 `?mode=live` 显式开关 + loopback 守卫才进入 Live，
   公网演示站不会被静默迫为调用任意远程 API。
2. **前端即消费端**：前端 `loadSettings` 在 loopback 且 `?mode=live` 时自动把 `apiBase`
   设为 `location.origin`，其余一律沿用原离线模式（公网兜底照旧）。
3. **动作措辞修正**："Approve & send / Approved & queued" 改为
   "Approve (record) / Approval recorded" —— 与本演示实际行为一致：只是记录人工确认反馈，
   不发送消息、不发货、不验证到账（不夸大能力，评委不会误读）。
4. **CORS 收敛**：默认放行源改为 loopback 本机源（`127.0.0.1:8000`、`localhost:8000`），
   不再默认放开公网源；仍可通过 `CORS_ORIGINS` 显式添加。

## 网络安全部分（后端已内置，本融合保留）

后端已包含 Member 4 安全/风险引擎，其能力被本次融合完整继承：

- 确定性代码规则：金额对账、库存不足、可疑链接、重复付款截图（dHash）、提示词注入、关键词线索。
- 模型输出白名单守卫：模型不能写入 `paid / approved / needs_human=false / risk_score` 等字段。
- 证据只取自原句：风险结论都带 `evidence_quote`，前端只展示、不判定。
- 输入防御：长度/图片大小限制、按 IP 限流（`RATE_LIMIT_PER_MIN`，默认 20/min）。
- 错误统一信封：`{error, message, request_id}`；未知异常不泄漏内部细节。
- 无模型凭据时保守降级：不强猜产品/价格，要求人工复核（实测定能拦截提示词注入并置 blocked）。

## 实测验证（最终版作品）

- 后端测试：`46 passed in 1.50s`（原 44 + 新增 2 条前端集成测试）。
- JS 语法：`node --check assets/app.js` → JS-OK。
- 真实 HTTP 冒烟（`uvicorn app.main:app --port 8811`，loopback）：
  - `/health` → online / contract v1.1
  - `/` → 后端直接服务前端页面（同源）
  - `/api/orders` → contract 1.1 / 0 条（交付包为干净空订单）
  - `/api/inventory` → 6 条合成演示库存
  - `/assets/app.js` → 200
  - `POST /api/extract`（含提示词注入、无 key）→ status=failed / risk=high / blocked=true / injection_detected=true
  - `/docs`、`/openapi.json` → 200（挂载静态页不影响 API 文档）

## 安全边界与交付注意

- 这是比赛演示构建，不是可直接公网部署的生产系统。启动脚本强制 loopback，CORS 只放行本机源，
  不配 `0.0.0.0`、不开放端口、`.env` 不进入交付包。
- 本交付包不含：开发者本机 `.env`、模型密钥、测试订单、真实客户数据（`orders.json`/`feedback.json` 为空）。
- 公网部署前仍需另行评估：鉴权、HTTPS、反向代理可信转发头、持久化数据库、备份与滥用监控。

## 与提交要求对应

- 需要一个"前后端融合的最终版本作品"：即本项目根目录（解压后按 README 一键运行）。
- 若要求"可运行链接"：公网静态站 `https://zangbingyin-create.github.io/dagangjaga-demo/`（离线兜底档）；
  若要后端 API 演示，请在本机运行 `run_demo.cmd`。
- 若要求源代码包：打包本项目根目录（剔除 `.env`、`data/orders.json`、`data/feedback.json`、`out/`）。