#!/usr/bin/env python3
"""把 ElevenLabs API key 存进保险库（不回显、不进 shell 历史）。

用法：
  python tools/set_eleven_key.py
    → 提示粘贴 key（输入时不显示），写入 scripts/api_credentials.json 的 ELEVENLABS_API_KEY

为什么单独做个脚本：
  直接用命令行传 key 会留在 shell 历史和进程列表里；这个脚本用 getpass，
  只落进保险库文件（ACL 由系统保护），符合「凭据只入 vault」的规矩。
"""
import json
import pathlib
import sys
from getpass import getpass

VAULT = pathlib.Path(r"C:\Users\Administrator\Documents\Codex\2026-06-17\new-chat\work\hermes\scripts\api_credentials.json")


def main():
    if not VAULT.exists():
        sys.exit(f"找不到保险库：{VAULT}")
    key = getpass("粘贴 ElevenLabs API key（不回显，直接回车结束）: ").strip()
    if not key:
        sys.exit("没输入，取消")
    if len(key) < 20:
        sys.exit(f"看着不像 key（长度 {len(key)}），取消")

    d = json.loads(VAULT.read_text(encoding="utf-8"))
    existed = "ELEVENLABS_API_KEY" in d
    d["ELEVENLABS_API_KEY"] = key
    # 先写临时文件再替换，避免写一半把整库搞坏
    tmp = VAULT.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(VAULT)

    print(f"✅ 已{'更新' if existed else '写入'} ELEVENLABS_API_KEY（长度 {len(key)}，值不显示）")
    print("   现在跑：python tools/voiceover_eleven.py --list")


if __name__ == "__main__":
    main()
