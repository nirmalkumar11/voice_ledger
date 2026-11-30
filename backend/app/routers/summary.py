"""Daily summary and transaction listing endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Customer, Transaction
from app.schemas import DailySummaryOut, ReplyLang, TransactionListItemOut
from app.services import billing, ledger

router = APIRouter(prefix="/api", tags=["summary"])


@router.get("/summary/today", response_model=DailySummaryOut)
def get_today_summary(
    reply_lang: ReplyLang = "hinglish",
    db: Session = Depends(get_db),
) -> DailySummaryOut:
    """Return today's sales, credit, payments, and top items summary."""
    settings = get_settings()
    return ledger.get_daily_summary(db, settings.shop_timezone, reply_lang=reply_lang)


@router.get("/transactions", response_model=list[TransactionListItemOut])
def list_transactions(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[TransactionListItemOut]:
    """Return latest transactions ordered newest first."""
    txs = (
        db.query(Transaction)
        .filter(Transaction.status == "closed")
        .order_by(Transaction.created_at.desc(), Transaction.id.desc())
        .limit(limit)
        .all()
    )
    customer_ids = {tx.customer_id for tx in txs if tx.customer_id is not None}
    customers_map: dict[int, str] = {}
    if customer_ids:
        rows = db.query(Customer).filter(Customer.id.in_(customer_ids)).all()
        customers_map = {c.id: c.name for c in rows}

    return [
        TransactionListItemOut(
            id=tx.id,
            customer_id=tx.customer_id,
            customer_name=customers_map.get(tx.customer_id) if tx.customer_id else None,
            type=tx.type,
            total=billing.paise_to_rupees(tx.total_paise),
            cash=billing.paise_to_rupees(tx.cash_paise),
            credit=billing.paise_to_rupees(tx.credit_paise),
            voided=tx.voided,
            created_at=ledger.format_utc_iso(tx.created_at),
        )
        for tx in txs
    ]
