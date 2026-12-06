#!/usr/bin/env python3
"""把「真人录音」接进出片流程：量时长 → 生成 timeline → 重录屏幕对齐 → 导出 MP4。

为什么需要它：
  TTS 是机器算出来的时长，真人念同一句话会长短不一。硬把真人音频贴到固定节奏的
  画面上，口型和画面就对不上。所以流程是「先有音频 → 再按音频真实时长录屏」。

用法（真人录音放 out/vo/human/，文件名固定 s1..s6）：
  python tools/build_timeline.py --dir out/vo/human
  python tools/record_demo.py --timeline out/vo/timeline_human.json

支持 wav/mp3/m4a；会自动重采样成 48k 单声道，避免不同设备录音拼接时爆音。
"""
import argparse
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
VO = ROOT / "out" / "vo"

ORDER = ["s1_overview", "s2_cards", "s3_rules", "s4_evidence", "s5_reply", "s6_outro"]
LABELS = {
    "s1_overview": "开场：群里订单很乱，容易漏",
    "s2_cards": "订单卡：品名/数量/总额/地址 + 置信度",
    "s3_rules": "确定性规则：同一套规则，结论可解释",
    "s4_evidence": "证据：短链被抓，原句高亮",
    "s5_reply": "草稿：按客户语言一键复制",
    "s6_outro": "收尾：断网也能演 + 品牌句",
}
EXTS = {".wav", ".mp3", ".m4a", ".flac", ".ogg"}


def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip()), 3)
    except ValueError:
        return None


def normalize(src, dst):
    """统一成 48k / 单声道 / mp3，避免设备差异导致拼接爆音或时长漂移。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
                    "-ar", "48000", "-ac", "1", "-c:a", "libmp3lame", "-q:a", "2", str(dst)],
                   check=True)
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(VO / "human"))
    ap.add_argument("--out", default=str(VO / "timeline_human.json"))
    ap.add_argument("--voice", default="human (real recording)")
    args = ap.parse_args()

    src_dir = pathlib.Path(args.dir)
    if not src_dir.exists():
        sys.exit(f"找不到录音目录：{src_dir}\n请把 6 段录音按 s1_overview / s2_cards / ... 命名放进去（见 out/vo/SCRIPT_for_human.md）")

    found = {}
    for f in src_dir.iterdir():
        if f.suffix.lower() in EXTS:
            found[f.stem.lower()] = f

    missing = [k for k in ORDER if k not in found]
    if missing:
        sys.exit("缺少这几段录音：" + ", ".join(missing) + f"\n（目录：{src_dir}）")

    norm_dir = VO / "human_norm"
    segs, total = [], 0.0
    for key in ORDER:
        p = normalize(found[key], norm_dir / f"{key}.mp3")
        d = dur(p)
        if not d:
            sys.exit(f"{p} 读不出时长，文件可能损坏")
        segs.append({
            "id": key,
            "file": f"out/vo/human_norm/{key}.mp3",
            "duration": d,
            "text": "",                     # 真人录音不需要字幕时留空
            "label": LABELS[key],
        })
        total += d
        print(f"  {key:14s} {d:6.2f}s  ({LABELS[key]})")

    timeline = {"voice": args.voice, "total_duration": round(total, 3), "segments": segs}
    out = pathlib.Path(args.out)
    out.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  合计 {total:.2f}s → {out}")
    print(f"  下一步：python tools/record_demo.py --timeline {out}")


if __name__ == "__main__":
    main()
