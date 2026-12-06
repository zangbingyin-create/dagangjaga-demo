#!/usr/bin/env python3
"""生成演示用二维码（PNG，打印/投屏都能扫）。

用法：
  python tools/make_qr.py "https://xxx.trycloudflare.com" -o out/demo_qr.png
  python tools/make_qr.py "http://192.168.1.20:8080" -o out/lan_qr.png --label "同 WiFi 手机扫码"
"""
import argparse
import pathlib
import sys

try:
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M
except ImportError:
    sys.exit("需要 qrcode：pip install qrcode pillow")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("-o", "--out", default="out/demo_qr.png")
    ap.add_argument("--label", default="")
    ap.add_argument("--box", type=int, default=12, help="像素/模块，投影用 12-16")
    args = ap.parse_args()

    qr = qrcode.QRCode(version=None, error_correction=ERROR_CORRECT_M, box_size=args.box, border=3)
    qr.add_data(args.url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#111827", back_color="white").convert("RGB")

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    print(f"QR -> {out.resolve()}")
    print(f"URL -> {args.url}")
    if args.label:
        print(f"label -> {args.label}")
    # 终端里也打一份，方便直接在 CLI 里扫
    try:
        qr.print_ascii(invert=True)
    except Exception:
        pass


if __name__ == "__main__":
    main()
