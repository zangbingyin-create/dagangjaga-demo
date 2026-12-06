#!/usr/bin/env python3
"""在「手机尺寸 + 公网 HTTPS」下验收 demo（模拟评委拿手机扫二维码打开）。

判据不是「本地能跑」，而是：
  1) 公网 HTTPS 真能打开（不是 127.0.0.1）
  2) 手机宽度 390 下无横向溢出
  3) 订单卡、库存页、拦截筛选都真能点开

用法：python tools/check_public.py https://xxx.trycloudflare.com
"""
import pathlib
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out"


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python tools/check_public.py <public https url>")
        return 2
    url = sys.argv[1].rstrip("/") + "/"

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                            user_agent=("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                                        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"))
        page = ctx.new_page()
        page.goto(url, wait_until="networkidle", timeout=45000)

        title = page.title()
        cards = page.locator("article.card").count()
        page.locator('button[data-view="inventory"]').click()
        page.wait_for_timeout(400)
        inv_rows = page.locator("article.inv").count()
        overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        page.screenshot(path=str(OUT / "mobile_public_inventory.png"))
        page.locator('button[data-view="orders"]').click()
        page.locator('button[data-filter="blocked"]').click()
        page.wait_for_timeout(300)
        blocked = page.locator("article.card").count()
        page.screenshot(path=str(OUT / "mobile_public_blocked.png"))

        print(f"url      : {url}")
        print(f"title    : {title}")
        print(f"orders   : {cards}")
        print(f"blocked  : {blocked}")
        print(f"inv rows : {inv_rows}")
        print(f"overflow : {overflow}px")
        ok = ("DagangJaga" in title) and cards >= 8 and inv_rows >= 6 and overflow <= 0 and blocked >= 4
        print("RESULT:", "PASS" if ok else "FAIL")
        ctx.close()
        b.close()
        return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
