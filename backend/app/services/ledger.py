"""Customer balances, running ledger entries, and daily summary queries."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models import Customer, Transaction
from app.schemas import (
    DailySummaryOut,
    LedgerCustomerRef,
    LedgerEntryOut,
    LedgerOut,
    TopItemOut,
)
from app.services import speak
from app.services.billing import clean_qty, paise_to_rupees


def format_utc_iso(dt: datetime) -> str:
    """Format a naive UTC datetime as ISO-8601 string with Z suffix."""
    return dt.replace(tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_customer_balance_paise(db: Session, customer_id: int) -> int:
    """Calculate customer balance in paise across closed, non-voided transactions."""
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.customer_id == customer_id,
            Transaction.voided.is_(False),
            Transaction.status == "closed",
        )
        .all()
    )
    credit_sum = sum(tx.credit_paise for tx in txs)
    payment_sum = sum(tx.cash_paise for tx in txs if tx.type == "payment")
    return credit_sum - payment_sum


def get_all_customer_balances_paise(db: Session) -> dict[int, int]:
    """Compute balances in paise for all customers in a single query."""
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.customer_id.is_not(None),
            Transaction.voided.is_(False),
            Transaction.status == "closed",
        )
        .all()
    )
    balances: dict[int, int] = defaultdict(int)
    for tx in txs:
        if tx.customer_id is None:
            continue
        balances[tx.customer_id] += tx.credit_paise
        if tx.type == "payment":
            balances[tx.customer_id] -= tx.cash_paise
    return balances


def get_all_customer_sales_stats(db: Session) -> dict[int, dict[str, int]]:
    """Compute closed non-voided sales totals (paise) and bill counts per customer."""
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.customer_id.is_not(None),
            Transaction.voided.is_(False),
            Transaction.status == "closed",
        )
        .all()
    )
    stats: dict[int, dict[str, int]] = defaultdict(
        lambda: {"total_sales_paise": 0, "cash_sales_paise": 0, "bill_count": 0}
    )
    for tx in txs:
        if tx.customer_id is None:
            continue
        if tx.type in {"bill", "credit"}:
            stats[tx.customer_id]["total_sales_paise"] += tx.total_paise
        if tx.type == "bill":
            stats[tx.customer_id]["cash_sales_paise"] += tx.cash_paise
            stats[tx.customer_id]["bill_count"] += 1
    return stats


def _describe_transaction(tx: Transaction) -> str:
    """Build a human-readable description for a ledger row."""
    if tx.type == "bill":
        try:
            lines = json.loads(tx.items_json or "[]")
        except json.JSONDecodeError:
            lines = []
        parts = []
        for line in lines:
            qty_str = str(clean_qty(line.get("qty", 1)))
            unit = line.get("unit", "")
            item_name = line.get("item", "")
            parts.append(f"{qty_str} {unit} {item_name}".strip())
        return ", ".join(parts) if parts else (tx.note or "Bill")
    if tx.type == "credit":
        return tx.note or "Credit added"
    if tx.type == "payment":
        return tx.note or "Payment received"
    return tx.note or tx.type


def get_customer_ledger(db: Session, customer_id: int) -> LedgerOut | None:
    """Return customer ledger entries (oldest to newest) with cumulative running balance."""
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if customer is None:
        return None

    txs = (
        db.query(Transaction)
        .filter(
            Transaction.customer_id == customer_id,
            Transaction.voided.is_(False),
            Transaction.status == "closed",
        )
        .order_by(Transaction.created_at.asc(), Transaction.id.asc())
        .all()
    )

    running_paise = 0
    total_sales_paise = 0
    cash_sales_paise = 0
    entries: list[LedgerEntryOut] = []
    for tx in txs:
        credit_added_paise = tx.credit_paise
        payment_received_paise = tx.cash_paise if tx.type == "payment" else 0
        cash_paid_paise = tx.cash_paise if tx.type == "bill" else 0
        entry_total_paise = tx.total_paise if tx.type in {"bill", "credit"} else tx.cash_paise
        if tx.type in {"bill", "credit"}:
            total_sales_paise += tx.total_paise
        if tx.type == "bill":
            cash_sales_paise += tx.cash_paise

        if tx.type == "payment":
            p_type = "payment"
        elif tx.credit_paise > 0 or tx.note == "credit":
            p_type = "credit"
        else:
            p_type = "cash"

        running_paise += credit_added_paise - payment_received_paise
        entries.append(
            LedgerEntryOut(
                id=tx.id,
                date=format_utc_iso(tx.created_at),
                type=tx.type,
                description=_describe_transaction(tx),
                credit_added=paise_to_rupees(credit_added_paise),
                payment_received=paise_to_rupees(payment_received_paise),
                running_balance=paise_to_rupees(running_paise),
                total=paise_to_rupees(entry_total_paise),
                cash_paid=paise_to_rupees(cash_paid_paise),
                payment_type=p_type,
            )
        )

    return LedgerOut(
        customer=LedgerCustomerRef(id=customer.id, name=customer.name),
        balance=paise_to_rupees(running_paise),
        total_sales=paise_to_rupees(total_sales_paise),
        cash_sales=paise_to_rupees(cash_sales_paise),
        entries=entries,
    )


def get_daily_summary(
    db: Session,
    shop_timezone: str = "Asia/Kolkata",
    reply_lang: str = "hinglish",
) -> DailySummaryOut:
    """Compute today's sales, credit, payments, bill count, and top 3 items."""
    tz = ZoneInfo(shop_timezone)
    now_local = datetime.now(tz)
    today_date = now_local.date()

    start_local = datetime.combine(today_date, time.min, tzinfo=tz)
    end_local = start_local + timedelta(days=1)

    start_utc = start_local.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = end_local.astimezone(timezone.utc).replace(tzinfo=None)

    txs = (
        db.query(Transaction)
        .filter(
            Transaction.voided.is_(False),
            Transaction.status == "closed",
            Transaction.created_at >= start_utc,
            Transaction.created_at < end_utc,
        )
        .all()
    )

    total_sales_paise = sum(tx.total_paise for tx in txs if tx.type in ("bill", "credit"))
    cash_sales_paise = sum(tx.cash_paise for tx in txs if tx.type == "bill")
    credit_given_paise = sum(tx.credit_paise for tx in txs)
    payments_received_paise = sum(tx.cash_paise for tx in txs if tx.type == "payment")
    bill_count = sum(1 for tx in txs if tx.type == "bill")

    item_totals: dict[tuple[str, str], dict[str, object]] = {}
    for tx in txs:
        if tx.type != "bill":
            continue
        try:
            lines = json.loads(tx.items_json or "[]")
        except json.JSONDecodeError:
            lines = []
        for line in lines:
            item_name = str(line.get("item", ""))
            unit = str(line.get("unit", ""))
            qty_dec = Decimal(str(line.get("qty", 0)))
            rev_paise = int(round(float(line.get("line_total", 0)) * 100))
            if "line_total_paise" in line:
                rev_paise = int(line["line_total_paise"])
            key = (item_name, unit)
            if key not in item_totals:
                item_totals[key] = {"qty": Decimal("0"), "revenue_paise": 0}
            item_totals[key]["qty"] = Decimal(item_totals[key]["qty"]) + qty_dec  # type: ignore[arg-type]
            item_totals[key]["revenue_paise"] = int(item_totals[key]["revenue_paise"]) + rev_paise

    sorted_items = sorted(
        item_totals.items(),
        key=lambda kv: int(kv[1]["revenue_paise"]),
        reverse=True,
    )[:3]

    top_items = [
        TopItemOut(
            item=name,
            qty=clean_qty(data["qty"]),  # type: ignore[arg-type]
            unit=unit,
            revenue=paise_to_rupees(int(data["revenue_paise"])),
        )
        for (name, unit), data in sorted_items
    ]

    total_sales = paise_to_rupees(total_sales_paise)
    cash_sales = paise_to_rupees(cash_sales_paise)
    credit_given = paise_to_rupees(credit_given_paise)
    payments_received = paise_to_rupees(payments_received_paise)
    top_item_name = top_items[0].item if top_items else None

    return DailySummaryOut(
        date=today_date.isoformat(),
        total_sales=total_sales,
        cash_sales=cash_sales,
        credit_given=credit_given,
        payments_received=payments_received,
        bill_count=bill_count,
        top_items=top_items,
        speak_text=speak.speak_summary(
            total_sales=total_sales,
            credit_given=credit_given,
            payments_received=payments_received,
            top_item=top_item_name,
            lang=reply_lang,
        ),
    )
