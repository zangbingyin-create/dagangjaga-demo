"""Pre-submit secret scan. Run from the repo root: python scan_secrets.py

Exits with code 1 if anything that looks like a key is found, or if a .env
file is tracked by git. Values are masked in the output.
"""
import os
import re
import subprocess
import sys

SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build", ".vercel"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".mov", ".pdf", ".zip", ".ico", ".woff", ".woff2"}
PATTERNS = [
    ("OpenAI/DeepSeek-style key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("Hard-coded secret", re.compile(r"(?i)\b(api[_-]?key|secret|token|password)\b\s*[:=]\s*['\"][^'\"\s]{12,}['\"]")),
]


def mask(s: str) -> str:
    return s[:6] + "…" + s[-2:] if len(s) > 10 else "…"


def main() -> int:
    found = 0
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            path = os.path.join(root, name)
            if os.path.splitext(name)[1].lower() in SKIP_EXT or name == os.path.basename(__file__):
                continue
            try:
                with open(path, encoding="utf-8", errors="ignore") as fh:
                    for n, line in enumerate(fh, 1):
                        for label, rx in PATTERNS:
                            m = rx.search(line)
                            if m:
                                found += 1
                                print(f"[{label}] {path}:{n}  {mask(m.group(0))}")
            except OSError:
                pass
    try:
        tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=False).stdout.split()
        for t in tracked:
            if os.path.basename(t).startswith(".env") and not t.endswith(".example"):
                found += 1
                print(f"[Tracked env file] {t}  → git rm --cached {t} and add it to .gitignore")
    except FileNotFoundError:
        print("(git not found: skipped the tracked-file check)")
    print("OK: no secrets found" if not found else f"\n{found} problem(s) found. Fix before submitting.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
