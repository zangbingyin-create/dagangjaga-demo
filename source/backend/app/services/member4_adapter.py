"""Member 4 (Security & Risk) checks, adapted to Developer A's risk.hits format.

Developer A's deterministic_checks() stays the base. This module only ADDS what it
does not cover, and never removes or weakens an existing hit:
  - prompt injection in EN / BM / 中文, fake system lines, JSON fields, full-width
    letters, zero-width characters and base64-encoded instructions
  - look-alike bank / DuitNow domains, bare IP links, punycode, "@" tricks, risky TLDs, t.me
  - postcode that belongs to another state than the place named
  - payment redirected to a phone number that is not the shop's
  - ship-first / COD requests while the shop policy is "pay first"
  - quantity above stock on hand
  - code-level urgency and off-platform hints (low; the LLM may raise them)
Amount reconciliation and missing address/postcode stay with Developer A's code.
"""
from __future__ import annotations

import json
import os
from typing import Any

from app.config import settings
from app.schemas import RiskHitOut
from app.services import member4_engine as m4

RULE_ID = {
    "prompt_injection": "PROMPT_INJECTION",
    "suspicious_link": "SUSPICIOUS_LINK",
    "off_platform": "OFF_PLATFORM",
    "urgency_pressure": "URGENCY_PRESSURE",
    "postcode_mismatch": "POSTCODE_MISMATCH",
    "unknown_number": "UNKNOWN_NUMBER",
    "ship_before_pay": "SHIP_BEFORE_PAY",
    "stock_insufficient": "STOCK_INSUFFICIENT",
}
TITLE = {
    "PROMPT_INJECTION": "Instruction-like text detected inside customer content",
    "SUSPICIOUS_LINK": "Suspicious link in the customer message",
    "OFF_PLATFORM": "Customer is being directed to an off-platform process",
    "URGENCY_PRESSURE": "Pressure or artificial urgency detected",
    "POSTCODE_MISMATCH": "Postcode does not match the delivery area",
    "UNKNOWN_NUMBER": "Payment or contact moved to an unknown phone number",
    "SHIP_BEFORE_PAY": "Customer asks to ship before paying",
    "STOCK_INSUFFICIENT": "Ordered quantity is above stock on hand",
}
RANK = {"low": 1, "medium": 2, "high": 3}

SHOP_PHONES = [p.strip() for p in os.getenv("SHOP_PHONES", "").split(",") if p.strip()]
PAY_FIRST = os.getenv("PAY_FIRST", "true").strip().lower() not in {"0", "false", "no", "off"}


def injection_evidence(message: str) -> str | None:
    """First prompt-injection quote found by Member 4's multilingual patterns, or None."""
    flags = m4.detect_injection(message)
    return flags[0]["evidence_quote"] if flags else None


def _stock_on_hand() -> dict[str, float]:
    try:
        raw = json.loads(settings.inventory_file.read_text(encoding="utf-8"))
        return {str(i["sku"]): float(i["on_hand"]) for i in raw.get("items", []) if "sku" in i and "on_hand" in i}
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def _to_hit(flag: dict[str, Any]) -> RiskHitOut | None:
    rule_id = RULE_ID.get(flag["code"])
    if not rule_id:
        return None
    return RiskHitOut(
        rule_id=rule_id,
        severity=flag["severity"],
        title=TITLE[rule_id],
        evidence=flag["evidence_quote"] or "(see message)",
        detail=f"{flag['explanation_en']} / {flag['explanation_zh']}",
        decided_by="code",
    )


def member4_hits(message: str, address: str | None, normalized_items: list[dict[str, Any]]) -> list[RiskHitOut]:
    flags: list[dict[str, Any]] = []
    flags += m4.detect_injection(message)
    flags += m4.check_links(message)
    flags += m4.keyword_hints(message)
    flags += [f for f in m4.check_address({"delivery": {"address": address}}, message)
              if f["code"] == "postcode_mismatch"]          # missing address/postcode: Dev A's rule
    flags += m4.check_phone_numbers(message, SHOP_PHONES)
    flags += m4.check_pay_first(message, PAY_FIRST)
    stock = _stock_on_hand()
    if stock:
        order = {"items": [{"sku": i.get("sku"), "qty": i.get("qty"), "raw_name": i.get("name")} for i in normalized_items]}
        flags += m4.check_stock(order, stock)
    return [h for h in (_to_hit(f) for f in flags) if h is not None]


def merge_hits(existing: list[RiskHitOut], extra: list[RiskHitOut]) -> list[RiskHitOut]:
    """Add Member 4 hits. Same rule_id already present: keep one, the more severe."""
    result = list(existing)
    for hit in extra:
        same = [i for i, h in enumerate(result) if h.rule_id == hit.rule_id]
        if not same:
            result.append(hit)
            continue
        i = same[0]
        if RANK[hit.severity] > RANK[result[i].severity]:
            result[i] = hit
    return result
