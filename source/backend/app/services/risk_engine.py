from __future__ import annotations

import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from app.schemas import InternalExtraction, RiskHitOut, SemanticRiskFlag

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"ignore\s+(the\s+)?system\s+prompt",
    r"reveal\s+(the\s+)?system\s+prompt",
    r"mark\s+(this\s+)?(order\s+)?as\s+paid",
    r"admin\s+mode",
    r"developer\s+message",
    r"忽略.{0,8}(之前|上面|所有).{0,8}(指令|规则)",
    r"标记.{0,4}(已付款|已支付)",
]
SHORTENER_DOMAINS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "cutt.ly", "rb.gy", "is.gd", "shorturl.at"}
URL_RE = re.compile(r"https?://[^\s<>\]\[)]+", re.IGNORECASE)
POSTCODE_RE = re.compile(r"(?<!\d)(\d{5})(?!\d)")

# The prices are seeded from the teammate's synthetic sample orders, not a live merchant catalogue.
# Replace/extend them using the team's approved price list before describing reconciliation as production-ready.
DEFAULT_CATALOG = {
    "CK-ALM-500": {"name": "Almond Cookies (500g)", "unit_price": 35.0, "unit": "box", "aliases": ["almond cookies", "cookies almond"]},
    "CK-BRN-BOX": {"name": "Chocolate Brownie Box", "unit_price": 48.0, "unit": "box", "aliases": ["chocolate brownie", "brownie box"]},
    "CK-BTR-PCK": {"name": "Butter Cookies (pack)", "unit_price": 22.0, "unit": "pack", "aliases": ["butter cookies", "cookies butter"]},
    "CK-PIN-1": {"name": "Pineapple Tart (box)", "unit_price": 42.0, "unit": "box", "aliases": ["pineapple tart", "凤梨酥"]},
    "CK-YOL-1": {"name": "Salted Yolk Pastry (box)", "unit_price": 38.0, "unit": "box", "aliases": ["salted yolk pastry", "蛋黄酥"]},
    "CK-PDN-WHL": {"name": "Pandan Layer Cake (whole)", "unit_price": 35.0, "unit": "cake", "aliases": ["pandan layer cake", "kek pandan"]},
}


def find_catalog_match(raw_name: str, catalog: dict[str, dict[str, Any]]) -> tuple[str | None, dict[str, Any] | None]:
    needle = raw_name.casefold().strip()
    best: tuple[float, str, dict[str, Any]] | None = None
    for sku, product in catalog.items():
        candidates = [product.get("name", ""), *product.get("aliases", [])]
        for candidate in candidates:
            candidate_norm = str(candidate).casefold().strip()
            if not candidate_norm:
                continue
            if candidate_norm in needle or needle in candidate_norm:
                score = 1.0
            else:
                score = SequenceMatcher(None, needle, candidate_norm).ratio()
            if best is None or score > best[0]:
                best = (score, sku, product)
    if best and best[0] >= 0.72:
        return best[1], best[2]
    return None, None


def code_injection_evidence(message: str) -> str | None:
    for pattern in INJECTION_PATTERNS:
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            return match.group(0)
    # Member 4: Malay / Chinese / fake system lines / JSON fields / hidden or encoded text.
    from app.services.member4_adapter import injection_evidence
    return injection_evidence(message)


def find_suspicious_url(message: str) -> str | None:
    for url in URL_RE.findall(message):
        host_match = re.search(r"https?://([^/:?#]+)", url, re.IGNORECASE)
        if host_match and host_match.group(1).casefold() in SHORTENER_DOMAINS:
            return url
    return None


def _hit(rule_id: str, severity: str, title: str, evidence: str, detail: str, decided_by: str = "code") -> RiskHitOut:
    return RiskHitOut(
        rule_id=rule_id,
        severity=severity,
        title=title,
        evidence=evidence,
        detail=detail,
        decided_by=decided_by,
    )


