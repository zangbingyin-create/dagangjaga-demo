#!/usr/bin/env python3
"""启动本地演示前端 + Developer A 的真实 FastAPI（仅绑定 127.0.0.1）。

双击 start_live_demo.cmd 调用此脚本。密钥只从 A 后端本地 .env 读取；
不输出、不复制、不传到浏览器。页面 Live API base 固定为 http://127.0.0.1:8000。
真实线上后端启用后，只需在页面设置里换成公网 HTTPS 地址。
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

ROOT = pathlib.Path(__file__).resolve().parent
BACKEND = pathlib.Path.home() / "Documents" / ".hermes" / "desktop-attachments" / "dj_backend" / "dagangjaga_backend_integrated"
HOST = "127.0.0.1"
FRONT_PORT = 8080
API_PORT = 8000


def reachable(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def main() -> int:
    if not (BACKEND / "app" / "main.py").is_file():
        print(f"找不到 Developer A 后端：{BACKEND}")
        return 2
    envfile = BACKEND / ".env"
    if not envfile.exists():
        print("未找到后端本地 .env；请先按 README 配置 DEEPSEEK_API_KEY。")
        return 2

    # Never bind to LAN/public interfaces; no API key is placed in browser-visible assets.
    env = os.environ.copy()
    env["PYTHONPATH"] = str(BACKEND) + os.pathsep + env.get("PYTHONPATH", "")
    # Bounded local development CORS origins only; the process binds 127.0.0.1.
    # This does not add a wildcard or publish the API key.
    env["CORS_ORIGINS"] = ",".join(sorted(set(filter(None, [
        env.get("CORS_ORIGINS", ""),
        "http://127.0.0.1:8080", "http://localhost:8080",
    ]))))
    procs = []
    try:
        if not reachable(f"http://{HOST}:{API_PORT}/health"):
            api = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "--app-dir", str(BACKEND),
                 "app.main:app", "--host", HOST, "--port", str(API_PORT)],
                cwd=str(BACKEND), env=env,
                stdout=(ROOT / "out" / "live_api.log").open("a", encoding="utf-8"),
                stderr=subprocess.STDOUT,
            )
            procs.append(api)
            for _ in range(40):
                if reachable(f"http://{HOST}:{API_PORT}/health"):
                    break
                if api.poll() is not None:
                    print("后端启动失败；请查看 out/live_api.log")
                    return 3
                time.sleep(0.5)
            else:
                print("后端健康检查超时；请查看 out/live_api.log")
                return 3

        # Force localhost-only listener; reuse existing mock server only if it is already up.
        front_url = f"http://{HOST}:{FRONT_PORT}/"
        if not reachable(front_url + "api/health"):
            front = subprocess.Popen(
                [sys.executable, "server.py", "--host", HOST, "--port", str(FRONT_PORT)],
                cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            procs.append(front)
            for _ in range(20):
                if reachable(front_url + "api/health"):
                    break
                if front.poll() is not None:
                    print("前端服务启动失败（8080 端口可能被占用）")
                    return 4
                time.sleep(0.25)

        # Save only endpoint URL in local browser storage; never persist API key.
        js = "localStorage.setItem('dagangjaga.settings', JSON.stringify({mode:'live',apiBase:'http://127.0.0.1:8000'}));"
        with urllib.request.urlopen(front_url, timeout=4) as r:
            page = r.read().decode("utf-8", "replace")
        if "assets/app.js" not in page:
            print("前端入口读取失败")
            return 5
        # one-off browser bootstrap page avoids editing shared static HTML or injecting key
        boot = ROOT / "out" / "open_live.html"
        boot.write_text(f'<meta http-equiv="refresh" content="0;url={front_url}"><script>{js}</script>', encoding="utf-8")
        # Store settings with Playwright only when available; otherwise open normal page and ask one-time setting.
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page()
                page.goto(front_url, wait_until="domcontentloaded")
                page.evaluate(js)
                browser.close()
        except Exception:
            pass
        webbrowser.open(front_url)
        print("Local live demo is running (localhost only).")
        print(f"Frontend: {front_url}")
        print(f"API: http://{HOST}:{API_PORT}  (model/key remain server-side)")
        print("Keep this window open during the demo; Ctrl+C stops services started by this script.")
        while True:
            time.sleep(2)
    except KeyboardInterrupt:
        print("Stopping started demo processes…")
    finally:
        for proc in reversed(procs):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
