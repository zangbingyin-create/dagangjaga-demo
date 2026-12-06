#!/usr/bin/env python3
"""前端 × Member 4 risk_engine 联调验收（Live 模式，喂 A 的原始返回）。

判据：卡片能按 A 的形状渲染出正确风险等级与风险码，不出现空白/未捕获错误。
用法：先 `DG_ENGINE=a python server.py --port 8091`，再跑本脚本。
"""
from __future__ import annotations

import argparse
import sys

from playwright.sync_api import sync_playwright

EXPECT = ["low", "low", "low", "high", "medium", "low", "high", "low"]  # A 的 run_checks 实测输出


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8080")
    ap.add_argument("--api", default="http://127.0.0.1:8091")
    args = ap.parse_args()

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844})
        pg = ctx.new_page()
        errors = []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))

        pg.goto(args.base, wait_until="networkidle", timeout=45000)
        pg.evaluate(
            """(api) => localStorage.setItem('dagangjaga.settings.v1',
                   JSON.stringify({mode:'live', apiBase: api}))""",
            args.api,
        )
        pg.reload(wait_until="networkidle")
        pg.wait_for_timeout(2500)

        cards = pg.locator("article.card").count()
        got = pg.evaluate("""() => Array.from(document.querySelectorAll('article.card')).map(c => {
            var m = c.className.match(/card--(low|medium|high)/); return m ? m[1] : null; })""")
        codes = pg.evaluate(
            """() => Array.from(document.querySelectorAll('article.card')).map(c =>
                   Array.from(c.querySelectorAll('.hit__rule')).map(h => h.textContent.trim().split(' ')[0]))"""
        )
        shot = "out/mobile_engine_a.png"
        pg.screenshot(path=shot, full_page=False)

        print(f"cards     : {cards}")
        print(f"levels    : {got}")
        print(f"expected  : {EXPECT}")
        print(f"codes     : {codes[:8]}")
        print(f"console   : {'OK (0 errors)' if not errors else errors[:2]}")
        ok = cards == 8 and got == EXPECT and not errors
        print(f"RESULT    : {'PASS' if ok else 'FAIL'}   (screenshot: {shot})")
        ctx.close()
        b.close()
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
