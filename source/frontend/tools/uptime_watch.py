#!/usr/bin/env python3
"""永久演示地址的存活巡检（给 cron 用，健康时零输出）。

判据（三条都要真取到数据，不看"进程还在"）：
  1) 首页 200 且 <title> 含 DagangJaga
  2) data/samples.js 200（离线数据包没缺，页面才会渲染出卡片）
  3) 二维码解码 == 首页 URL（现场扫的码必须指向当前地址）

输出约定：全部正常 → 什么都不打印（cron 静默）；有问题 → 打印人看得懂的告警。
用法：python tools/uptime_watch.py [--url https://...]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_URL = "https://zangbingyin-create.github.io/dagangjaga-demo/"
STATE = ROOT / "out" / "uptime_last.json"
QR = ROOT / "out" / "demo_qr.png"


def fetch(url: str, timeout: int = 15) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "dagangjaga-uptime/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read(200000)


def qr_text() -> str | None:
    try:
        import cv2  # 本机已装；没装就跳过这项，不算失败
    except Exception:  # noqa: BLE001
        return None
    if not QR.exists():
        return ""
    img = cv2.imread(str(QR))
    if img is None:
        return ""
    return cv2.QRCodeDetector().detectAndDecode(img)[0] or ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=DEFAULT_URL)
    args = ap.parse_args()
    url = args.url.rstrip("/") + "/"

    problems: list[str] = []
    checks: dict[str, object] = {}

    try:
        code, body = fetch(url)
        html = body.decode("utf-8", "replace")
        title = re.search(r"<title>(.*?)</title>", html, re.S)
        checks["index_status"] = code
        checks["title"] = (title.group(1).strip() if title else "")
        if code != 200:
            problems.append(f"首页 HTTP {code}")
        elif "DagangJaga" not in checks["title"]:
            problems.append(f"首页标题异常：{checks['title']!r}")
    except Exception as e:  # noqa: BLE001
        problems.append(f"首页打不开：{e.__class__.__name__}: {e}")

    try:
        code, body = fetch(url + "data/samples.js")
        checks["samples_status"] = code
        checks["samples_bytes"] = len(body)
        if code != 200 or len(body) < 1000:
            problems.append(f"samples.js 异常：HTTP {code} / {len(body)}B")
    except Exception as e:  # noqa: BLE001
        problems.append(f"samples.js 打不开：{e.__class__.__name__}: {e}")

    q = qr_text()
    checks["qr"] = q
    if q is None:
        checks["qr"] = "skipped(no cv2)"
    elif q.rstrip("/") + "/" != url:
        problems.append(f"二维码指向 {q!r}，与当前地址不一致（现场会扫到旧地址）")

    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps({
        "checked_at": dt.datetime.now().isoformat(timespec="seconds"),
        "url": url,
        "problems": problems,
        "checks": checks,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    if not problems:
        return 0  # 健康 → 静默

    print("🔴 DagangJaga 演示地址异常")
    print(f"地址：{url}")
    for p in problems:
        print(f"- {p}")
    print("兜底：直接双击 index.html（离线模式），或用 start_demo.cmd 起本地/隧道。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
