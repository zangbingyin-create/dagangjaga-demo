#!/usr/bin/env python3
"""品牌残留检查：确认旧品牌名在交付物里 0 命中（评审项）。

用法：python tools/check_brand.py [--all]
  默认只扫交付面（index.html / assets / data / docs / README / server.py / out/site）。
  --all 连 out/_archive 一起扫（过程文件允许保留旧名，不交付）。
退出码：0 = 干净；1 = 有残留（逐条打印 文件:行号）。
"""
import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
# 旧品牌名用拼接构造，避免本脚本自身成为残留命中
OLD_BRAND = "Order" + "Pilot"

DELIVERABLE = [
    "index.html", "README.md", "server.py",
    "assets", "data", "docs", "out/site",
]
SKIP_DIRS = {"__pycache__", ".git", ".venv-tts", "_archive"}


def scan(paths, include_archive):
    hits = []
    for p in paths:
        p = ROOT / p
        files = [p] if p.is_file() else sorted(p.rglob("*"))
        for f in files:
            if not f.is_file():
                continue
            if not include_archive and "_archive" in f.parts:
                continue
            skip = (SKIP_DIRS - {"_archive"}) if include_archive else SKIP_DIRS
            if any(part in skip for part in f.parts):
                continue
            if f.suffix.lower() in {".png", ".jpg", ".mp4", ".webm", ".mp3", ".zip", ".exe"}:
                continue
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if OLD_BRAND.lower() in line.lower():
                    hits.append((f.relative_to(ROOT).as_posix(), i, line.strip()[:120]))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="连 out/_archive 一起扫")
    args = ap.parse_args()

    paths = list(DELIVERABLE) + (["out"] if args.all else [])
    hits = scan(paths, include_archive=args.all)
    if not hits:
        print(f"品牌检查：旧品牌名 0 处命中（扫描面={len(DELIVERABLE)} 项"
              f"{'，含 _archive' if args.all else '，不含 _archive'}）")
        return 0
    print(f"品牌检查：发现 {len(hits)} 处残留 ✗")
    for path, line_no, line in hits:
        print(f"  {path}:{line_no}  {line}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
