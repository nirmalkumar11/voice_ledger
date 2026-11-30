"""Pydantic schemas for request/response validation and parsed intents."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

IntentType = Literal[
    "create_bill",
    "add_credit",
    "record_payment",
    "query_balance",
    "daily_summary",
    "correct_last",
    "confirm",
    "cancel",
    "unknown",
]

UnitType = Literal["kg", "g", "l", "ml", "packet", "piece", "dozen"]
PaymentType = Literal["cash", "credit"]
ReplyLang = Literal["hinglish", "en"]


class ParsedItem(BaseModel):
    """Single item extracted from a transcript."""

    name: Optional[str] = None
    qty: Optional[float] = None
    unit: Optional[str] = None


class ParsedIntent(BaseModel):
    """Structured intent produced by either LLM or rule parser."""

    intent: IntentType
    customer: Optional[str] = None
    items: list[ParsedItem] = Field(default_factory=list)
    payment_type: Optional[PaymentType] = None
    amount: Optional[float] = None


class ParseRequest(BaseModel):
    """Incoming transcript parse request."""

    transcript: str
    pending_id: Optional[str] = None
    reply_lang: ReplyLang = "hinglish"


class PendingActionRequest(BaseModel):
    """Request body for confirm and cancel endpoints."""

    pending_id: str


class PreviewCustomer(BaseModel):
    """Customer info attached to a transaction preview."""

    id: Optional[int] = None
    name: str
    is_new: bool = False


class PreviewLine(BaseModel):
    """Calculated bill line item shown in a preview."""

    item_id: int
    item: str
    qty: int | float
    unit: str
    unit_price: int | float
    line_total: int | float


class PreviewPayload(BaseModel):
    """Preview object returned when confirmation is awaited."""

    type: Literal["bill", "credit", "payment"]
    customer: Optional[PreviewCustomer] = None
    lines: list[PreviewLine] = Field(default_factory=list)
    total: int | float
    payment_type: PaymentType
    warnings: list[str] = Field(default_factory=list)
    replaces_transaction_id: Optional[int] = None


class TransactionSummary(BaseModel):
    """Confirmed transaction details returned on confirm."""

    id: int
    type: str
    total: int | float
    customer_id: Optional[int] = None
    created_at: str


class ErrorResponse(BaseModel):
    """Standard JSON error envelope."""

    status: Literal["error"] = "error"
    code: str
    message: str
    speak_text: str


class CatalogCreate(BaseModel):
    """Payload to create a catalog item."""

    name: str = Field(min_length=1)
    unit: UnitType
    price: float = Field(ge=0)
    aliases: list[str] = Field(default_factory=list)


class CatalogOut(BaseModel):
    """Serialized catalog item."""

    id: int
    name: str
    unit: str
    price: int | float
    aliases: list[str]


class CustomerCreate(BaseModel):
    """Payload to create a customer."""

    name: str = Field(min_length=1)
    phone: Optional[str] = None
    aliases: list[str] = Field(default_factory=list)


class CustomerOut(BaseModel):
    """Serialized customer with computed balance."""

    id: int
    name: str
    phone: Optional[str] = None
    balance: int | float


class LedgerCustomerRef(BaseModel):
    """Minimal customer reference inside a ledger or balance response."""

    id: int
    name: str


class LedgerEntryOut(BaseModel):
    """Single row in a customer's running ledger."""

    id: int
    date: str
    type: str
    description: str
    credit_added: int | float
    payment_received: int | float
    running_balance: int | float


class LedgerOut(BaseModel):
    """Full ledger statement for a customer."""

    customer: LedgerCustomerRef
    balance: int | float
    entries: list[LedgerEntryOut]


class TopItemOut(BaseModel):
    """Top-selling item entry in the daily summary."""

    item: str
    qty: int | float
    unit: str
    revenue: int | float


class DailySummaryOut(BaseModel):
    """Daily sales, credit, and payments summary."""

    date: str
    total_sales: int | float
    cash_sales: int | float
    credit_given: int | float
    payments_received: int | float
    bill_count: int
    top_items: list[TopItemOut]
    speak_text: str


class TransactionListItemOut(BaseModel):
    """Row returned by GET /api/transactions."""

    id: int
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    type: str
    total: int | float
    cash: int | float
    credit: int | float
    voided: bool
    created_at: str


class HealthResponse(BaseModel):
    """Health check response."""

    status: Literal["ok"] = "ok"
    llm_enabled: bool


# Generic dict-friendly alias for flexible /api/parse responses
ParseResponseDict = dict[str, Any]
