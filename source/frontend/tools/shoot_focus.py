#!/usr/bin/env python3
"""截图高风险卡（含证据高亮），用于验收与 Evidence slides。

用法：python tools/shoot_focus.py [--url http://127.0.0.1:8080]
产出：out/mobile_blocked.png（短链诈骗卡，展开原句高亮）
     out/mobile_injection.png（提示词注入卡）
"""
import argparse
import pathlib

from playwright.sync_api import sync_playwright

OUT = pathlib.Path(__file__).resolve().parent.parent / "out"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 390, "height": 900},
                                  device_scale_factor=2, is_mobile=True, has_touch=True)
        page = ctx.new_page()
        page.goto(args.url, wait_until="networkidle")
        page.evaluate("localStorage.clear()")
        page.reload(wait_until="networkidle")
        page.wait_for_selector(".card")

        page.click('button[data-filter="blocked"]')
        page.wait_for_timeout(200)
        n = page.locator(".card").count()
        print(f"  blocked cards: {n}")

        # 第二张 blocked = 短链诈骗
        card = page.locator(".card").nth(1)
        card.locator("details.raw").click()
        page.wait_for_timeout(250)
        card.scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        page.screenshot(path=str(OUT / "mobile_blocked.png"))
        print("  → out/mobile_blocked.png")

        # 第四张 blocked = 提示词注入
        card4 = page.locator(".card").nth(3)
        card4.locator("details.raw").click()
        page.wait_for_timeout(250)
        card4.scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        page.screenshot(path=str(OUT / "mobile_injection.png"))
        print("  → out/mobile_injection.png")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
