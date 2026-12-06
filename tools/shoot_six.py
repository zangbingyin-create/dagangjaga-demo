#!/usr/bin/env python3
"""评审要求的六张成品截图（手机档 390×844 @2x，进 Evidence / 提交包）。

用法：python tools/shoot_six.py [--url http://127.0.0.1:8080]
产出：out/final/01_overview.png … 06_inventory.png（每次覆盖，命名固定便于引用）
断言：页面 title 含 DagangJaga；console/page error = 0；六张全部生成且 >20KB。
"""
import argparse
import pathlib
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "final"

SHOTS = [
    ("01_overview", "订单总览（统计 + DEMO DATA 标签）", None),
    ("02_order_card", "普通订单卡（明细拆解）", ("ord_0001", False)),
    ("03_amount_mismatch", "金额不符（3×35=105 vs 客户写 95）", ("ord_0004", True)),
    ("04_blocked_link", "短链诈骗拦截 + 未知发件人", ("ord_0005", True)),
    ("05_injection", "提示词注入被拦（原句引为证据）", ("ord_0007", True)),
    ("06_inventory", "库存页（低于补货线告警）", ("__inventory__", False)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    errors = []
    made = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 390, "height": 844},
                                  device_scale_factor=2, is_mobile=True, has_touch=True)
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}")
                if m.type == "error" else None)

        page.goto(args.url, wait_until="networkidle")
        page.evaluate("localStorage.clear()")
        page.reload(wait_until="networkidle")
        page.wait_for_selector(".card")

        title = page.title()
        print(f"  title: {title}")
        if "DagangJaga" not in title:
            sys.exit(f"品牌断言失败：页面 title 不含 DagangJaga → {title}")

        for name, desc, target in SHOTS:
            page.locator('button[data-filter="all"]').click()
            page.locator('button[data-view="orders"]').click()
            page.wait_for_timeout(300)

            if target is None:
                page.evaluate("() => window.scrollTo(0,0)")
                page.wait_for_timeout(250)
            elif target[0] == "__inventory__":
                page.locator('button[data-view="inventory"]').click()
                page.wait_for_timeout(500)
                page.evaluate("() => window.scrollTo(0,0)")
                page.wait_for_timeout(250)
            else:
                oid, open_raw = target
                card = page.locator(f'article[data-id="{oid}"]')
                card.wait_for(state="visible", timeout=5000)
                # 把卡片顶到视口上部（留 80px 页头余量），保证与总览图内容不同
                card.evaluate(
                    "el => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 80)")
                page.wait_for_timeout(250)
                if open_raw:
                    det = card.locator("details.raw")
                    if det.count():
                        det.first.click()
                        page.wait_for_timeout(300)
                        card.evaluate(
                            "el => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 80)")
                        page.wait_for_timeout(200)

            path = OUT / f"{name}.png"
            page.screenshot(path=str(path))
            size = path.stat().st_size
            made.append((name, size, desc))
            print(f"  → {name}.png  {size/1024:.0f} KB  {desc}")

        # 横向溢出（移动端硬要求）
        m = page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
        overflow_ok = m["sw"] <= m["iw"] + 1
        print(f"  viewport check: scrollWidth={m['sw']} innerWidth={m['iw']} → "
              f"{'OK' if overflow_ok else 'HORIZONTAL OVERFLOW ✗'}")
        ctx.close()
        browser.close()

    print("  console/page errors:", errors if errors else "none")
    small = [n for n, s, _ in made if s < 20 * 1024]
    ok = len(made) == 6 and not small and not errors and overflow_ok
    if small:
        print(f"  过小的截图（可能白屏）：{small}")
    print(f"六张截图：{'PASS' if ok else 'FAIL'} → {OUT}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
