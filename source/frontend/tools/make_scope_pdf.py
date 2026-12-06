#!/usr/bin/env python3
"""Repair corrupted/truncated scope PDF export by generating a real one-page submission sheet.
The uploaded render had only 3 of 7 sections and was actually the first page of the PPT.
"""
from __future__ import annotations
import argparse
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, HRFlowable, KeepTogether

NAVY=colors.HexColor('#1B2559'); PURPLE=colors.HexColor('#5B21B6'); GREY=colors.HexColor('#4B5563')
T=ParagraphStyle('T',fontName='Helvetica-Bold',fontSize=17,leading=20,textColor=NAVY,spaceAfter=2)
S=ParagraphStyle('S',fontName='Helvetica',fontSize=8.5,leading=11,textColor=GREY)
H=ParagraphStyle('H',fontName='Helvetica-Bold',fontSize=9.5,leading=11,textColor=NAVY,spaceBefore=6,spaceAfter=2)
B=ParagraphStyle('B',fontName='Helvetica',fontSize=9,leading=11.3)
sections=[
('Problem',"Small sellers receive orders in informal multilingual chats and manually reconstruct products, quantities, options and delivery details. A payment claim or screenshot is not proof that funds arrived."),
('Evidence',"DOSM reports MSMEs contributed RM689.8 billion (39.7% of GDP) in 2025 and 95.3% of establishments had internet access (2024 reference year). PDRM reported 13,979 e-commerce crime cases and RM129.8m losses in 2025; this is broad e-commerce crime data, not fake-receipt prevalence."),
('Solution',"DagangJaga turns pasted chat into a structured order, runs deterministic checks and risk flags, and drafts a seller reply. The seller remains the final decision-maker; the product never claims that a payment settled."),
('AI contribution',"DeepSeek supports multilingual interpretation, structured extraction, semantic-risk assistance and reply drafting. The supplied source defaults to deepseek-flash with a 6-second timeout, confirmed by local GET /health; intended deepseek-chat / 30 seconds remains unapplied. The 45-case Mode B test used a gold-extraction stub, not live DeepSeek."),
('Measured evidence',"Integrated backend tests: 44/44 passed (6 Dec 2026). Mode B code-layer evaluation: 80/80 labelled fields on normal cases only (gold stub); 14/20 scam cases flagged; 5/20 normal false positives; 5/5 injection safeguards; 44/45 status/confidence criterion. Frontend live extraction locally verified against the real backend: two runs, cards with 1 and 4 rule hits, zero browser console errors."),
('Limitations',"No bank-settlement verification; duplicate-image hashing does not authenticate receipts; synthetic single-annotator test set; no real seller interviews supplied; live DeepSeek 45-case evaluation and public backend deployment remain outstanding."),
('Next step',"Run a reproducible 45-case evaluation against the final live DeepSeek deployment, validate with sellers, reduce observed false positives, and publish a public HTTPS backend so judges can use Live mode from their phones."),]
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',required=True);out=Path(ap.parse_args().out);out.parent.mkdir(parents=True,exist_ok=True)
 doc=SimpleDocTemplate(str(out),pagesize=A4,leftMargin=17*mm,rightMargin=17*mm,topMargin=14*mm,bottomMargin=13*mm,title='DagangJaga — Project Scope',author='Team INTI')
 story=[Paragraph('DagangJaga — Project Scope',T),Paragraph('Team INTI | Bhone Htut Kyaw · Htoo Aung Win · Zang Bing Yin · Wang Wen Qian | Malaysia AI Hackathon 2026',S),Spacer(1,4),HRFlowable(width='100%',thickness=1,color=PURPLE,spaceAfter=4)]
 for h,b in sections: story.append(KeepTogether([Paragraph(h,H),Paragraph(b,B)]))
 doc.build(story);print(f'written {out} ({out.stat().st_size:,} B)')
if __name__=='__main__':main()
