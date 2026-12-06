#!/usr/bin/env python3
"""真机尺寸截图 + 溢出检查（验收用，不进交付主链路）。

用法：python tools/shoot.py [--url http://127.0.0.1:8080]
产出：out/mobile_top.png（390×844 首屏）、out/mobile_full.png（整页）、
     out/mobile_raw.png（展开原始消息，验证证据高亮）、out/desktop.png
并断言：横向不溢出（scrollWidth <= innerWidth + 1）。
"""
import argparse
import pathlib
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out"


def check_overflow(page, label):
    m = page.evaluate("""() => ({
        sw: document.documentElement.scrollWidth,
        iw: window.innerWidth,
        cards: document.querySelectorAll('.card').length,
        marks: document.querySelectorAll('mark').length
    })""")
    ok = m["sw"] <= m["iw"] + 1
    print(f"  {label}: scrollWidth={m['sw']} innerWidth={m['iw']} cards={m['cards']} "
          f"highlighted={m['marks']} → {'OK' if ok else 'HORIZONTAL OVERFLOW ✗'}")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:
            sys.exit(f"chromium 未安装？跑 playwright install chromium\n{e}")

        # ── mobile 390×844 (iPhone 14 逻辑分辨率) ──
        ctx = browser.new_context(viewport={"width": 390, "height": 844},
                                  device_scale_factor=2, is_mobile=True, has_touch=True)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append("console." + m.type + ": " + m.text)
                if m.type == "error" else None)

        page.goto(args.url, wait_until="networkidle")
        page.evaluate("localStorage.clear()")
        page.reload(wait_until="networkidle")
        page.wait_for_selector(".card")

        ok1 = check_overflow(page, "mobile 390")
        page.screenshot(path=str(OUT / "mobile_top.png"))
        page.screenshot(path=str(OUT / "mobile_full.png"), full_page=True)

        # 展开第一张卡的原始消息 → 验证证据高亮
        page.locator("details.raw").first.click()
        page.wait_for_timeout(250)
        ok2 = check_overflow(page, "mobile 390 (raw open)")
        page.screenshot(path=str(OUT / "mobile_raw.png"))

        # 设置面板
        page.click("#settingsBtn")
        page.wait_for_timeout(250)
        page.screenshot(path=str(OUT / "mobile_sheet.png"))
        page.click("#cancelBtn")
        ctx.close()

        # ── desktop 1440×900 ──
        ctx2 = browser.new_context(viewport={"width": 1440, "height": 900})
        page2 = ctx2.new_page()
        page2.goto(args.url, wait_until="networkidle")
        page2.evaluate("localStorage.clear()")
        page2.reload(wait_until="networkidle")
        page2.wait_for_selector(".card")
        ok3 = check_overflow(page2, "desktop 1440")
        page2.screenshot(path=str(OUT / "desktop.png"), full_page=False)
        ctx2.close()
        browser.close()

    print("  console/page errors:", errors if errors else "none")
    print("  screenshots →", OUT)
    sys.exit(0 if (ok1 and ok2 and ok3 and not errors) else 1)


if __name__ == "__main__":
    main()
