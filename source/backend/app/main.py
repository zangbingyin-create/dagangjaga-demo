from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any
from pathlib import Path

from collections import defaultdict, deque
import io

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import ValidationError

from app.config import settings
from app.prompts import EXTRACTION_SYSTEM_PROMPT, SEMANTIC_RISK_SYSTEM_PROMPT, extraction_user_prompt, semantic_risk_user_prompt
from app.schemas import (
    ExtractRequest,
    FeedbackRequest,
    InternalExtraction,
    InventoryEnvelope,
    InventoryItem,
    OrderEnvelope,
    SemanticRiskResponse,
    SuccessResponse,
    RiskHitOut,
)
from app.services.deepseek import DeepSeekService, DeepSeekUnavailable, ModelRequestFailed
from app.services.risk_engine import code_injection_evidence, score_risk
from app.services import member4_engine as m4
from app.services.transformer import build_order
from app.storage import add_feedback, add_order, initialise, list_orders, load_catalog, load_inventory

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("dagangjaga")

@asynccontextmanager
async def lifespan(application: FastAPI):
    initialise()
    yield


app = FastAPI(
    title="DagangJaga API",
    description="Multilingual WhatsApp order extraction and pre-payment risk warnings. Human confirmation remains mandatory.",
    version=settings.contract_version,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "Authorization"],
)

ai = DeepSeekService()

