#!/usr/bin/env python3
"""生成 dagangjaga 完整交付包（含成品视频 / 六图 / 字幕 / 二维码）。

用法：python tools/make_delivery_package.py [--out <zip路径>]

原则：
1. 只打交付面；.env / .git / __pycache__ / bin(cloudflared 54MB) / out/site(Pages 副本) 不进包
2. 每个文件写 sha256 进 交付清单.txt
3. 打完必须自证：testzip 通过、字节数一致、视频能被 ffprobe 真正解析（防"残件"）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path.home() / "Desktop" / "DagangJaga_交付包_20261206.zip"
TOP = "DagangJaga_交付包_20261206"

# 前端源码与文档（保持原相对路径，README 里的命令照旧可用）
SOURCE_ITEMS = [
    "index.html",
    "server.py",
    "README.md",
    "PACKAGE_README.md",
    "HANDOFF_to_DeveloperA.md",
    "start_demo.py",
    "start_demo.cmd",
    "start_live_demo.py",
    "start_live_demo.cmd",
    "check_live.cmd",
    "assets",
    "data",
    "docs",
    "tools",
]

# 成品材料：源文件 → 包内名字
MATERIALS = {
    "out/dagangjaga_demo_90s.mp4": "dagangjaga_demo_90s.mp4",
    "out/dagangjaga_demo.srt": "dagangjaga_demo.srt",
    "out/demo_qr.png": "demo_qr.png",
    "out/final/01_overview.png": "01_overview.png",
    "out/final/02_order_card.png": "02_order_card.png",
    "out/final/03_amount_mismatch.png": "03_amount_mismatch.png",
    "out/final/04_blocked_link.png": "04_blocked_link.png",
    "out/final/05_injection.png": "05_injection.png",
    "out/final/06_inventory.png": "06_inventory.png",
}

EXCLUDE_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", ".venv-tts", "bin", "out"}
EXCLUDE_SUFFIX = {".pyc", ".pyo", ".log", ".zip", ".env"}

BRIEF = """DagangJaga 交付包 · 2026-12-06
================================

先看：01_前端演示站/PACKAGE_README.md（怎么跑、接口、本轮改了什么）

最快三种打开方式
1) 手机 / 任何电脑（只需联网）   https://zangbingyin-create.github.io/dagangjaga-demo/
2) 本机看真实模型抽取           双击 01_前端演示站/tools/start_live_demo.cmd
                                 打开 http://127.0.0.1:8080/ → 设置 → Live API → http://127.0.0.1:8000
                                 （需本机已有 A 的后端目录并在其 .env 配好 DEEPSEEK_API_KEY）
3) 完全断网                     双击 01_前端演示站/index.html

包内容
  01_前端演示站/   零依赖前端源码 + README + 文档（评分对照、A×C 整合评估、给 A 的契约）
  02_成品材料/     演示视频 79.52 秒（414×896，H.264+AAC）、英文字幕、六张截图、评委二维码
  交付清单.txt     每个文件的 sha256 与字节数

数据全部为合成演示数据；付款账号是 "DEMO account — not for payment" 占位符。
本包不含 .env / API key / 凭据 / 真实客户信息。

还没完成的
  · 后端公网部署：Pages 只有静态前端，评委手机点不到真实模型
  · A 最终后端版 + C 网络安全引擎 + 45 条评测数据集，收到后并入做最终整合

打包时间：{ts}
文件数：{count}　总字节：{size:,}
"""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def collect() -> list[tuple[Path, str]]:
    """返回 (源文件, 包内相对路径)。"""
    picked: list[tuple[Path, str]] = []
    for item in SOURCE_ITEMS:
        p = ROOT / item
        if not p.exists():
            raise SystemExit(f"缺少交付面文件：{p}")
        files = [p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file())
        for f in files:
            rel = f.relative_to(ROOT)
            if any(part in EXCLUDE_DIRS for part in rel.parts):
                continue
            if f.suffix.lower() in EXCLUDE_SUFFIX or f.name == ".env":
                continue
            picked.append((f, f"01_前端演示站/{rel.as_posix()}"))
    for src, name in MATERIALS.items():
        p = ROOT / src
        if not p.exists():
            raise SystemExit(f"缺少成品材料：{p}")
        picked.append((p, f"02_成品材料/{name}"))
    return picked


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    picked = collect()
    total = sum(f.stat().st_size for f, _ in picked)

    brief = BRIEF.format(ts=datetime.now().strftime("%Y-%m-%d %H:%M"), count=len(picked) + 2, size=total)
    # manifest 在写包前先算好，避免"边写边算"导致清单与内容不一致
    rows = [(arc, f.stat().st_size, sha256(f)) for f, arc in picked]

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=8) as z:
        z.writestr(f"{TOP}/00_先看这个.txt", brief)
        lines = ["包内路径\t字节\tsha256"]
        lines += [f"{arc}\t{size}\t{digest}" for arc, size, digest in rows]
        z.writestr(f"{TOP}/交付清单.txt", "\n".join(lines) + "\n")
        for f, arc in picked:
            z.write(f, arcname=f"{TOP}/{arc}")

    # ── 自证 1：zip 完整性与条目数 ───────────────────────────
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        bad = z.testzip()
        assert bad is None, f"zip 损坏：{bad}"
        assert len(names) == len(set(names)), "zip 内有重名条目"
        assert len(names) == len(rows) + 2, f"条目数不符：{len(names)} vs {len(rows)+2}"
        # ── 自证 2：逐条字节数、sha256 与清单一致 ───────────
        for arc, size, digest in rows:
            info = z.getinfo(f"{TOP}/{arc}")
            assert info.file_size == size, f"字节数不符：{arc}"
            with z.open(info) as fh:
                h = hashlib.sha256(fh.read()).hexdigest()
            assert h == digest, f"哈希不符：{arc}"

    # ── 自证 3：视频能被消费者真正解析（不是残件） ────────
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(out) as z:
            data = z.read(f"{TOP}/02_成品材料/dagangjaga_demo_90s.mp4")
        vid = Path(td) / "check.mp4"
        vid.write_bytes(data)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration,size",
             "-show_entries", "stream=codec_name,width,height", "-of", "json", str(vid)],
            capture_output=True, text=True, timeout=120,
        )
        if probe.returncode != 0:
            raise SystemExit(f"包内视频无法解析：{probe.stderr[:300]}")
        meta = json.loads(probe.stdout)
        duration = float(meta["format"]["duration"])
        assert duration > 70, f"视频时长异常：{duration}"

    print(f"ZIP      : {out}")
    print(f"大小     : {out.stat().st_size:,} B  ({out.stat().st_size/1024/1024:.2f} MB)")
    print(f"条目     : {len(rows)+2}（含 00_先看这个.txt / 交付清单.txt）")
    print(f"原始总字节: {total:,}")
    print(f"视频自证 : {duration:.2f}s, " + ", ".join(
        f"{s.get('width')}x{s.get('height')}/{s.get('codec_name')}" for s in meta["streams"]))
    print("自证     : testzip OK / 条目唯一 / 逐条 sha256 一致 / 视频可解析")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
