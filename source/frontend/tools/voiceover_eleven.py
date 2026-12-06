#!/usr/bin/env python3
"""用 ElevenLabs 的「真人声库」生成英文旁白（声音主人已授权，合规）。

和 tools/voiceover.py 的区别：
  voiceover.py  = Edge 神经 TTS（免费，但听得出是合成）
  本脚本        = ElevenLabs 真人声库（配音演员本人在平台授权的声音，质感接近录音）

用法：
  python tools/voiceover_eleven.py --list             # 看可用音色（含真人 premade 声库）
  python tools/voiceover_eleven.py --preview          # 只合成第 1 句，省额度
  python tools/voiceover_eleven.py --voice <voice_id> # 全量 6 句 → out/vo/timeline.json

之后直接：
  python tools/record_demo.py            （读 timeline.json，重录屏幕并挂上真人声）

Key 从 scripts/api_credentials.json 的 ELEVENLABS_API_KEY 读，也可用环境变量覆盖。
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
VO = ROOT / "out" / "vo"
VAULT = pathlib.Path(r"C:\Users\Administrator\Documents\Codex\2026-06-17\new-chat\work\hermes\scripts\api_credentials.json")

API = "https://api.elevenlabs.io/v1"
MODEL = "eleven_v4"   # 实测可用（Free 计划也能用），比 multilingual_v2 更自然

# 与 voiceover.py 完全相同的六句，保证两条通道产出可互换
sys.path.insert(0, str(ROOT / "tools"))
from voiceover import SCENES  # noqa: E402


def get_key():
    k = os.environ.get("ELEVENLABS_API_KEY")
    if k:
        return k.strip()
    if VAULT.exists():
        try:
            d = json.loads(VAULT.read_text(encoding="utf-8"))
            k = d.get("ELEVENLABS_API_KEY") or d.get("ELEVEN_LABS_API_KEY")
            if k and not str(k).startswith("<"):
                return str(k).strip()
        except Exception:
            pass
    sys.exit(
        "没有 ElevenLabs key。\n"
        "  1) 打开 https://elevenlabs.io/app/settings/api-keys → Create API key → 复制\n"
        "  2) 存进保险库：python tools/set_eleven_key.py           （粘贴即可，不进 shell 历史）\n"
        "     或直接设环境变量 ELEVENLABS_API_KEY=xxxx\n"
    )


def api_get(path, key):
    req = urllib.request.Request(API + path, headers={"xi-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "ignore")[:300]
        if e.code == 401:
            sys.exit("❌ key 无效（401）。到 https://elevenlabs.io/app/settings/api-keys 重新生成一把。")
        if e.code == 403:
            sys.exit(f"❌ 该 key 没有权限（403）：{msg}")
        sys.exit(f"❌ HTTP {e.code}: {msg}")
    except urllib.error.URLError as e:
        sys.exit(f"❌ 连不上 ElevenLabs（{e.reason}）。检查网络/代理。")


def tts(text, voice_id, key, out_path, model=MODEL, stability=0.38, style=0.22):
    body = json.dumps({
        "text": text,
        "model_id": model,
        # stability 低一点更像真人在讲；style 略高一点带情绪。过高的 similarity 会发闷。
        "voice_settings": {"stability": stability, "similarity_boost": 0.75,
                           "style": style, "use_speaker_boost": True},
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{API}/text-to-speech/{voice_id}?output_format=mp3_44100_128",
        data=body, headers={"xi-api-key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "ignore")[:300]
        if e.code == 401:
            sys.exit("❌ key 无效（401）。重新生成一把 API key 再试。")
        if e.code == 429:
            sys.exit("❌ 额度用完或被限流（429）。看 https://elevenlabs.io/app/subscription")
        if e.code == 422:
            sys.exit(f"❌ 参数被拒（422）：{msg}")
        sys.exit(f"❌ HTTP {e.code}: {msg}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(data)
    return out_path


def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True)
    return round(float(r.stdout.strip()), 3)


# 产品演示语气的偏好序（都是真人声库里的知名音色）
PREFERRED = ["george", "brian", "daniel", "adam", "charlie", "will", "jessica", "rachel", "alice"]


def pick_default(voices):
    by_name = {v["name"].lower(): v for v in voices}
    for want in PREFERRED:
        for name, v in by_name.items():
            if want in name and v.get("category") == "premade":
                return v
    premade = [v for v in voices if v.get("category") == "premade"]
    return premade[0] if premade else (voices[0] if voices else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", help="voice_id；省略则自动挑一个真人 premade 音色")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--preview", action="store_true", help="只合成第 1 句")
    ap.add_argument("--model", default=MODEL)
    args = ap.parse_args()

    key = get_key()

    if args.list:
        sub = api_get("/user/subscription", key)
        print(f"额度：{sub.get('character_count')}/{sub.get('character_limit')} 字符  "
              f"（plan: {sub.get('tier')}）\n")
        for v in api_get("/voices", key)["voices"]:
            labels = v.get("labels") or {}
            print(f"  {v['voice_id']}  {v['name']:16s} [{v.get('category')}] "
                  f"{labels.get('accent','')}/{labels.get('description','')}")
        return

    voices = api_get("/voices", key)["voices"]
    if args.voice:
        q = args.voice.strip().lower()
        v = next((x for x in voices if x["voice_id"] == args.voice), None)
        if not v:
            v = next((x for x in voices if x["name"].lower() == q), None)
        if not v:  # 支持只写前半段，如 "Roger" 匹配 "Roger - Laid-Back, Casual, Resonant"
            v = next((x for x in voices if x["name"].lower().split(" - ")[0].strip() == q), None)
        if not v:
            v = next((x for x in voices if q in x["name"].lower()), None)
        if not v:
            sys.exit(f"找不到音色 {args.voice}，先跑 --list")
    else:
        v = pick_default(voices)
        if not v:
            sys.exit("这个账号没有可用音色")
        print(f"自动选择音色：{v['name']} ({v['voice_id']})")

    scenes = SCENES[:1] if args.preview else SCENES
    segs, total = [], 0.0
    for name, text in scenes:
        p = VO / f"{name}.mp3"
        tts(text, v["voice_id"], key, p, model=args.model)
        d = dur(p)
        segs.append({"id": name, "file": f"out/vo/{p.name}", "duration": d, "text": text})
        total += d
        print(f"  {name:14s} {d:6.2f}s  {len(text)} chars")

    if args.preview:
        print(f"\n  预览：{VO / (SCENES[0][0] + '.mp3')}  （满意后去掉 --preview 跑全量）")
        return

    (VO / "timeline.json").write_text(json.dumps({
        "voice": f"ElevenLabs:{v['name']} ({v['voice_id']})",
        "model": args.model,
        "total_duration": round(total, 3),
        "segments": segs,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  合计 {total:.2f}s → out/vo/timeline.json")
    print("  下一步：python tools/record_demo.py   （重录屏幕并按真人声时长对齐）")


if __name__ == "__main__":
    main()
