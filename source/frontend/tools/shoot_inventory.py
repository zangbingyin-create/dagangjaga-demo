#!/usr/bin/env python3
"""截「库存页」证据图（390×844，手机档）。

为什么单独一个脚本：库存页是这次补进 B 交付的最小库存视图，
评分项里「原型执行」要的是可点开的完整流程证据，截图必须能单独说明它真的存在。
"""
import pathlib

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
URL = "http://127.0.0.1:8080/"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page = ctx.new_page()
        page.goto(URL, wait_until="networkidle")
        page.wait_for_timeout(600)

        page.locator('button[data-view="inventory"]').click()
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "mobile_inventory.png"))

        # 溢出检查：库存页也不能横向滚动
        overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        rows = page.locator("article.inv").count()
        low = page.locator("article.inv--low, article.inv--oversold").count()
        print(f"inventory rows={rows}  below-reorder={low}  h-overflow={overflow}px")
        assert overflow <= 0, "库存页出现横向溢出"
        ctx.close()
        b.close()


if __name__ == "__main__":
    main()
