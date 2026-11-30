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
    """Serialized customer with computed balance and sales totals."""

    id: int
    name: str
    phone: Optional[str] = None
    balance: int | float
    total_sales: int | float = 0
    cash_sales: int | float = 0
    bill_count: int = 0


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
    total: int | float = 0
    cash_paid: int | float = 0
    payment_type: Optional[str] = None


class LedgerOut(BaseModel):
    """Full ledger statement for a customer."""

    customer: LedgerCustomerRef
    balance: int | float
    total_sales: int | float = 0
    cash_sales: int | float = 0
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


class BillOpenRequest(BaseModel):
    """Payload to open a new bill draft session."""

    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    payment_type: PaymentType = "cash"


class BillSpeakRequest(BaseModel):
    """Spoken/typed utterance added while a bill is open or being edited."""

    transcript: str
    reply_lang: ReplyLang = "hinglish"
    pending_id: Optional[str] = None


class BillItemInput(BaseModel):
    """Single item payload for manual bill add/edit."""

    catalog_item_id: Optional[int] = None
    item_name: Optional[str] = None
    qty: float = Field(gt=0)
    unit: Optional[str] = None
    price: Optional[float] = Field(default=None, ge=0)


class BillUpdateRequest(BaseModel):
    """Full update payload when editing a bill."""

    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    clear_customer: bool = False
    payment_type: Optional[PaymentType] = None
    items: Optional[list[BillItemInput]] = None
    voided: Optional[bool] = None


class BillItemOut(BaseModel):
    """Serialized relational bill line item."""

    id: Optional[int] = None
    catalog_item_id: Optional[int] = None
    item: str
    qty: int | float
    unit: str
    unit_price: int | float
    line_total: int | float
    spoken_transcript: Optional[str] = None


class BillDetailOut(BaseModel):
    """Detailed bill view (open or closed)."""

    id: int
    status: str  # open | closed
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    payment_type: PaymentType
    items: list[BillItemOut] = Field(default_factory=list)
    total: int | float
    cash: int | float
    credit: int | float
    voided: bool
    transcript_log: list[str] = Field(default_factory=list)
    created_at: str


class ProductCustomerBreakdown(BaseModel):
    """Customer-wise purchase breakdown for a product."""

    customer_id: Optional[int] = None
    customer_name: str
    qty: int | float
    revenue: int | float
    bill_count: int


class ProductBillBreakdown(BaseModel):
    """Bill-wise purchase breakdown for a product."""

    bill_id: int
    date: str
    customer_name: str
    qty: int | float
    line_total: int | float


class ProductSalesOut(BaseModel):
    """Product-wise aggregated sales with customer and bill breakdowns."""

    catalog_item_id: Optional[int] = None
    item_name: str
    unit: str
    unit_price: int | float
    total_qty: int | float
    total_revenue: int | float
    bill_count: int
    customers: list[ProductCustomerBreakdown] = Field(default_factory=list)
    bills: list[ProductBillBreakdown] = Field(default_factory=list)


class CustomerProductSaleOut(BaseModel):
    """Customer-wise product summary row."""

    catalog_item_id: Optional[int] = None
    item_name: str
    unit: str
    total_qty: int | float
    total_revenue: int | float
    bill_count: int


class AnalyticsKPIs(BaseModel):
    """Top-level metrics for analytics page."""

    total_revenue: int | float
    cash_sales: int | float
    credit_sales: int | float
    payments_received: int | float
    bill_count: int
    total_items_sold: int
    avg_bill_value: int | float


class DailySeriesPoint(BaseModel):
    """Single day point in daily sales trend chart."""

    date: str
    label: str
    cash: int | float
    credit: int | float
    total: int | float
    bills: int


class TopProductAnalytics(BaseModel):
    """Product row in analytics bar chart."""

    item_name: str
    unit: str
    qty: int | float
    revenue: int | float
    share_pct: float


class PaymentMixOut(BaseModel):
    """Cash vs Credit split percentages and amounts."""

    cash: int | float
    credit: int | float
    cash_pct: float
    credit_pct: float


class TopCustomerAnalytics(BaseModel):
    """Customer row in analytics chart."""

    customer_id: Optional[int] = None
    customer_name: str
    total_spent: int | float
    balance: int | float
    bill_count: int


class SalesAnalyticsOut(BaseModel):
    """Full analytics dashboard payload."""

    kpis: AnalyticsKPIs
    daily_series: list[DailySeriesPoint]
    top_products: list[TopProductAnalytics]
    payment_mix: PaymentMixOut
    top_customers: list[TopCustomerAnalytics]


# Generic dict-friendly alias for flexible /api/parse responses
ParseResponseDict = dict[str, Any]
