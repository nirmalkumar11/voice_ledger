"""SQLAlchemy ORM models for Awaaz Khata."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    """Return current UTC timestamp without tzinfo for consistent SQLite storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CatalogItem(Base):
    """Shop catalog product with normalized unit, price in paise, and aliases."""

    __tablename__ = "catalog_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    aliases: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    unit: Mapped[str] = mapped_column(String, nullable=False)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    added_by_voice: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Customer(Base):
    """Shop customer with optional phone and fuzzy-match aliases."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False, index=True)
    aliases: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    phone: Mapped[str | None] = mapped_column(String, nullable=True)

    transactions: Mapped[list[Transaction]] = relationship(back_populates="customer")


class Transaction(Base):
    """Confirmed bill, flat credit, or payment transaction."""

    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True, index=True
    )
    type: Mapped[str] = mapped_column(String, nullable=False)  # bill | credit | payment
    items_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cash_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    credit_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="closed")  # open | closed
    transcript_log: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    voided: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    replaces_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("transactions.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    customer: Mapped[Customer | None] = relationship(back_populates="transactions")
    bill_items: Mapped[list[TransactionItem]] = relationship(
        back_populates="transaction",
        cascade="all, delete-orphan",
    )


class TransactionItem(Base):
    """Normalized bill line item indexed by bill, customer, and catalog product."""

    __tablename__ = "transaction_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    transaction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), nullable=True, index=True
    )
    catalog_item_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("catalog_items.id"), nullable=True, index=True
    )
    item_name: Mapped[str] = mapped_column(String, nullable=False, index=True)
    qty: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    unit: Mapped[str] = mapped_column(String, nullable=False)
    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    spoken_transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    transaction: Mapped[Transaction] = relationship(back_populates="bill_items")


class PendingAction(Base):
    """Temporary unconfirmed or clarification-pending dialogue state."""

    __tablename__ = "pending_actions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    status: Mapped[str] = mapped_column(String, nullable=False)
    draft_json: Mapped[str] = mapped_column(Text, nullable=False)
    clarification_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    transaction_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("transactions.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
