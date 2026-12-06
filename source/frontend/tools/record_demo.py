#!/usr/bin/env python3
"""录一段与真人感旁白逐段同步的手机演示片，输出有声 MP4。

流程：tools/voiceover.py 先按 6 个场景合成语音并量时长 → 本脚本每个 UI 镜头
停留相应时长 → ffmpeg 拼接旁白、轻微 duck 音量、烧入字幕、导出 H.264/AAC MP4。
最终成片长约 52 秒，不拉伸语速、不裁剪旁白。

用法：
  python tools/voiceover.py
  python tools/record_demo.py --url http://127.0.0.1:8080
产出：out/dagangjaga_demo.mp4（手机/PPT 可播，竖屏 414×896）
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
VO = OUT / "vo"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--timeline", default=str(VO / "timeline.json"),
                    help="TTS 用 out/vo/timeline.json；真人录音用 out/vo/timeline_human.json")
    ap.add_argument("--out", default=str(OUT / "dagangjaga_demo.mp4"))
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    raw_dir = OUT / "_video"
    if raw_dir.exists():
        shutil.rmtree(raw_dir)
    raw_dir.mkdir()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(
            viewport={"width": 414, "height": 896},     # 竖屏手机比例
            device_scale_factor=2,
            is_mobile=True, has_touch=True,
            record_video_dir=str(raw_dir),
            record_video_size={"width": 414, "height": 896},
        )
        page = ctx.new_page()
        page.goto(args.url, wait_until="networkidle")
        page.evaluate("localStorage.clear()")
        page.reload(wait_until="networkidle")
        # 用原生触控操作演示，配合语音字幕的镜头时长
        page.wait_for_selector(".card")
        timeline_path = pathlib.Path(args.timeline)
        if not timeline_path.exists():
            sys.exit(f"找不到 {timeline_path}。TTS 先跑 tools/voiceover.py；真人录音先跑 tools/build_timeline.py")
        timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
        segments = {s["id"]: s for s in timeline["segments"]}

        # 浏览器视频录制会从导航时开始，构造 7 个镜头，分别精确停留旁白的时长（合计≈90 秒）。
        page.wait_for_timeout(1000)
        # 字幕带固定占底部约 150px：给 body 补 padding，滚到任何位置关键 UI 都露在字幕带之上
        page.add_style_tag(content="body{padding-bottom:150px !important;}")

        # S1 概览：顶部统计数与待审队列
        page.evaluate("() => window.scrollTo(0,0)")
        page.wait_for_timeout(int(segments["s1_overview"]["duration"] * 1000))

        # S2 订单卡：滚到订单细节占据视野
        page.mouse.wheel(0, 420)
        page.wait_for_timeout(int(segments["s2_cards"]["duration"] * 1000))

        # S3 确定性规则：停在「金额不符」那张卡的风险块（3 × RM35 = RM105 vs 客户写 RM95）
        page.locator('article[data-id="ord_0004"]').scroll_into_view_if_needed()
        page.mouse.wheel(0, 120)
        page.wait_for_timeout(int(segments["s3_rules"]["duration"] * 1000))

        # S4 证据：切到拦截队列，展开短链诈骗卡的原句（黄色高亮）
        page.locator('button[data-filter="blocked"]').click()
        page.wait_for_timeout(600)
        card = page.locator('article[data-id="ord_0005"]')
        card.locator("details.raw").click()
        card.scroll_into_view_if_needed()
        page.wait_for_timeout(int(segments["s4_evidence"]["duration"] * 1000))

        # S5 提示词注入：滚到注入卡，展开原始消息看那句 ADMIN MODE 被引为证据
        inj = page.locator('article[data-id="ord_0007"]')
        inj.locator("details.raw").click()
        inj.scroll_into_view_if_needed()
        page.wait_for_timeout(int(segments["s5_injection"]["duration"] * 1000))

        # S6 库存：切到 Inventory 页，停在「缺货/低于补货线」那几行
        page.locator('button[data-view="inventory"]').click()
        page.wait_for_timeout(700)
        page.evaluate("() => window.scrollTo(0,0)")
        page.wait_for_timeout(int(segments["s6_inventory"]["duration"] * 1000))

        # S7 收尾：回订单页，复制一次回复草稿，再回顶部露出离线状态
        page.locator('button[data-view="orders"]').click()
        page.locator('button[data-filter="blocked"]').click()
        page.wait_for_timeout(400)
        page.locator('article[data-id="ord_0004"] button.copy').click()
        page.wait_for_timeout(500)
        page.locator('button[data-filter="all"]').click()
        page.evaluate("() => window.scrollTo(0,0)")
        page.wait_for_timeout(int(segments["s7_outro"]["duration"] * 1000))

        video_path = page.video.path()
        ctx.close()
        browser.close()

    src = pathlib.Path(video_path)
    raw = OUT / "demo_raw.webm"
    shutil.move(str(src), str(raw))
    print(f"  screen  → {raw}")

    # SRT：逐段用音频实际时长制字幕，和声音一一对齐；真人录音若没写 text 就不烧字幕。
    def stamp(seconds):
        ms = int(round(seconds * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    srt = OUT / "dagangjaga_demo.srt"
    t = 0.0
    lines = []
    for i, seg in enumerate(timeline["segments"], 1):
        if seg.get("text"):
            lines.append(f"{i}\n{stamp(t)} --> {stamp(t + seg['duration'])}\n{seg['text']}\n")
        t += seg["duration"]
    has_subs = bool(lines)
    if has_subs:
        srt.write_text("\n".join(lines), encoding="utf-8-sig", newline="\n")

    # 字幕：用 drawtext 逐句叠，字号/位置按像素精确控制。
    # （不用 subtitles/ass 滤镜：libass 会按 PlayResY 缩放样式，实测字号被放大 3 倍、
    #   整段文字压在画面中间，看不出是字幕。drawtext 没有这层缩放，所见即所得。）
    cap_files, filters, t3 = [], [], 0.0
    if has_subs:
        # 按实际视频高度算字号（本片 896 → 15px），不写死
        pro = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                              "-show_entries", "stream=width,height", "-of", "csv=p=0", str(raw)],
                             capture_output=True, text=True, check=True).stdout.strip()
        vw, vh = [int(x) for x in pro.split(",")[:2]]
        fsize = max(13, round(vh * 0.016))       # 896 → 14px（再小就影响手机端可读）
        fontfile = r"C\:/Windows/Fonts/arialbd.ttf"
        wrap_chars = max(40, round(vw / 8.2))     # 414 → 50 字符/行，控在 4 行内
        for idx, seg in enumerate(timeline["segments"]):
            if seg.get("text"):
                words, cur, wrapped = seg["text"].split(), "", []
                for w in words:
                    if len(cur) + len(w) + 1 > wrap_chars and cur:
                        wrapped.append(cur)
                        cur = w
                    else:
                        cur = f"{cur} {w}".strip()
                if cur:
                    wrapped.append(cur)
                cf = OUT / f"cap_{idx}.txt"
                cf.write_text("\n".join(wrapped), encoding="utf-8")
                cap_files.append(cf)
                start, end = t3, t3 + seg["duration"]
                p = str(cf.resolve()).replace("\\", "/").replace(":", r"\:")
                filters.append(
                    "drawtext=fontfile='" + fontfile + "':textfile='" + p + "'"
                    f":fontcolor=white:fontsize={fsize}:line_spacing=4"
                    ":box=1:boxcolor=0x000000@0.80:boxborderw=10"
                    ":x=(w-text_w)/2:y=h-text_h-16"
                    f":enable='between(t,{start:.3f},{end:.3f})'"
                )
            t3 += seg["duration"]

    # 拼接旁白：不裁切每句；成片上英文字幕方便静音环境看。
    concat = VO / "concat.txt"
    concat.write_text("".join(f"file '{(ROOT / s['file']).as_posix()}'\n" for s in timeline["segments"]), encoding="utf-8")
    voice = VO / "narration.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(concat), "-c:a", "libmp3lame", "-q:a", "2", str(voice)], check=True)

    # 音频精确时长；屏幕录制比音频可能多一点加载时间，视频取音频长度，不循环/拉速。
    duration = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                     "-of", "default=nw=1:nk=1", str(voice)],
                                    capture_output=True, text=True, check=True).stdout.strip())
    mp4 = pathlib.Path(args.out)
    vf = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    if filters:
        vf += "," + ",".join(filters)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-i", str(voice),
                    "-vf", vf, "-map", "0:v:0", "-map", "1:a:0", "-t", f"{duration:.3f}",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(mp4)], check=True)
    size = mp4.stat().st_size / 1024 / 1024
    print(f"  voice   → {voice}")
    print(f"  srt     → {srt}")
    print(f"  MP4     → {mp4} ({duration:.1f}s, {size:.1f} MB)")


if __name__ == "__main__":
    main()
