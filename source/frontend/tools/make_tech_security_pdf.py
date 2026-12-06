#!/usr/bin/env python3
"""重建 Technical & Security Summary（2026-12-06 版）。

原版是对更早快照写的，里面有四条已失效的结论（"没有粘贴输入框"、"录屏 44.59s 带旧品牌和真实账号、不要提交"、
"只有三张截图"），直接交上去等于自伤。本脚本按实测事实重写，保留原有章节结构与已知局限。

用法：python tools/make_tech_security_pdf.py --out <pdf路径>
"""
from __future__ import annotations

import argparse
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (HRFlowable, ListFlowable, ListItem, Paragraph,
                                SimpleDocTemplate, Spacer)

NAVY = colors.HexColor("#1B2559")
ACCENT = colors.HexColor("#5B21B6")
GREY = colors.HexColor("#4B5563")

H1 = ParagraphStyle("H1", fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=NAVY, spaceAfter=2)
SUB = ParagraphStyle("SUB", fontName="Helvetica", fontSize=9, leading=13, textColor=GREY)
H2 = ParagraphStyle("H2", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=NAVY, spaceBefore=10, spaceAfter=4)
BODY = ParagraphStyle("BODY", fontName="Helvetica", fontSize=9, leading=13, textColor=colors.black, alignment=TA_LEFT)

TEAM = "Team INTI  |  Bhone Htut Kyaw · Htoo Aung Win · Zang Bing Yin · Wang Wen Qian"

SECTIONS: list[tuple[str, list[str]]] = [
    ("System overview", [
        "Frontend: static HTML/CSS/JavaScript package with offline sample mode and API-backed order, inventory and feedback views. "
        "Public demo URL: https://zangbingyin-create.github.io/dagangjaga-demo/ (HTTP 200, measured 6 Dec 2026).",
        "Backend: Python FastAPI/Uvicorn; Pydantic schemas; DeepSeek service via httpx; local JSON persistence; deterministic risk engine; "
        "Member 4 security engine and adapter.",
        "Routes visible in source: GET /health, GET /api/orders, GET /api/inventory, POST /api/feedback, POST /api/phash, POST /api/extract.",
    ]),
    ("Security controls verified in source", [
        "Pydantic schema validation and one repair attempt for invalid model JSON.",
        "Conservative fallback when the API key is missing or the model request fails; no guessed product or price in the fallback path.",
        "Prompt-injection indicators plus model-output field filtering; order/payment state is never accepted from model-generated extra fields.",
        "Per-IP rate limit defaults to 20 requests/minute on extraction and screenshot-hash routes.",
        "CORS allowlist defaults include the published GitHub Pages origin and loopback development origins only.",
        "Logs retain trace IDs and error classes rather than raw message text; order persistence still stores raw_text for the frontend's original-message view.",
        "Secret scan (scan_secrets.py) re-run on 6 Dec: OK, no secrets found. No .env, key or credential is present in any submitted artefact.",
    ]),
    ("Integration status — corrected 6 December 2026", [
        "Paste-chat flow: the frontend now exposes a paste panel that calls POST /api/extract (request field message, optional sender_name and channel) "
        "and renders the returned order as a card. Verified locally against the real integrated backend: two runs, both HTTP 200, cards rendered with "
        "1 and 4 rule hits respectively, zero browser console errors.",
        "Public deployment boundary: GitHub Pages serves the static frontend with pre-computed samples. No public backend endpoint is deployed, so Live "
        "extraction works only on a machine running the backend locally (tools/start_live_demo, loopback only). Evaluators using the public URL see the "
        "offline sample mode; the recording covers the live behaviour.",
        "Demo recording re-captured on 6 Dec: 79.52 s, 414x896, H.264 + AAC, 3,027,065 bytes, English burned-in subtitles. The frame review confirms "
        "DagangJaga branding throughout and a payment account rendered as \"DEMO account — not for payment\" — no real account digits appear.",
        "Prototype screenshots: six delivered (overview, order card, amount mismatch, blocked link, prompt injection, inventory) at 390x844 @2x. "
        "Viewport check reports scrollWidth = innerWidth = 390 and zero console errors; the six files have distinct hashes.",
        "Brand scan: tools/check_brand.py reports 0 hits of the former product name across the delivered surface (page, contract JSON, README, rubric map). "
        "A full-tree scan reports 3 hits inside out/_archive only, which is not part of any submission.",
    ]),
    ("Test evidence", [
        "Backend pytest suite re-run on 6 Dec: 44 passed in 1.14 s.",
        "Live smoke test: GET /health returns model deepseek-flash; POST /api/extract returns 200 with a contract-1.1 order object.",
        "The 45-case code-layer evaluation is reported separately and is not equivalent to unit tests or to live model accuracy.",
    ]),
    ("Deployment checklist — still open", [
        "Confirm the final DEEPSEEK_MODEL and DEEPSEEK_TIMEOUT_SECONDS in any deployed environment: source defaults are deepseek-flash and 6 seconds, "
        "which differ from the intended values deepseek-chat and 30 seconds. This discrepancy is unresolved and is disclosed rather than hidden.",
        "Deploy the backend to a public HTTPS endpoint if judges are expected to use Live mode from their own phones; until then the public frontend must "
        "be described as offline/sample mode.",
    ]),
    ("Known issues", [
        "Perceptual-hash matching can treat different genuine bank receipts that share one app template as duplicates. The supplied failure analysis reports "
        "4 genuine receipts flagged with 0/4 correct original-order attribution. Treat a match as a possible duplicate for seller review, never as receipt authentication.",
        "Threat and pressure language was missed in 4/4 supplied examples in the no-live-AI evaluation. Proposed multilingual keyword additions were not verified "
        "as implemented; do not claim reliable threat detection without a live-model test.",
        "No bank-settlement verification: the product flags risk, it never asserts that funds arrived.",
    ]),
    ("Backend package", [
        "The latest backend archive supplied by the team supersedes the earlier integrated package. Its CHANGELOG records the offline fallback correction: "
        "deterministic amount comparison is skipped when no products were extracted, removing the false RM0 amount mismatch (reported 19 to 0), with the test "
        "suite at 45 passing tests in that package. This is code-level evidence; a deployed smoke test remains advisable.",
    ]),
]


def build(out: Path) -> None:
    doc = SimpleDocTemplate(str(out), pagesize=A4,
                            leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=16 * mm,
                            title="DagangJaga — Technical & Security Summary",
                            author="Team INTI")
    flow = [Paragraph("DagangJaga — Technical &amp; Security Summary", H1),
            Paragraph("Source review of the frontend and integrated backend packages · status verified 6 December 2026", SUB),
            Paragraph(TEAM, SUB),
            Spacer(1, 6),
            HRFlowable(width="100%", thickness=1, color=ACCENT, spaceBefore=2, spaceAfter=8)]

    for title, bullets in SECTIONS:
        flow.append(Paragraph(title, H2))
        items = [ListItem(Paragraph(b, BODY), leftIndent=10, value="circle") for b in bullets]
        flow.append(ListFlowable(items, bulletType="bullet", start="circle", leftIndent=12,
                                 bulletFontSize=6, bulletOffsetY=-1))
    doc.build(flow)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    build(out)
    print(f"written {out} ({out.stat().st_size:,} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