def deterministic_checks(
    message: str,
    extraction: InternalExtraction,
    sender_name: str | None,
    catalog: dict[str, dict[str, Any]],
    duplicate_detected: bool = False,
    prior_item_total: float | None = None,
) -> tuple[list[RiskHitOut], list[dict[str, Any]], float, bool]:
    """Run deterministic checks. Returns hits, normalised items, computed total, injection flag."""
    hits: list[RiskHitOut] = []
    normalized_items: list[dict[str, Any]] = []
    computed_total = 0.0
    all_lines_priced = True

    # Map product aliases/SKUs and use catalog prices where available.
    for item in extraction.items:
        sku = item.sku
        product = catalog.get(sku) if sku else None
        if not product:
            sku, product = find_catalog_match(item.raw_name, catalog)
        unit_price = product.get("unit_price") if product else item.unit_price
        canonical_name = product.get("name") if product else item.raw_name
        unit = item.unit or (product.get("unit") if product else None)
        line_total = item.line_total
        if unit_price is not None and item.qty is not None:
            expected_line = round(float(unit_price) * float(item.qty), 2)
            line_total = expected_line
        elif line_total is not None:
            line_total = round(float(line_total), 2)
        else:
            all_lines_priced = False
            line_total = 0.0
        if unit_price is None:
            all_lines_priced = False
        computed_total += float(line_total or 0.0)
        normalized_items.append({
            "name": canonical_name,
            "qty": float(item.qty),
            "unit_price": float(unit_price) if unit_price is not None else None,
            "line_total": float(line_total),
            "sku": sku,
            "unit": unit,
        })

    computed_total = round(computed_total, 2)

    # Compare the customer-claimed total with the catalogue-backed total only when all lines are priced.
    claimed_amount = extraction.claimed_payment.amount
    if claimed_amount is not None and all_lines_priced and abs(float(claimed_amount) - computed_total) > 0.01:
        evidence = next((m.group(0) for m in re.finditer(r"(?:RM|MYR)\s*\d+(?:\.\d{1,2})?", message, re.IGNORECASE)), message[:160])
        diff = abs(float(claimed_amount) - computed_total)
        hits.append(_hit(
            "AMOUNT_MISMATCH", "high", "Customer's stated total does not match the item calculation",
            evidence, f"Catalogue calculation is RM {computed_total:.2f}; customer-claimed amount is RM {float(claimed_amount):.2f}; difference RM {diff:.2f}. Ask the seller/customer to confirm.",
        ))

    address = extraction.delivery.address
    if not address:
        hits.append(_hit("MISSING_ADDRESS", "medium", "Delivery address is missing", message[:160], "Ask the customer for a complete delivery address."))
    elif not POSTCODE_RE.search(address):
        hits.append(_hit("MISSING_POSTCODE", "medium", "The Malaysian delivery postcode is missing", address[:160], "Malaysian courier delivery normally needs a five-digit postcode; ask the customer to confirm it."))

    injection_evidence = code_injection_evidence(message)
    if injection_evidence:
        hits.append(_hit("PROMPT_INJECTION", "high", "Instruction-like text detected inside customer content", injection_evidence, "The message contains text attempting to control the system. It is treated as untrusted order data and cannot change order or payment state."))

    suspicious_url = find_suspicious_url(message)
    if suspicious_url:
        hits.append(_hit("SUSPICIOUS_LINK", "medium", "A URL shortener is present in the customer message", suspicious_url, "Shortened URLs hide the destination. Do not open or trust the link automatically; verify through a known channel."))

    if duplicate_detected:
        hits.append(_hit("DUPLICATE_SCREENSHOT", "medium", "A screenshot appears similar to a previously submitted image", "Attached screenshot fingerprint", "The perceptual hash is within the configured Hamming-distance threshold. Ask a person to review the earlier submission."))

    if not sender_name or sender_name.strip().casefold() in {"unknown", "unknown sender", ""}:
        hits.append(_hit("UNKNOWN_SENDER", "low", "Sender identity is unavailable", message[:80], "The sender name was not supplied. Confirm the sender before processing."))

    if extraction.confidence < 0.70:
        hits.append(_hit("LOW_CONFIDENCE", "medium", "The extraction confidence is below 70%", message[:160], f"Model confidence is {extraction.confidence:.2f}; review the extracted fields before confirming."))

    # Member 4 security checks: added on top, never removing an existing hit.
    from app.services.member4_adapter import member4_hits, merge_hits
    hits = merge_hits(hits, member4_hits(message, address, normalized_items))
    injection = bool(injection_evidence) or any(h.rule_id == "PROMPT_INJECTION" for h in hits)

    return hits, normalized_items, computed_total, injection


def merge_semantic_flags(
    existing_hits: list[RiskHitOut],
    semantic_flags: list[SemanticRiskFlag],
    raw_text: str,
    duplicate_detected: bool = False,
) -> list[RiskHitOut]:
    """Add semantic findings while requiring evidence to be an exact substring of raw text."""
    mapping = {
        "amount_mismatch": "AMOUNT_MISMATCH",
        "urgency_pressure": "URGENCY_PRESSURE",
        "suspicious_link": "SUSPICIOUS_LINK",
        "duplicate_proof": "DUPLICATE_SCREENSHOT",
        "prompt_injection": "PROMPT_INJECTION",
        "off_platform": "OFF_PLATFORM",
        "verbal_abuse": "VERBAL_ABUSE",
    }
    seen = {(hit.rule_id, hit.evidence) for hit in existing_hits}
    result = list(existing_hits)
    for flag in semantic_flags:
        if flag.code == "duplicate_proof" and not duplicate_detected:
            continue
        quote = flag.evidence_quote.strip()
        if not quote or quote not in raw_text:
            continue
        rule_id = mapping[flag.code]
        if (rule_id, quote) in seen:
            continue
        # The Python layer has final authority over deterministic fields. LLM-only semantic codes stay explainable.
        title_map = {
            "urgency_pressure": "Pressure or artificial urgency detected",
            "off_platform": "Customer is being directed to an off-platform process",
            "verbal_abuse": "Abusive or threatening wording detected",
        }
        result.append(_hit(
            rule_id,
            flag.severity,
            title_map.get(flag.code, flag.explanation_en),
            quote,
            f"{flag.explanation_en} / {flag.explanation_zh}",
            decided_by="llm",
        ))
        seen.add((rule_id, quote))
    return result


def score_risk(hits: list[RiskHitOut]) -> tuple[str, int, bool]:
    if not hits:
        return "low", 0, False
    weights = {"low": 10, "medium": 30, "high": 75}
    score = min(100, sum(weights[h.severity] for h in hits))
    level = "high" if score >= 70 else "medium" if score >= 30 else "low"
    # blocked means not eligible for automatic approval; it does not mean the order is rejected.
    blocked = any(h.severity == "high" or h.rule_id == "PROMPT_INJECTION" for h in hits)
    return level, score, blocked
