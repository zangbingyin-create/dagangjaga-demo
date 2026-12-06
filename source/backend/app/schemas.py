from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


Language = Literal["ms", "en", "zh", "ta", "mixed"]
ReplyLanguage = Literal["ms", "en", "zh"]
RiskSeverity = Literal["low", "medium", "high"]
ExtractionStatus = Literal["ok", "partial", "failed"]


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


# --- Public request / response models ---

class ExtractRequest(ApiModel):
    message: str = Field(min_length=3, max_length=12000)
    sender_name: str | None = Field(default=None, max_length=120)
    channel: Literal["whatsapp_group", "whatsapp_dm", "manual_upload"] = "whatsapp_group"
    group: str | None = Field(default=None, max_length=160)
    screenshot_phash: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{16}$")

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must not be blank")
        return value.strip()


class FeedbackRequest(ApiModel):
    order_id: str = Field(min_length=1, max_length=80)
    action: Literal["approve", "review", "reject"]
    note: str | None = Field(default=None, max_length=1000)


class SenderOut(ApiModel):
    name: str = "Unknown sender"
    phone: str | None = None
    initials: str = "?"


class ItemOut(ApiModel):
    name: str
    qty: float = Field(ge=0)
    unit: str | None = None
    unit_price: float | None = None
    line_total: float
    sku: str | None = None


class DeliveryOut(ApiModel):
    address: str | None = None
    postcode: str | None = None
    method: Literal["courier", "pickup", "self_collect", "unknown"] = "unknown"


class ClaimedPaymentOut(ApiModel):
    amount: float | None = None
    channel: str | None = None
    claimed: bool = False
    verified: Literal[False] = False


class ExtractionOut(ApiModel):
    status: ExtractionStatus
    items: list[ItemOut] = Field(default_factory=list)
    total: float = 0.0
    currency: str = "MYR"
    delivery: DeliveryOut = Field(default_factory=DeliveryOut)
    confidence: float = Field(ge=0, le=1)
    claimed_payment: ClaimedPaymentOut = Field(default_factory=ClaimedPaymentOut)
    calculated_total: float | None = None


class RiskHitOut(ApiModel):
    # String rather than Literal so the semantic codes in handbook Appendix B can
    # be displayed by the current JS frontend while the schema is versioned to 1.1.
    rule_id: str
    severity: RiskSeverity
    title: str
    evidence: str
    detail: str | None = None
    decided_by: Literal["code", "llm", "human"] = "code"


class RiskOut(ApiModel):
    level: Literal["low", "medium", "high"] = "low"
    score: int = Field(default=0, ge=0, le=100)
    blocked: bool = False
    hits: list[RiskHitOut] = Field(default_factory=list)


class ReplyOut(ApiModel):
    lang: ReplyLanguage
    text: str
    tone: Literal["polite", "firm"] = "polite"


class MetaOut(ApiModel):
    model: str
    latency_ms: int = 0
    trace_id: str
    cache_mode: bool = False
    injection_detected: bool = False
    risk_score: int = 0


class InventoryDeltaOut(ApiModel):
    sku: str
    name: str | None = None
    qty: float
    unit: str | None = None


class OrderOut(ApiModel):
    id: str
    received_at: datetime
    channel: Literal["whatsapp_group", "whatsapp_dm", "manual_upload"] = "whatsapp_group"
    group: str | None = None
    lang: Language = "mixed"
    sender: SenderOut
    raw_text: str
    media: dict = Field(default_factory=dict)
    extraction: ExtractionOut
    risk: RiskOut
    reply: ReplyOut | None = None
    meta: MetaOut
    inventory_delta: list[InventoryDeltaOut] = Field(default_factory=list)


class OrderEnvelope(ApiModel):
    contract_version: str
    generated_at: datetime
    orders: list[OrderOut]


class InventoryItem(ApiModel):
    sku: str
    name: str
    unit: str
    on_hand: float
    reorder_point: float


class InventoryEnvelope(ApiModel):
    contract_version: str
    as_of: datetime
    data_notice: str | None = None
    items: list[InventoryItem]


class SuccessResponse(ApiModel):
    ok: bool = True


# --- Internal Appendix B extraction format ---

class InternalItem(ApiModel):
    raw_name: str
    qty: float = Field(ge=0)
    unit: str | None = None
    sku: str | None = None
    unit_price: float | None = Field(default=None, ge=0)
    line_total: float | None = Field(default=None, ge=0)


class InternalDelivery(ApiModel):
    address: str | None = None
    method: str | None = None


class InternalPaymentClaim(ApiModel):
    amount: float | None = Field(default=None, ge=0)
    channel: str | None = None
    claimed: bool = False


class InternalReplyDraft(ApiModel):
    lang: ReplyLanguage
    text: str = Field(min_length=1, max_length=2000)
    tone: Literal["polite", "firm"] = "polite"


class InternalExtraction(ApiModel):
    language: Language
    customer_name: str | None = None
    items: list[InternalItem] = Field(default_factory=list)
    delivery: InternalDelivery = Field(default_factory=InternalDelivery)
    claimed_payment: InternalPaymentClaim = Field(default_factory=InternalPaymentClaim)
    confidence: float = Field(ge=0, le=1)
    needs_human: bool = False
    reply_draft: InternalReplyDraft | None = None


class SemanticRiskFlag(ApiModel):
    code: Literal[
        "amount_mismatch",
        "urgency_pressure",
        "suspicious_link",
        "duplicate_proof",
        "prompt_injection",
        "off_platform",
        "verbal_abuse",
    ]
    severity: RiskSeverity
    evidence_quote: str
    explanation_en: str
    explanation_zh: str
    decided_by: Literal["llm"] = "llm"


class SemanticRiskResponse(ApiModel):
    flags: list[SemanticRiskFlag] = Field(default_factory=list)
