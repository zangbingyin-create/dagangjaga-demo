# DagangJaga — integrated demo build

前端单页与 Developer S 提供的 FastAPI 后端（包含 Member 4 安全/风险引擎）已整合为一个可本机运行的作品。FastAPI 同时提供前端页面、订单/库存/反馈接口、消息抽取及确定性风险检查；浏览器请求同源，不需要单独配置 API 地址。

## 启动

Windows：双击项目根目录的 `run_demo.cmd`。首次运行前，在项目目录打开终端安装依赖：

```text
python -m pip install -r backend/requirements.txt
```

也可运行 `python run_demo.py`。默认只绑定 `127.0.0.1:8000`，启动后自动打开浏览器并进入 Live API。按 Ctrl+C 关闭本启动器创建的服务。

无模型凭据时，服务仍可运行：使用保守解析，产品/价格不明时不猜测，并要求人工复核。若要启用模型，把 `backend/.env.example` 复制为 `backend/.env`，只在本机 `.env` 填入获批的 `DEEPSEEK_API_KEY`；`.env` 已忽略，不要提交或分享。离线演示仍可直接打开 GitHub Pages 或前端 `index.html`，不依赖模型服务。

## 集成接口

- `GET /health`：服务与模型配置状态
- `GET /api/orders?limit=50`：读取订单（契约版本 1.1）
- `GET /api/inventory`：读取演示库存
- `POST /api/extract`：粘贴订单消息，返回订单、风险命中与追踪 ID
- `POST /api/feedback`：记录人工确认/复核/拒绝动作；不发送消息、不发货
- `POST /api/phash`：支付截图 dHash 接口（≤5 MB）
- `GET /docs`：本机 API 文档

前端只负责呈现，不自行判定风险；后端代码规则做确定性校验，模型仅辅助抽取/语义解释。所有付款状态仍需商家在自己的银行应用核实；系统不会验证到账。

## 安全边界

这是比赛演示构建，不是可直接公网部署的生产系统。启动脚本强制使用 loopback（`127.0.0.1`），CORS 仅放行 loopback 本机源，不配置通配符；模型密钥只从服务端环境变量/本机 `.env` 读取，不进入浏览器或静态资源。输入长度/图片大小、请求频率、模型字段白名单、风险规则和错误响应由后端实施。不要改成 `0.0.0.0`、不要把 `.env` 放进交付包、不要对外开放端口。公网部署前仍需另行评估鉴权、HTTPS、反向代理可信转发头、持久化数据库、备份与滥用监控。

订单与反馈写入 `backend/data/` 本机 JSON 文件；当前包使用合成库存、空订单文件，不含开发者本机 `.env`、测试订单或真实客户数据。清理本地演示数据时停止服务后清空 `orders.json` 与 `feedback.json`。

## 目录

- `frontend/`：页面、样式、浏览器端适配与离线样本
- `backend/`：FastAPI、抽取/风险引擎、契约和测试
- `deliverables/`：演示录屏与字幕
- `run_demo.py` / `run_demo.cmd`：一体化本机启动入口