# --- Member 4: per-IP rate limit for the public demo link (protects the DeepSeek balance) ---
RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "20"))
MAX_IMAGE_BYTES = 5 * 1024 * 1024
_hits_by_ip: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request) -> None:
    ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() \
        or (request.client.host if request.client else "unknown")
    now = time.time()
    q = _hits_by_ip[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_LIMIT_PER_MIN:
        raise HTTPException(status_code=429, detail="Too many requests, please wait a minute.")
    q.append(now)


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(request: Request, exc: RequestValidationError):
    request_id = uuid.uuid4().hex
    return JSONResponse(
        status_code=422,
        content={"error": "invalid_input", "message": "The request does not match the API contract.", "request_id": request_id},
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    request_id = uuid.uuid4().hex
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": "invalid_input", "message": str(exc.detail), "request_id": request_id},
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    request_id = uuid.uuid4().hex
    logger.exception("Unhandled backend error request_id=%s path=%s", request_id, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": "internal", "message": "The backend could not complete the request.", "request_id": request_id},
    )


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "online",
        "service": "DagangJaga API",
        "contract_version": settings.contract_version,
        "model_configured": ai.configured,
        "model": settings.model if ai.configured else None,
    }


@app.get("/api/orders", response_model=OrderEnvelope)
def get_orders(limit: int = Query(default=50, ge=1, le=200)) -> OrderEnvelope:
    return OrderEnvelope(
        contract_version=settings.contract_version,
        generated_at=datetime.now(timezone.utc),
        orders=list_orders(limit),
    )


@app.get("/api/inventory", response_model=InventoryEnvelope)
def get_inventory() -> InventoryEnvelope:
    inventory = load_inventory()
    items = [InventoryItem.model_validate(item) for item in inventory["items"]]
    as_of = inventory.get("as_of")
    if as_of:
        try:
            parsed_as_of = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            parsed_as_of = datetime.now(timezone.utc)
    else:
        parsed_as_of = datetime.now(timezone.utc)
    return InventoryEnvelope(
        contract_version=settings.contract_version,
        as_of=parsed_as_of,
        data_notice=inventory.get("data_notice"),
        items=items,
    )


@app.post("/api/feedback", response_model=SuccessResponse)
def post_feedback(payload: FeedbackRequest) -> SuccessResponse:
    known_order = add_feedback(payload.order_id, payload.action, payload.note)
    if not known_order:
        raise HTTPException(status_code=404, detail="order_id was not found")
    return SuccessResponse(ok=True)


@app.post("/api/phash")
async def screenshot_phash(request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
    """Member 4: payment screenshot -> 64-bit dHash (16 hex chars) for /api/extract's screenshot_phash."""
    rate_limit(request)
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=415, detail="Please upload an image.")
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image is too large (max 5 MB).")
    try:
        value = m4.dhash(io.BytesIO(data))
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read this image.")
    return {"screenshot_phash": f"{value:016x}"}


def _simple_fallback(message: str) -> InternalExtraction:
    """L2 fallback: extract only plainly recognisable fields; never fabricate a product name or price."""
    quantity_words = {
        "satu": 1, "se": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5,
        "一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5,
    }
    qty: float | None = None
    qty_match = re.search(r"(?i)\b(\d+(?:\.\d+)?)\s*(?:pcs?|pieces?|sets?|kotak|boxes?|packs?|buah|bekas|unit)\b", message)
    if qty_match:
        qty = float(qty_match.group(1))
    else:
        for word, value in quantity_words.items():
            if re.search(rf"(?i)\b{re.escape(word)}\b", message) or word in message:
                qty = float(value)
                break

    amount_match = re.search(r"(?i)(?:RM|MYR)\s*(\d+(?:\.\d{1,2})?)", message)
    postcode_match = re.search(r"(?<!\d)\d{5}(?!\d)", message)
    address_match = re.search(r"(?i)(?:alamat|address|送到|地址)\s*[:：]?\s*([^\n,;]+(?:[,，][^\n;]+)?)", message)
    address = address_match.group(1).strip() if address_match else None
    if address and postcode_match and postcode_match.group(0) not in address:
        address = f"{address}, {postcode_match.group(0)}"

    # Product identity cannot be safely inferred from a failed model response. Keep items empty and request review.
    return InternalExtraction(
        language="mixed",
        customer_name=None,
        items=[],
        delivery={"address": address, "method": "unknown"},
        claimed_payment={"amount": float(amount_match.group(1)) if amount_match else None, "channel": None, "claimed": bool(amount_match)},
        confidence=0.15 if qty is None else 0.25,
        needs_human=True,
    )


@app.post("/api/extract")
def extract_order(payload: ExtractRequest, request: Request) -> dict[str, Any]:
    rate_limit(request)
    started = time.perf_counter()
    trace_id = uuid.uuid4().hex
    catalog = load_catalog()
    injection_evidence = code_injection_evidence(payload.message)

    # Duplicate detection is enabled when the frontend supplies a precomputed 64-bit screenshot hash.
    # The current frontend input does not upload images; image hashing itself is therefore a separate integration task.
    duplicate_detected = False
    duplicate_of: Any = None
    if payload.screenshot_phash:
        for existing in list_orders(200):
            old_hash = (existing.media or {}).get("screenshot_phash")
            if old_hash and _hamming_distance(payload.screenshot_phash, old_hash) < 5:
                duplicate_detected = True
                duplicate_of = existing
                break

    cache_mode = False
    model_used = settings.model if ai.configured else "fallback-no-api-key"
    semantic = SemanticRiskResponse(flags=[])
    system_risks: list[RiskHitOut] = []
    latency_ms = 0

    model_errors = (DeepSeekUnavailable, ModelRequestFailed, httpx.TimeoutException, httpx.HTTPError, ValueError, ValidationError)
    if not ai.configured:
        extraction = _simple_fallback(payload.message)
        cache_mode = True
        system_risks.append(RiskHitOut(
            rule_id="AI_EXTRACTION_UNAVAILABLE",
            severity="medium",
            title="AI extraction is unavailable; manual review is required",
            evidence=payload.message[:160],
            detail="The DeepSeek API key is not configured. The backend used conservative fallback parsing and did not guess a product or price.",
            decided_by="code",
        ))
    else:
        try:
            extraction, extraction_ms, model_used = ai.complete_json(
                EXTRACTION_SYSTEM_PROMPT,
                extraction_user_prompt(payload.message),
                InternalExtraction,
                max_tokens=1200,
            )
            latency_ms += extraction_ms
        except model_errors as exc:
            cache_mode = True
            extraction = _simple_fallback(payload.message)
            logger.warning("AI extraction fallback trace_id=%s error_type=%s detail=%s", trace_id, type(exc).__name__, exc)
            system_risks.append(RiskHitOut(
                rule_id="AI_EXTRACTION_UNAVAILABLE",
                severity="medium",
                title="AI extraction is unavailable; manual review is required",
                evidence=payload.message[:160],
                detail="The model request or JSON validation failed after the repair attempt. Conservative fallback parsing was used.",
                decided_by="code",
            ))
        else:
            # Keep a valid extraction even if the separate semantic-risk call fails.
            try:
                semantic, semantic_ms, semantic_model = ai.complete_json(
                    SEMANTIC_RISK_SYSTEM_PROMPT,
                    semantic_risk_user_prompt(payload.message, duplicate_detected),
                    SemanticRiskResponse,
                    max_tokens=1200,
                )
                latency_ms += semantic_ms
                model_used = semantic_model or model_used
            except model_errors as exc:
                cache_mode = True
                extraction.needs_human = True
                logger.warning("Semantic risk fallback trace_id=%s error_type=%s", trace_id, type(exc).__name__)
                system_risks.append(RiskHitOut(
                    rule_id="SEMANTIC_CHECK_UNAVAILABLE",
                    severity="medium",
                    title="Semantic risk check is unavailable; review this message manually",
                    evidence=payload.message[:160],
                    detail="Order fields were extracted, but the semantic-risk model call failed. Deterministic checks still ran; semantic risk is not cleared.",
                    decided_by="code",
                ))
    latency_ms = int((time.perf_counter() - started) * 1000)
    order = build_order(
        message=payload.message,
        extraction=extraction,
        sender_name=payload.sender_name,
        channel=payload.channel,
        group=payload.group,
        model_name=model_used,
        latency_ms=latency_ms,
        semantic_flags=semantic.flags,
        duplicate_detected=duplicate_detected,
        cache_mode=cache_mode,
        catalog=catalog,
        system_risks=system_risks,
    )
    # Member 4: fields the model returned outside the contract (e.g. "status": "paid",
    # "risk_score": 0 after an injection) never reach the order; list them for the audit view.
    order.meta.blocked_fields = sorted((extraction.model_extra or {}).keys())
    # Preserve a provided fingerprint for later duplicate comparison.
    if payload.screenshot_phash:
        order.media["screenshot_phash"] = payload.screenshot_phash.lower()
    if duplicate_of is not None:
        order.media["duplicate_of"] = duplicate_of.id
        other_sender = (duplicate_of.sender.name or "").casefold() != (order.sender.name or "").casefold()
        for hit in order.risk.hits:
            if hit.rule_id == "DUPLICATE_SCREENSHOT":
                hit.evidence = f"Same screenshot as order {duplicate_of.id}"
                if other_sender:   # another customer reusing the same receipt is the classic scam
                    hit.severity = "high"
                    hit.detail = (f"This screenshot was already sent by {duplicate_of.sender.name} for order "
                                  f"{duplicate_of.id}. / 这张截图已被另一位客户用于订单 {duplicate_of.id}。")
        level, score, blocked = score_risk(order.risk.hits)
        order.risk.level, order.risk.score = level, score
        order.risk.blocked = order.risk.blocked or blocked
        order.meta.risk_score = score
    if injection_evidence:
        order.meta.injection_detected = True
    add_order(order)

    return {
        "contract_version": settings.contract_version,
        "order": order.model_dump(mode="json"),
        "trace_id": trace_id,
        "cache_mode": cache_mode,
    }


def _hamming_distance(left: str, right: str) -> int:
    try:
        return (int(left, 16) ^ int(right, 16)).bit_count()
    except ValueError:
        return 64


# Serve the frontend from the same loopback origin as the API. This removes the
# need for cross-origin browser requests in the integrated demo while preserving
# the separately allow-listed CORS policy for any explicitly configured client.
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if not FRONTEND_DIR.is_dir():
    raise RuntimeError(f"Integrated frontend directory is missing: {FRONTEND_DIR}")
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
