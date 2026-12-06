from __future__ import annotations

from datetime import datetime, timezone
import re
import uuid
from typing import Any

from app.schemas import InternalExtraction, OrderOut, SenderOut, ExtractionOut, DeliveryOut, ClaimedPaymentOut, RiskOut, ReplyOut, MetaOut, InventoryDeltaOut, ItemOut, RiskHitOut
from app.services.risk_engine import DEFAULT_CATALOG, deterministic_checks, merge_semantic_flags, score_risk


def _initials(name: str) -> str:
    words = [w for w in re.split(r"\s+", name.strip()) if w]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[-1][0]).upper()


def _reply_language(language: str) -> str:
    return language if language in {"ms", "en", "zh"} else "en"


def _default_reply(language: str, items: list[dict[str, Any]], address: str | None, hits: list[RiskHitOut]) -> str:
    lang = _reply_language(language)
    needs_confirm = bool(hits)
    product_lines = "\n".join(f"{it['qty']:g} × {it['name']}" for it in items) or "(order details need confirmation)"
    if lang == "ms":
        prefix = "Hai! Terima kasih. Kami telah menerima mesej pesanan anda.\n"
        suffix = "\nSila sahkan butiran yang belum lengkap sebelum kami teruskan." if needs_confirm else "\nSila semak butiran pesanan ini."
        return prefix + product_lines + (f"\nAlamat: {address}" if address else "") + suffix + "\nNota: status pembayaran belum disahkan; sila semak aplikasi bank."
    if lang == "zh":
        prefix = "您好！感谢您的订单消息。\n"
        suffix = "\n请先确认需要补充或核对的资料。" if needs_confirm else "\n请检查以上订单资料。"
        return prefix + product_lines + (f"\n地址：{address}" if address else "") + suffix + "\n注意：付款到账尚未验证，请检查银行应用程序。"
    prefix = "Hi! Thank you for your order message.\n"
    suffix = "\nPlease confirm any missing or unclear details before we proceed." if needs_confirm else "\nPlease review the order details."
    return prefix + product_lines + (f"\nAddress: {address}" if address else "") + suffix + "\nNote: payment receipt has not been verified; please check your banking app."


def _reply_claims_payment_verified(text: str) -> bool:
    unsafe_phrases = [
        r"payment (has been )?received", r"payment (is )?verified", r"paid successfully",
        r"funds (have )?arrived", r"已到账", r"已收到款", r"付款已确认", r"已成功付款",
        r"bayaran (telah|sudah) diterima", r"pembayaran (telah|sudah) diterima", r"dah terima bayaran",
    ]
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in unsafe_phrases)


def build_order(
    message: str,
    extraction: InternalExtraction,
    sender_name: str | None,
    channel: str,
    group: str | None,
    model_name: str,
    latency_ms: int,
    semantic_flags: list,
    duplicate_detected: bool = False,
    cache_mode: bool = False,
    catalog: dict[str, dict[str, Any]] | None = None,
    system_risks: list[RiskHitOut] | None = None,
) -> OrderOut:
    catalog = catalog or DEFAULT_CATALOG
    chosen_sender = (sender_name or extraction.customer_name or "Unknown sender").strip()
    hits, normalized_items, calculated_total, injection_detected = deterministic_checks(
        message=message,
        extraction=extraction,
        sender_name=sender_name,
        catalog=catalog,
        duplicate_detected=duplicate_detected,
    )
    hits = merge_semantic_flags(hits, semantic_flags, message, duplicate_detected=duplicate_detected)
    if system_risks:
        hits.extend(system_risks)
    level, score, blocked = score_risk(hits)

    all_required = bool(normalized_items) and bool(extraction.delivery.address) and all(float(x["qty"]) > 0 for x in normalized_items)
    if not normalized_items:
        extraction_status = "failed"
    elif not all_required or extraction.needs_human:
        extraction_status = "partial"
    else:
        extraction_status = "ok"

    if extraction_status != "ok":
        blocked = True

    # Preserve the seller/customer-claimed total in the existing card's total field.
    # calculated_total is provided as a v1.1 extension for transparent reconciliation.
    display_total = (
        float(extraction.claimed_payment.amount)
        if extraction.claimed_payment.amount is not None
        else calculated_total
    )
    delivery_method = (extraction.delivery.method or "unknown").lower()
    if delivery_method in {"pos", "courier", "delivery", "ship", "shipping"}:
        delivery_method = "courier"
    elif delivery_method in {"pickup", "pick-up"}:
        delivery_method = "pickup"
    elif delivery_method in {"self collect", "self_collect", "collect"}:
        delivery_method = "self_collect"
    else:
        delivery_method = "unknown"

    inventory_delta = [
        InventoryDeltaOut(sku=x["sku"], name=x["name"], qty=x["qty"], unit=x["unit"])
        for x in normalized_items if x.get("sku")
    ]
    item_outputs = [ItemOut(**x) for x in normalized_items]
    fallback_reply = _default_reply(extraction.language, normalized_items, extraction.delivery.address, hits)
    generated_reply = extraction.reply_draft
    if generated_reply and generated_reply.text.strip() and not _reply_claims_payment_verified(generated_reply.text):
        reply_lang = generated_reply.lang
        reply_text = generated_reply.text.strip()
        reply_tone = generated_reply.tone
    else:
        reply_lang = _reply_language(extraction.language)
        reply_text = fallback_reply
        reply_tone = "firm" if level == "high" else "polite"
    sender = SenderOut(name=chosen_sender, phone=None, initials=_initials(chosen_sender))
    return OrderOut(
        id=f"ord_{uuid.uuid4().hex[:10]}",
        received_at=datetime.now(timezone.utc),
        channel=channel,
        group=group,
        lang=extraction.language,
        sender=sender,
        raw_text=message,
        media={"screenshot_phash": None, "duplicate_of": None},
        extraction=ExtractionOut(
            status=extraction_status,
            items=item_outputs,
            total=round(display_total, 2),
            currency="MYR",
            delivery=DeliveryOut(
                address=extraction.delivery.address,
                postcode=(re.search(r"(?<!\d)\d{5}(?!\d)", extraction.delivery.address).group(0)
                          if extraction.delivery.address and re.search(r"(?<!\d)\d{5}(?!\d)", extraction.delivery.address) else None),
                method=delivery_method,
            ),
            confidence=extraction.confidence,
            claimed_payment=ClaimedPaymentOut(
                amount=extraction.claimed_payment.amount,
                channel=extraction.claimed_payment.channel,
                claimed=extraction.claimed_payment.claimed,
                verified=False,
            ),
            calculated_total=calculated_total,
        ),
        risk=RiskOut(level=level, score=score, blocked=blocked, hits=hits),
        reply=ReplyOut(lang=reply_lang, text=reply_text, tone=reply_tone),
        meta=MetaOut(
            model=model_name,
            latency_ms=latency_ms,
            trace_id=uuid.uuid4().hex,
            cache_mode=cache_mode,
            injection_detected=injection_detected or any(h.rule_id == "PROMPT_INJECTION" for h in hits),
            risk_score=score,
        ),
        inventory_delta=inventory_delta,
    )
