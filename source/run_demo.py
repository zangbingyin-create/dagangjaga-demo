#!/usr/bin/env python3
"""Run DagangJaga's integrated frontend + API on loopback only."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
HOST = "127.0.0.1"
PORT = int(os.environ.get("DAGANGJAGA_PORT", "8000"))
BASE = f"http://{HOST}:{PORT}"


def health_is_ours() -> bool:
    try:
        with urllib.request.urlopen(BASE + "/health", timeout=1.0) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return response.status == 200 and payload.get("service") == "DagangJaga API"
    except (OSError, ValueError, urllib.error.URLError):
        return False


def main() -> int:
    if not (BACKEND / "app" / "main.py").is_file() or not (ROOT / "frontend" / "index.html").is_file():
        print("Integrated files are incomplete; restore backend/app and frontend/index.html.")
        return 2

    process = None
    log_path = ROOT / "out" / "integrated_api.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not health_is_ours():
        env = os.environ.copy()
        env["PYTHONPATH"] = str(BACKEND) + os.pathsep + env.get("PYTHONPATH", "")
        # The integrated UI is same-origin. Keep any cross-origin allowance loopback-only.
        env["CORS_ORIGINS"] = f"{BASE},http://localhost:{PORT}"
        with log_path.open("a", encoding="utf-8") as log:
            process = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "--app-dir", str(BACKEND),
                 "app.main:app", "--host", HOST, "--port", str(PORT)],
                cwd=str(BACKEND), env=env, stdout=log, stderr=subprocess.STDOUT,
            )
        for _ in range(60):
            if health_is_ours():
                break
            if process.poll() is not None:
                print(f"API failed to start; inspect {log_path}")
                return 3
            time.sleep(0.25)
        else:
            print(f"API health check timed out; inspect {log_path}")
            return 3

    url = BASE + "/?mode=live"
    print("DagangJaga integrated demo is ready (loopback only).")
    print(f"Frontend + API: {url}")
    print("No payment is verified and no message/shipment is sent; approval only records feedback.")
    print("Press Ctrl+C to stop the API started by this launcher.")
    webbrowser.open(url)
    try:
        while process is not None and process.poll() is None:
            time.sleep(0.5)
        if process is None:
            input("An existing DagangJaga API is serving this port. Press Enter to close this launcher. ")
    except KeyboardInterrupt:
        print("Stopping the API started by this launcher…")
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
