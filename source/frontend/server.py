#!/usr/bin/env python3
"""DagangJaga dev server — 静态页 + mock API。

为什么需要它：
  1) 手机在同一局域网访问（同一 WiFi 下用本机 IP:端口），方便真机验收；
  2) 提供 /api/orders 与 /api/feedback 的 mock，让前端「Live 模式」在 Developer A
     的 FastAPI 还没上线时就能端到端联调 —— 契约先跑通，后端一上线只换 base URL。

用法：
  python server.py                # 0.0.0.0:8080, mock API 开
  python server.py --port 9000
  python server.py --no-mock      # 只做静态，让前端直接打 Developer A 的 API
  python server.py --lan          # 打印局域网地址（手机扫/输入）

注意：mock 只是「按契约回放预置样本」，不含任何 LLM 调用，不代表真实抽取能力。
"""
import argparse
import json
import os
import pathlib
import socket
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent
SAMPLES = ROOT / "data" / "samples.json"
INVENTORY = ROOT / "data" / "inventory.json"
ORDERS_A = ROOT / "data" / "orders_raw_a.json"   # Member 4 risk_engine 的真实输出
MOCK_ENABLED = True


class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/health":
            self._json(200, {"ok": True, "mock": MOCK_ENABLED})
            return
        if path == "/api/orders" and MOCK_ENABLED:
            # ?engine=a → 回放「Member 4 的 risk_engine 真跑过一遍」的结果，
            # 前端用同一个 normalizeOrder 适配 A 的形状（联调口径，不是假数据）。
            use_a = (os.environ.get("DG_ENGINE","").lower()=="a") or "engine=a" in (self.path.split("?", 1)[1] if "?" in self.path else "")
            if use_a and ORDERS_A.exists():
                data = json.loads(ORDERS_A.read_text(encoding="utf-8"))
            else:
                data = json.loads(SAMPLES.read_text(encoding="utf-8"))
            self._json(200, data)
            return
        if path == "/api/inventory" and MOCK_ENABLED:
            data = json.loads(INVENTORY.read_text(encoding="utf-8"))
            self._json(200, data)
            return
        if path.startswith("/api/"):
            self._json(404, {"error": "invalid_input", "message": f"no such endpoint: {path}"})
            return
        super().do_GET()

    def do_POST(self):
        path = self.path.split("?")[0]
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "invalid_input", "message": "body is not JSON"})
            return

        if path == "/api/feedback" and MOCK_ENABLED:
            self._json(200, {"ok": True, "received": payload})
            return
        if path.startswith("/api/"):
            self._json(404, {"error": "invalid_input", "message": f"no such endpoint: {path}"})
            return
        self._json(405, {"error": "invalid_input", "message": "POST not allowed here"})

    def log_message(self, fmt, *args):
        # 精简日志：只关心 API 调用
        msg = fmt % args
        if "/api/" in msg or " 404 " in msg or " 500 " in msg:
            print("  " + msg)


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return None


def main():
    global MOCK_ENABLED
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--no-mock", action="store_true", help="关闭 mock API，只做静态服务")
    ap.add_argument("--lan", action="store_true", help="额外打印局域网地址")
    args = ap.parse_args()

    MOCK_ENABLED = not args.no_mock

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"DagangJaga dev server on http://127.0.0.1:{args.port}")
    print(f"  mock API : {'ON  (/api/orders, /api/feedback)' if MOCK_ENABLED else 'OFF'}")
    if args.lan:
        ip = lan_ip()
        if ip:
            print(f"  LAN      : http://{ip}:{args.port}   ← 手机同一 WiFi 直接打开")
    print("  Ctrl+C to stop")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
        srv.shutdown()


if __name__ == "__main__":
    main()
