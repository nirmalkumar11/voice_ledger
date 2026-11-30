"""Relational bill session, editing, product-wise sales, and analytics service."""

from __future__ import annotations

import json
import re
import uuid
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any, Sequence
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, func, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.models import CatalogItem, Customer, PendingAction, Transaction, TransactionItem, utcnow
from app.schemas import (
    AnalyticsKPIs,
    BillDetailOut,
    BillItemInput,
    BillItemOut,
    BillUpdateRequest,
    CustomerProductSaleOut,
    DailySeriesPoint,
    PaymentMixOut,
    ProductBillBreakdown,
    ProductCustomerBreakdown,
    ProductSalesOut,
    SalesAnalyticsOut,
    TopCustomerAnalytics,
    TopItemOut,
    TopProductAnalytics,
)
from app.services import billing, ledger, matcher, numbers, parser_service, speak, units

_CLOSE_BILL_PHRASES = {
    "close bill",
    "bill close",
    "bill close karo",
    "bill band karo",
    "save bill",
    "bill save karo",
    "finish bill",
    "bill complete",
    "बिल बंद करो",
    "बिल सेव करो",
    "बिल क्लोज करो",
}


class BillNotFoundError(Exception):
    """Raised when a bill ID does not exist."""


class BillValidationError(Exception):
    """Raised when a bill operation violates business rules."""


def ensure_schema_and_backfill(engine: Engine, session_factory: sessionmaker[Session]) -> None:
    """Safely migrate existing SQLite transactions table and backfill transaction_items."""
    insp = inspect(engine)
    if "transactions" in insp.get_table_names():
        cols = {col["name"] for col in insp.get_columns("transactions")}
        with engine.begin() as conn:
            if "status" not in cols:
                conn.execute(
                    text("ALTER TABLE transactions ADD COLUMN status VARCHAR NOT NULL DEFAULT 'closed'")
                )
            if "transcript_log" not in cols:
                conn.execute(
                    text("ALTER TABLE transactions ADD COLUMN transcript_log TEXT NOT NULL DEFAULT '[]'")
                )

    with session_factory() as db:
        bills = db.query(Transaction).filter(Transaction.type == "bill").all()
        changed = False
        for tx in bills:
            existing_count = (
                db.query(TransactionItem)
                .filter(TransactionItem.transaction_id == tx.id)
                .count()
            )
            if existing_count == 0 and tx.items_json and tx.items_json != "[]":
                sync_transaction_items(db, tx)
                changed = True
        if changed:
            db.commit()


def _parse_items_json(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def _parse_transcript_log(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return [str(x) for x in data] if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def sync_transaction_items(db: Session, tx: Transaction) -> None:
    """Keep relational transaction_items rows synchronized with a bill transaction."""
    if tx.type != "bill":
        return

    db.query(TransactionItem).filter(TransactionItem.transaction_id == tx.id).delete()
    lines = _parse_items_json(tx.items_json)
    if not lines:
        return

    catalog_by_name = {
        c.name.lower(): c for c in db.query(CatalogItem).all()
    }

    for line in lines:
        item_name = str(line.get("item") or "").strip()
        if not item_name:
            continue
        item_id = line.get("item_id")
        if item_id is None and item_name.lower() in catalog_by_name:
            item_id = catalog_by_name[item_name.lower()].id

        qty_val = float(line.get("qty", 1))
        unit_str = str(line.get("unit") or "piece")
        unit_price_paise = (
            int(line["unit_price_paise"])
            if "unit_price_paise" in line
            else billing.rupees_to_paise(line.get("unit_price", 0))
        )
        line_total_paise = (
            int(line["line_total_paise"])
            if "line_total_paise" in line
            else billing.rupees_to_paise(line.get("line_total", 0))
        )

        db.add(
            TransactionItem(
                transaction_id=tx.id,
                customer_id=tx.customer_id,
                catalog_item_id=int(item_id) if item_id is not None else None,
                item_name=item_name,
                qty=qty_val,
                unit=unit_str,
                unit_price_paise=unit_price_paise,
                line_total_paise=line_total_paise,
                spoken_transcript=line.get("spoken_transcript"),
                created_at=tx.created_at or utcnow(),
            )
        )


def _recompute_bill(
    db: Session,
    tx: Transaction,
    lines: list[dict[str, Any]],
    payment_type: str,
) -> None:
    """Recompute line totals and bill totals in paise and sync relational rows."""
    line_paise_list = [int(line["line_total_paise"]) for line in lines]
    total_paise = billing.calc_bill_total_paise(line_paise_list)
    total_p, cash_p, credit_p = billing.compute_transaction_split(
        "bill", payment_type, total_paise
    )
    tx.items_json = json.dumps(lines, ensure_ascii=False)
    tx.total_paise = total_p
    tx.cash_paise = cash_p
    tx.credit_paise = credit_p
    db.flush()
    sync_transaction_items(db, tx)


def _serialize_bill(db: Session, tx: Transaction) -> BillDetailOut:
    cust_name: str | None = None
    if tx.customer_id is not None:
        cust = db.query(Customer).filter(Customer.id == tx.customer_id).first()
        cust_name = cust.name if cust else None

    payment_type = "credit" if tx.credit_paise > 0 or tx.note == "credit" else "cash"
    rel_rows = (
        db.query(TransactionItem)
        .filter(TransactionItem.transaction_id == tx.id)
        .order_by(TransactionItem.id.asc())
        .all()
    )

    items_out: list[BillItemOut] = []
    if rel_rows:
        for r in rel_rows:
            items_out.append(
                BillItemOut(
                    id=r.id,
                    catalog_item_id=r.catalog_item_id,
                    item=r.item_name,
                    qty=billing.clean_qty(r.qty),
                    unit=r.unit,
                    unit_price=billing.paise_to_rupees(r.unit_price_paise),
                    line_total=billing.paise_to_rupees(r.line_total_paise),
                    spoken_transcript=r.spoken_transcript,
                )
            )
    else:
        for line in _parse_items_json(tx.items_json):
            items_out.append(
                BillItemOut(
                    id=None,
                    catalog_item_id=line.get("item_id"),
                    item=str(line.get("item", "")),
                    qty=billing.clean_qty(line.get("qty", 1)),
                    unit=str(line.get("unit", "piece")),
                    unit_price=line.get("unit_price", 0),
                    line_total=line.get("line_total", 0),
                    spoken_transcript=line.get("spoken_transcript"),
                )
            )

    return BillDetailOut(
        id=tx.id,
        status=tx.status or "closed",
        customer_id=tx.customer_id,
        customer_name=cust_name,
        payment_type=payment_type,  # type: ignore[arg-type]
        items=items_out,
        total=billing.paise_to_rupees(tx.total_paise),
        cash=billing.paise_to_rupees(tx.cash_paise),
        credit=billing.paise_to_rupees(tx.credit_paise),
        voided=tx.voided,
        transcript_log=_parse_transcript_log(tx.transcript_log),
        created_at=ledger.format_utc_iso(tx.created_at),
    )


def _resolve_or_create_customer(
    db: Session,
    customer_id: int | None,
    customer_name: str | None,
) -> Customer | None:
    if customer_id is not None:
        return db.query(Customer).filter(Customer.id == customer_id).first()
    if customer_name and customer_name.strip():
        clean = customer_name.strip()
        customers = db.query(Customer).all()
        res = matcher.match_customer(clean, customers, threshold=85)
        if res.status == "matched" and res.customer is not None:
            return res.customer
        cust = Customer(
            name=clean,
            aliases=json.dumps([clean.lower()], ensure_ascii=False),
            phone=None,
        )
        db.add(cust)
        db.flush()
        return cust
    return None


def open_bill(
    db: Session,
    *,
    customer_id: int | None = None,
    customer_name: str | None = None,
    payment_type: str = "cash",
) -> BillDetailOut:
    """Create a new open bill draft session in the database."""
    cust = _resolve_or_create_customer(db, customer_id, customer_name)
    tx = Transaction(
        customer_id=cust.id if cust else None,
        type="bill",
        status="open",
        items_json="[]",
        transcript_log="[]",
        total_paise=0,
        cash_paise=0,
        credit_paise=0,
        note=payment_type,
        voided=False,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return _serialize_bill(db, tx)


def get_bill_detail(db: Session, bill_id: int) -> BillDetailOut:
    """Fetch a single bill by ID."""
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == bill_id, Transaction.type == "bill")
        .first()
    )
    if tx is None:
        raise BillNotFoundError(f"Bill {bill_id} not found.")
    return _serialize_bill(db, tx)


def list_bills(
    db: Session,
    *,
    status_filter: str = "all",
    customer_id: int | None = None,
    limit: int = 100,
) -> list[BillDetailOut]:
    """List bills newest first, optionally filtered by status or customer."""
    q = db.query(Transaction).filter(Transaction.type == "bill", Transaction.voided.is_(False))
    if status_filter in {"open", "closed"}:
        q = q.filter(Transaction.status == status_filter)
    if customer_id is not None:
        q = q.filter(Transaction.customer_id == customer_id)

    txs = q.order_by(Transaction.created_at.desc(), Transaction.id.desc()).limit(limit).all()
    return [_serialize_bill(db, tx) for tx in txs]


def _merge_catalog_item_into_lines(
    lines: list[dict[str, Any]],
    cat_item: CatalogItem,
    qty_in_cat_unit: Decimal,
    spoken_transcript: str | None = None,
) -> list[dict[str, Any]]:
    """Add or accumulate a resolved catalog item into bill lines."""
    updated = [dict(line) for line in lines]
    existing_idx: int | None = None
    for idx, line in enumerate(updated):
        if line.get("item_id") == cat_item.id:
            existing_idx = idx
            break

    if existing_idx is not None:
        prev_qty = Decimal(str(updated[existing_idx].get("qty", 0)))
        new_qty = prev_qty + qty_in_cat_unit
        line_paise = billing.calc_line_total_paise(new_qty, cat_item.price_paise)
        updated[existing_idx]["qty"] = billing.clean_qty(new_qty)
        updated[existing_idx]["unit"] = cat_item.unit
        updated[existing_idx]["unit_price"] = billing.paise_to_rupees(cat_item.price_paise)
        updated[existing_idx]["unit_price_paise"] = cat_item.price_paise
        updated[existing_idx]["line_total"] = billing.paise_to_rupees(line_paise)
        updated[existing_idx]["line_total_paise"] = line_paise
        if spoken_transcript:
            prev_t = updated[existing_idx].get("spoken_transcript")
            updated[existing_idx]["spoken_transcript"] = (
                f"{prev_t}; {spoken_transcript}" if prev_t else spoken_transcript
            )
    else:
        line_paise = billing.calc_line_total_paise(qty_in_cat_unit, cat_item.price_paise)
        updated.append(
            {
                "item_id": cat_item.id,
                "item": cat_item.name,
                "qty": billing.clean_qty(qty_in_cat_unit),
                "unit": cat_item.unit,
                "unit_price": billing.paise_to_rupees(cat_item.price_paise),
                "unit_price_paise": cat_item.price_paise,
                "line_total": billing.paise_to_rupees(line_paise),
                "line_total_paise": line_paise,
                "spoken_transcript": spoken_transcript,
            }
        )
    return updated


def add_manual_item_to_bill(
    db: Session,
    bill_id: int,
    item_in: BillItemInput,
    spoken_transcript: str | None = None,
) -> BillDetailOut:
    """Add a product manually (from catalog or custom price) to an open or closed bill."""
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == bill_id, Transaction.type == "bill")
        .first()
    )
    if tx is None:
        raise BillNotFoundError(f"Bill {bill_id} not found.")
    if tx.voided:
        raise BillValidationError("Cannot edit a voided bill.")

    cat_item: CatalogItem | None = None
    if item_in.catalog_item_id is not None:
        cat_item = db.query(CatalogItem).filter(CatalogItem.id == item_in.catalog_item_id).first()
    if cat_item is None and item_in.item_name:
        catalog = db.query(CatalogItem).all()
        hit = matcher.match_item(item_in.item_name.strip(), catalog, threshold=85)
        cat_item = hit.item

    if cat_item is None:
        if not item_in.item_name or item_in.price is None:
            raise BillValidationError("Unknown product requires name and price.")
        clean_name = item_in.item_name.strip()
        norm_unit = units.normalize_unit(item_in.unit) or "piece"
        cat_item = CatalogItem(
            name=clean_name,
            aliases=json.dumps([clean_name.lower()], ensure_ascii=False),
            unit=norm_unit,
            price_paise=billing.rupees_to_paise(item_in.price),
            added_by_voice=False,
        )
        db.add(cat_item)
        db.flush()

    qty_dec = Decimal(str(item_in.qty))
    conv_qty, _ = units.convert_to_catalog_unit(qty_dec, item_in.unit, cat_item.unit)
    lines = _parse_items_json(tx.items_json)
    lines = _merge_catalog_item_into_lines(lines, cat_item, conv_qty, spoken_transcript)

    payment_type = "credit" if tx.credit_paise > 0 or tx.note == "credit" else "cash"
    _recompute_bill(db, tx, lines, payment_type)
    db.commit()
    db.refresh(tx)
    return _serialize_bill(db, tx)


def update_bill(
    db: Session,
    bill_id: int,
    payload: BillUpdateRequest,
) -> BillDetailOut:
    """Update customer, payment_type, items, or voided status of any bill."""
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == bill_id, Transaction.type == "bill")
        .first()
    )
    if tx is None:
        raise BillNotFoundError(f"Bill {bill_id} not found.")

    if payload.voided is not None:
        tx.voided = payload.voided

    if payload.clear_customer:
        tx.customer_id = None
    elif payload.customer_id is not None or (payload.customer_name and payload.customer_name.strip()):
        cust = _resolve_or_create_customer(db, payload.customer_id, payload.customer_name)
        tx.customer_id = cust.id if cust else None

    payment_type = payload.payment_type or (
        "credit" if tx.credit_paise > 0 or tx.note == "credit" else "cash"
    )
    tx.note = payment_type

    if payload.items is not None:
        new_lines: list[dict[str, Any]] = []
        catalog = db.query(CatalogItem).all()
        for item_in in payload.items:
            cat_item: CatalogItem | None = None
            if item_in.catalog_item_id is not None:
                cat_item = (
                    db.query(CatalogItem)
                    .filter(CatalogItem.id == item_in.catalog_item_id)
                    .first()
                )
            if cat_item is None and item_in.item_name:
                hit = matcher.match_item(item_in.item_name.strip(), catalog, threshold=85)
                cat_item = hit.item

            if cat_item is None:
                if not item_in.item_name or item_in.price is None:
                    raise BillValidationError("Unknown product requires name and price.")
                clean_name = item_in.item_name.strip()
                norm_unit = units.normalize_unit(item_in.unit) or "piece"
                cat_item = CatalogItem(
                    name=clean_name,
                    aliases=json.dumps([clean_name.lower()], ensure_ascii=False),
                    unit=norm_unit,
                    price_paise=billing.rupees_to_paise(item_in.price),
                    added_by_voice=False,
                )
                db.add(cat_item)
                db.flush()
                catalog.append(cat_item)

            qty_dec = Decimal(str(item_in.qty))
            conv_qty, _ = units.convert_to_catalog_unit(qty_dec, item_in.unit, cat_item.unit)
            new_lines = _merge_catalog_item_into_lines(new_lines, cat_item, conv_qty)
    else:
        new_lines = _parse_items_json(tx.items_json)

    _recompute_bill(db, tx, new_lines, payment_type)
    db.commit()
    db.refresh(tx)
    return _serialize_bill(db, tx)


def close_bill(
    db: Session,
    bill_id: int,
    *,
    reply_lang: str = "hinglish",
) -> dict[str, Any]:
    """Finalize an open bill, computing final total across all products."""
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == bill_id, Transaction.type == "bill")
        .first()
    )
    if tx is None:
        raise BillNotFoundError(f"Bill {bill_id} not found.")
    if tx.voided:
        raise BillValidationError("Cannot close a voided bill.")

    lines = _parse_items_json(tx.items_json)
    if not lines:
        raise BillValidationError("Bill mein kam se kam ek product hona chahiye.")

    payment_type = "credit" if tx.credit_paise > 0 or tx.note == "credit" else "cash"
    tx.status = "closed"
    _recompute_bill(db, tx, lines, payment_type)
    db.commit()
    db.refresh(tx)

    bill_out = _serialize_bill(db, tx)
    total_str = str(bill_out.total)
    if reply_lang == "en":
        speak_text = f"Bill saved. Total is {total_str} rupees."
    else:
        speak_text = f"Bill save ho gaya. Total {total_str} rupaye."

    return {
        "status": "closed",
        "bill": bill_out.model_dump(),
        "speak_text": speak_text,
    }


def discard_bill(db: Session, bill_id: int) -> dict[str, Any]:
    """Delete an open bill draft without saving."""
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == bill_id, Transaction.type == "bill")
        .first()
    )
    if tx is None:
        raise BillNotFoundError(f"Bill {bill_id} not found.")
    if tx.status != "open":
        raise BillValidationError("Only open draft bills can be discarded.")

    db.query(TransactionItem).filter(TransactionItem.transaction_id == tx.id).delete()
    db.delete(tx)
    db.commit()
    return {"status": "discarded", "speak_text": "Open bill cancel kar diya."}


_NON_CUSTOMER_PHRASES = {
    "haan",
    "ha",
    "han",
    "haa",
    "haan ji",
    "ha ji",
    "hanji",
    "yes",
    "yeah",
    "ok",
    "okay",
    "okey",
    "sahi",
    "theek",
    "thik",
    "theek hai",
    "kar do",
    "nahi",
    "nahin",
    "no",
    "cancel",
    "rehne do",
    "mat karo",
    "chhodo",
    "save",
    "confirm",
    "close",
    "done",
    "finish",
    "stop",
    "hello",
    "hi",
    "hey",
    "thanks",
    "thank you",
    "cash",
    "nagad",
    "nakad",
    "udhaar",
    "udhar",
    "credit",
    "khate",
    "khata",
    "aaj",
    "today",
    "summary",
    "hisaab",
    "hisab",
    "bill",
    "open",
    "new",
    "clear",
    "walk in",
    "walkin",
    "me",
    "he",
    "she",
    "it",
    "they",
    "we",
    "i",
    "you",
    "him",
    "her",
    "them",
    "us",
    "his",
    "hers",
    "their",
    "our",
    "my",
    "your",
    "this",
    "that",
    "these",
    "those",
    "someone",
    "somebody",
    "anyone",
    "anybody",
    "everyone",
    "nobody",
    "same",
    "same customer",
    "next",
    "another",
    "other",
    "the",
    "a",
    "an",
    "shop",
    "the shop",
    "store",
    "the store",
    "kirana",
    "shopkeeper",
    "owner",
    "customer",
    "the customer",
    "buyer",
    "the buyer",
    "client",
    "person",
    "man",
    "woman",
    "guy",
    "boy",
    "girl",
    "sir",
    "madam",
    "bhai",
    "bhaiya",
    "didi",
    "add",
    "give",
    "want",
    "need",
    "buy",
    "buys",
    "bought",
    "take",
    "takes",
    "took",
    "order",
    "ordered",
    "get",
    "put",
    "send",
    "please",
    "item",
    "items",
    "product",
    "products",
    "woh",
    "wo",
    "wah",
    "yeh",
    "ye",
    "yah",
    "unka",
    "unki",
    "unke",
    "unhe",
    "unhone",
    "uska",
    "uski",
    "uske",
    "use",
    "usne",
    "iska",
    "iski",
    "iske",
    "ise",
    "isne",
    "inhone",
    "apna",
    "apne",
    "mera",
    "meri",
    "mere",
    "hum",
    "aap",
    "tum",
    "koi",
    "wahi",
    "vahi",
    "dukaan",
    "dukan",
    "grahak",
    "वह",
    "यह",
    "वो",
    "ये",
    "उसने",
    "उन्होंने",
    "उसका",
    "उनका",
    "ग्राहक",
    "दुकान",
    "वही",
    "हाँ",
    "हां",
    "नहीं",
    "नही",
    "ठीक",
    "ठीक है",
    "ओके",
}

_PRONOUN_STARTERS = {
    "he",
    "she",
    "it",
    "they",
    "we",
    "i",
    "you",
    "him",
    "her",
    "them",
    "us",
    "this",
    "that",
    "these",
    "those",
    "someone",
    "somebody",
    "anyone",
    "anybody",
    "everyone",
    "nobody",
    "woh",
    "wo",
    "yeh",
    "ye",
    "usne",
    "unhone",
    "वह",
    "यह",
    "वो",
    "ये",
    "उसने",
    "उन्होंने",
}


def _clean_spoken_customer_name(raw: str) -> str:
    """Strip punctuation and wrapper phrases (e.g. 'for Nirmal.', 'Customer Ramesh ko') from a spoken name."""
    text = re.sub(r"[.,?!।|;:\"'()\[\]{}₹]+", " ", raw or "")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""

    # Strip common English/Hinglish prefixes around customer names
    text = re.sub(
        r"^(?:my customer name is|customer name is|customer name|my name is|name is|"
        r"select customer|add customer|set customer|customer|naam|name|select|for|to)\s+",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()

    # Strip leading articles / honorific noise if left over
    text = re.sub(r"^(?:the|a|an)\s+", "", text, flags=re.IGNORECASE).strip()

    # Strip trailing postpositions / payment modifiers
    text = re.sub(
        r"\s+(?:ke liye|ke naam|ko|ke|ka|ki|se|udhaar|udhar|credit|cash|nagad|nakad|को|के|का|की|से)$",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()

    if not text:
        return ""
    if all(ord(ch) < 128 for ch in text):
        return " ".join(part.capitalize() for part in text.split())
    return text


def _is_plausible_customer_name(
    candidate: str,
    catalog: Sequence[CatalogItem],
    customers: Sequence[Customer],
    threshold: int,
) -> bool:
    """Return True if candidate looks like a person/customer name rather than a pronoun, command, or item."""
    if not candidate or len(candidate) < 2 or len(candidate) > 50:
        return False
    if any(ch.isdigit() for ch in candidate):
        return False
    if not any(ch.isalpha() for ch in candidate):
        return False

    words = candidate.lower().split()
    if not words or len(words) > 4:
        return False
    if candidate.lower() in _NON_CUSTOMER_PHRASES or all(w in _NON_CUSTOMER_PHRASES for w in words):
        return False
    if words[0] in _PRONOUN_STARTERS:
        return False
    if any(units.is_unit_token(w) or numbers.parse_number_tokens([w], 0)[0] is not None for w in words):
        return False

    # If it directly matches an existing customer, allow it even if it overlaps a word
    cust_hit = matcher.match_customer(candidate, customers, threshold=threshold)
    if cust_hit.status in {"matched", "ambiguous"}:
        return True

    # Otherwise ensure it's not a catalog item name
    if matcher.match_item(candidate, catalog, threshold=max(threshold, 85)).item is not None:
        return False
    return True


def _extract_customer_for_open_bill(
    clean_t: str,
    parsed_customer: str | None,
    parsed_intent: str,
    has_items: bool,
    catalog: Sequence[CatalogItem],
    customers: Sequence[Customer],
    threshold: int,
) -> str | None:
    """Extract a spoken customer name for an open bill, handling standalone names and English phrasing."""
    if parsed_customer:
        cleaned = _clean_spoken_customer_name(parsed_customer)
        if cleaned and _is_plausible_customer_name(cleaned, catalog, customers, threshold):
            return cleaned
        return None

    # Standalone name or 'name + udhaar/cash' with no items
    if not has_items and parsed_intent in {"unknown", "query_balance"}:
        cand = _clean_spoken_customer_name(clean_t)
        if _is_plausible_customer_name(cand, catalog, customers, threshold):
            return cand

    # Items were spoken without rule_parser/LLM picking up an unknown English customer (e.g. '2 kg rice for Nirmal.')
    if has_items:
        m_for = re.search(
            r"\b(?:for|to)\s+([a-zA-Z\u0900-\u097F]+(?:\s+[a-zA-Z\u0900-\u097F]+){0,2})\s*[.?!।]*$",
            clean_t,
            flags=re.IGNORECASE,
        )
        if m_for:
            cand = _clean_spoken_customer_name(m_for.group(1))
            if _is_plausible_customer_name(cand, catalog, customers, threshold):
                return cand

        m_buys = re.match(
            r"^\s*([a-zA-Z\u0900-\u097F]+(?:\s+[a-zA-Z\u0900-\u097F]+){0,2})\s+"
            r"(?:buys?|bought|wants?|needs?|takes?|took|ordered)\b",
            clean_t,
            flags=re.IGNORECASE,
        )
        if m_buys:
            cand = _clean_spoken_customer_name(m_buys.group(1))
            if _is_plausible_customer_name(cand, catalog, customers, threshold):
                return cand

    return None


def _format_added_speak(
    added_names: list[str],
    total_rupees: int | float,
    reply_lang: str,
    *,
    selected_customer_name: str | None = None,
    customer_created: bool = False,
) -> str:
    joined = ", ".join(added_names)
    if reply_lang == "en":
        if added_names:
            return f"Added {joined}. Bill total is {total_rupees} rupees."
        if selected_customer_name:
            if customer_created:
                return f"Created and selected customer {selected_customer_name}."
            return f"Selected customer {selected_customer_name}."
        return f"Updated bill. Total is {total_rupees} rupees."
    if added_names:
        return f"{joined} add ho gaya. Bill total {total_rupees} rupaye."
    if selected_customer_name:
        if customer_created:
            return f"Naya customer {selected_customer_name} ban gaya aur select ho gaya."
        return f"Customer {selected_customer_name} select ho gaya."
    return f"Bill update ho gaya. Total {total_rupees} rupaye."


def speak_into_bill(
    db: Session,
    bill_id: int,
    transcript: str,
    *,
    reply_lang: str = "hinglish",
    pending_id: str | None = None,
    settings: Settings,
) -> dict[str, Any]:
    """Transcribe/parse spoken command and append products or updates to an open or editable bill."""
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == bill_id, Transaction.type == "bill")
        .first()
    )
    if tx is None:
        raise BillNotFoundError(f"Bill {bill_id} not found.")
    if tx.voided:
        raise BillValidationError("Cannot modify a voided bill.")

    clean_t = transcript.strip()
    if not clean_t:
        return {
            "status": "error",
            "code": "invalid_input",
            "message": "Transcript cannot be empty.",
            "speak_text": speak.speak_error("unknown_intent", lang=reply_lang),
        }

    catalog = db.query(CatalogItem).all()
    customers = db.query(Customer).all()

    # Handle in-progress clarification for this bill session FIRST
    if pending_id:
        pending = db.query(PendingAction).filter(PendingAction.id == pending_id).first()
        if pending and pending.status == "awaiting_clarification":
            if pending.expires_at < utcnow():
                pending.status = "expired"
                db.commit()
            else:
                draft = json.loads(pending.draft_json)
                clar = json.loads(pending.clarification_json or "{}")
                if draft.get("bill_id") == bill_id:
                    norm_ans = re.sub(r"[.,?!।|;:\"'()\[\]{}]+", " ", clean_t.lower()).strip()
                    if norm_ans in {
                        "nahi", "nahin", "no", "cancel", "rehne do", "mat karo", "chhodo",
                        "नहीं", "नही", "ना", "रहने दो", "मत करो", "कैंसिल", "छोड़ो",
                    }:
                        pending.status = "cancelled"
                        db.commit()
                        db.refresh(tx)
                        return {
                            "status": "ok",
                            "bill": _serialize_bill(db, tx).model_dump(),
                            "added": [],
                            "speak_text": speak.speak_cancelled(reply_lang),
                        }
                    return _resolve_bill_clarification(
                        db, tx, pending, draft, clar, clean_t, reply_lang, settings
                    )

    # Voice shortcut to close an open bill
    if tx.status == "open" and clean_t.lower() in _CLOSE_BILL_PHRASES:
        try:
            return close_bill(db, bill_id, reply_lang=reply_lang)
        except BillValidationError as exc:
            return {
                "status": "error",
                "code": "empty_bill",
                "message": str(exc),
                "speak_text": "Pehle koi product boliye.",
            }

    parsed, parser_used = parser_service.parse_transcript(
        clean_t,
        catalog,
        customers,
        has_pending=False,
        settings=settings,
    )

    lines = _parse_items_json(tx.items_json)
    payment_type = "credit" if tx.credit_paise > 0 or tx.note == "credit" else "cash"
    warnings: list[str] = []

    lower_words = set(re.sub(r"[.,?!।|;:\"'()\[\]{}]+", " ", clean_t.lower()).split())
    explicit_cash = bool(lower_words & {"cash", "nagad", "nakad", "कैश", "नकद"})
    explicit_credit = bool(
        lower_words & {"udhaar", "udhar", "credit", "khate", "khata", "उधार", "क्रेडिट", "खाते", "खाता"}
    )
    if parsed.payment_type == "credit" or explicit_credit:
        payment_type = "credit"
        tx.note = "credit"
    elif explicit_cash:
        payment_type = "cash"
        tx.note = "cash"

    # Extract spoken customer name (handles standalone names, existing or new, and English phrases)
    resolved_customer_query = _extract_customer_for_open_bill(
        clean_t,
        parsed.customer,
        parsed.intent,
        bool(parsed.items),
        catalog,
        customers,
        settings.fuzzy_threshold,
    )

    selected_customer_name: str | None = None
    customer_created = False

    # Resolve existing customer or create & select a new customer
    if resolved_customer_query:
        res = matcher.match_customer(resolved_customer_query, customers, threshold=settings.fuzzy_threshold)
        if res.status == "matched" and res.customer is not None:
            tx.customer_id = res.customer.id
            selected_customer_name = res.customer.name
        elif res.status == "ambiguous":
            options = [c.name for c in res.candidates]
            question = speak.speak_customer_choice(options, lang=reply_lang)
            return _save_bill_clarification(
                db,
                {
                    "bill_id": bill_id,
                    "transcript": clean_t,
                    "items": [i.model_dump() for i in parsed.items],
                    "payment_type": payment_type,
                },
                {"type": "customer_choice", "question": question, "options": options},
                settings,
            )
        else:
            display_name = _clean_spoken_customer_name(resolved_customer_query) or resolved_customer_query.strip()
            new_cust = Customer(
                name=display_name,
                aliases=json.dumps([display_name.lower()], ensure_ascii=False),
                phone=None,
            )
            db.add(new_cust)
            db.flush()
            tx.customer_id = new_cust.id
            selected_customer_name = new_cust.name
            customer_created = True

    # If no items parsed AND no customer change AND no payment change -> unknown
    if (
        not parsed.items
        and not resolved_customer_query
        and parsed.payment_type is None
        and not explicit_cash
        and not explicit_credit
    ):
        return {
            "status": "error",
            "code": "unknown_intent",
            "message": "Could not understand product or customer.",
            "speak_text": speak.speak_error("unknown_intent", lang=reply_lang),
        }

    added_names: list[str] = []
    unresolved_items: list[dict[str, Any]] = []
    for idx, item in enumerate(parsed.items):
        item_name = (item.name or "").strip()
        if not item_name:
            continue
        hit = matcher.match_item(item_name, catalog, threshold=settings.fuzzy_threshold)
        if hit.item is None:
            unresolved_items.append({"index": idx, "item": item.model_dump()})
            continue

        cat_item = hit.item
        qty_dec = Decimal(str(item.qty if item.qty is not None else 1))
        conv_qty, mismatch = units.convert_to_catalog_unit(
            qty_dec, item.unit, cat_item.unit
        )
        if mismatch and "unit_mismatch" not in warnings:
            warnings.append("unit_mismatch")

        lines = _merge_catalog_item_into_lines(lines, cat_item, conv_qty, clean_t)
        added_names.append(f"{billing.clean_qty(conv_qty)} {speak.format_unit_word(cat_item.unit)} {cat_item.name}")

    # Persist whatever resolved so far
    log = _parse_transcript_log(tx.transcript_log)
    log.append(clean_t)
    tx.transcript_log = json.dumps(log, ensure_ascii=False)
    _recompute_bill(db, tx, lines, payment_type)
    db.commit()

    # If an unknown item needs price clarification, ask now
    if unresolved_items:
        first_item = unresolved_items[0]["item"]
        disp_name = (first_item.get("name") or "Item").strip()
        question = speak.speak_item_price_question(disp_name, lang=reply_lang)
        return _save_bill_clarification(
            db,
            {
                "bill_id": bill_id,
                "transcript": clean_t,
                "pending_items": [u["item"] for u in unresolved_items],
                "payment_type": payment_type,
            },
            {"type": "item_price", "question": question, "options": None},
            settings,
            bill=_serialize_bill(db, tx).model_dump(),
        )

    db.refresh(tx)
    bill_out = _serialize_bill(db, tx)
    return {
        "status": "ok",
        "bill": bill_out.model_dump(),
        "added": added_names,
        "warnings": warnings,
        "parser_used": parser_used,
        "speak_text": _format_added_speak(
            added_names,
            bill_out.total,
            reply_lang,
            selected_customer_name=selected_customer_name,
            customer_created=customer_created,
        ),
    }


def _save_bill_clarification(
    db: Session,
    draft: dict[str, Any],
    clarification: dict[str, Any],
    settings: Settings,
    *,
    bill: dict[str, Any] | None = None,
) -> dict[str, Any]:
    pending = PendingAction(
        id=f"b_{uuid.uuid4().hex[:6]}",
        status="awaiting_clarification",
        draft_json=json.dumps(draft, ensure_ascii=False),
        clarification_json=json.dumps(clarification, ensure_ascii=False),
        expires_at=utcnow() + timedelta(minutes=settings.pending_ttl_minutes),
    )
    db.add(pending)
    db.commit()
    resp: dict[str, Any] = {
        "status": "needs_clarification",
        "pending_id": pending.id,
        "question": clarification["question"],
        "speak_text": clarification["question"],
        "options": clarification.get("options"),
    }
    if bill is not None:
        resp["bill"] = bill
    return resp


def _resolve_bill_clarification(
    db: Session,
    tx: Transaction,
    pending: PendingAction,
    draft: dict[str, Any],
    clar: dict[str, Any],
    answer_text: str,
    reply_lang: str,
    settings: Settings,
) -> dict[str, Any]:
    ctype = clar.get("type")
    lines = _parse_items_json(tx.items_json)
    payment_type = draft.get("payment_type") or (
        "credit" if tx.credit_paise > 0 or tx.note == "credit" else "cash"
    )
    catalog = db.query(CatalogItem).all()
    added_names: list[str] = []

    if ctype == "customer_choice":
        chosen = matcher.match_customer_options(
            answer_text, clar.get("options") or [], threshold=settings.fuzzy_threshold
        )
        if not chosen:
            return {
                "status": "error",
                "code": "unclear_answer",
                "message": "Could not understand customer selection.",
                "speak_text": speak.speak_error("unclear_answer", lang=reply_lang),
            }
        cust = db.query(Customer).filter(Customer.name == chosen).first()
        if cust:
            tx.customer_id = cust.id

        unresolved_items: list[dict[str, Any]] = []
        for item in draft.get("items") or []:
            hit = matcher.match_item(item.get("name") or "", catalog, threshold=settings.fuzzy_threshold)
            if hit.item:
                qty_dec = Decimal(str(item.get("qty") or 1))
                conv_qty, _ = units.convert_to_catalog_unit(qty_dec, item.get("unit"), hit.item.unit)
                lines = _merge_catalog_item_into_lines(lines, hit.item, conv_qty, draft.get("transcript"))
                added_names.append(
                    f"{billing.clean_qty(conv_qty)} {speak.format_unit_word(hit.item.unit)} {hit.item.name}"
                )
            elif (item.get("name") or "").strip():
                unresolved_items.append(item)

        _recompute_bill(db, tx, lines, payment_type)
        if unresolved_items:
            first_item = unresolved_items[0]
            disp_name = (first_item.get("name") or "Item").strip()
            question = speak.speak_item_price_question(disp_name, lang=reply_lang)
            draft["pending_items"] = unresolved_items
            new_clar = {"type": "item_price", "question": question, "options": None}
            pending.draft_json = json.dumps(draft, ensure_ascii=False)
            pending.clarification_json = json.dumps(new_clar, ensure_ascii=False)
            pending.expires_at = utcnow() + timedelta(minutes=settings.pending_ttl_minutes)
            db.commit()
            db.refresh(tx)
            return {
                "status": "needs_clarification",
                "pending_id": pending.id,
                "question": question,
                "speak_text": question,
                "options": None,
                "bill": _serialize_bill(db, tx).model_dump(),
            }

        pending.status = "confirmed"
        db.commit()
        db.refresh(tx)
        bill_out = _serialize_bill(db, tx)
        return {
            "status": "ok",
            "bill": bill_out.model_dump(),
            "added": added_names,
            "speak_text": _format_added_speak(
                added_names,
                bill_out.total,
                reply_lang,
                selected_customer_name=cust.name if cust else None,
            ),
        }

    if ctype == "item_price":
        price_val = numbers.parse_price(answer_text)
        if price_val is None or price_val <= 0:
            return {
                "status": "error",
                "code": "unclear_answer",
                "message": "Could not understand price.",
                "speak_text": (
                    "Rate samajh nahi aaya, sirf daam boliye jaise 50 rupaye."
                    if reply_lang != "en"
                    else "Could not understand the price, please say a number like 50 rupees."
                ),
            }
        pending_items = draft.get("pending_items") or []
        if not pending_items:
            pending.status = "cancelled"
            db.commit()
            return {"status": "ok", "bill": _serialize_bill(db, tx).model_dump(), "speak_text": ""}

        item_entry = pending_items[0]
        raw_name = (item_entry.get("name") or "Item").strip()
        display_name = (
            " ".join(w.capitalize() for w in raw_name.split())
            if all(ord(c) < 128 for c in raw_name)
            else raw_name
        )
        norm_unit = units.normalize_unit(item_entry.get("unit")) or "piece"
        price_paise = billing.rupees_to_paise(price_val)

        cat_item = (
            db.query(CatalogItem)
            .filter(func.lower(CatalogItem.name) == display_name.lower())
            .first()
        )
        if cat_item is None:
            cat_item = CatalogItem(
                name=display_name,
                aliases=json.dumps([raw_name.lower()], ensure_ascii=False),
                unit=norm_unit,
                price_paise=price_paise,
                added_by_voice=True,
            )
            db.add(cat_item)
            db.flush()

        qty_dec = Decimal(str(item_entry.get("qty") or 1))
        conv_qty, _ = units.convert_to_catalog_unit(qty_dec, item_entry.get("unit"), cat_item.unit)
        lines = _merge_catalog_item_into_lines(lines, cat_item, conv_qty, draft.get("transcript"))
        added_names.append(
            f"{billing.clean_qty(conv_qty)} {speak.format_unit_word(cat_item.unit)} {cat_item.name}"
        )

        _recompute_bill(db, tx, lines, payment_type)
        remaining_items = pending_items[1:]
        if remaining_items:
            next_item = remaining_items[0]
            next_name = (next_item.get("name") or "Item").strip()
            next_q = speak.speak_item_price_question(next_name, lang=reply_lang)
            draft["pending_items"] = remaining_items
            next_clar = {"type": "item_price", "question": next_q, "options": None}
            pending.draft_json = json.dumps(draft, ensure_ascii=False)
            pending.clarification_json = json.dumps(next_clar, ensure_ascii=False)
            pending.expires_at = utcnow() + timedelta(minutes=settings.pending_ttl_minutes)
            db.commit()
            db.refresh(tx)
            return {
                "status": "needs_clarification",
                "pending_id": pending.id,
                "question": next_q,
                "speak_text": next_q,
                "options": None,
                "bill": _serialize_bill(db, tx).model_dump(),
            }

        pending.status = "confirmed"
        db.commit()
        db.refresh(tx)
        bill_out = _serialize_bill(db, tx)
        return {
            "status": "ok",
            "bill": bill_out.model_dump(),
            "added": added_names,
            "speak_text": _format_added_speak(
                added_names,
                bill_out.total,
                reply_lang,
            ),
        }

    return {
        "status": "error",
        "code": "unclear_answer",
        "message": "Unknown clarification type.",
        "speak_text": speak.speak_error("unclear_answer", lang=reply_lang),
    }


def get_product_sales(db: Session) -> list[ProductSalesOut]:
    """Aggregate product-wise sales across all closed, non-voided bills."""
    rows = (
        db.query(TransactionItem, Transaction)
        .join(Transaction, TransactionItem.transaction_id == Transaction.id)
        .filter(
            Transaction.type == "bill",
            Transaction.status == "closed",
            Transaction.voided.is_(False),
        )
        .order_by(Transaction.created_at.desc())
        .all()
    )

    cust_map = {c.id: c.name for c in db.query(Customer).all()}
    cat_map = {c.id: c for c in db.query(CatalogItem).all()}

    grouped: dict[tuple[int | None, str, str], dict[str, Any]] = {}
    for item_row, tx in rows:
        key = (item_row.catalog_item_id, item_row.item_name, item_row.unit)
        if key not in grouped:
            cat = cat_map.get(item_row.catalog_item_id) if item_row.catalog_item_id else None
            grouped[key] = {
                "catalog_item_id": item_row.catalog_item_id,
                "item_name": item_row.item_name,
                "unit": item_row.unit,
                "unit_price_paise": cat.price_paise if cat else item_row.unit_price_paise,
                "total_qty": Decimal("0"),
                "total_revenue_paise": 0,
                "bill_ids": set(),
                "customers": {},
                "bills": [],
            }

        bucket = grouped[key]
        qty_dec = Decimal(str(item_row.qty))
        bucket["total_qty"] += qty_dec
        bucket["total_revenue_paise"] += item_row.line_total_paise
        bucket["bill_ids"].add(tx.id)

        cname = cust_map.get(tx.customer_id) if tx.customer_id else "Walk-in (cash)"
        ckey = (tx.customer_id, cname or "Walk-in (cash)")
        if ckey not in bucket["customers"]:
            bucket["customers"][ckey] = {
                "qty": Decimal("0"),
                "revenue_paise": 0,
                "bill_ids": set(),
            }
        bucket["customers"][ckey]["qty"] += qty_dec
        bucket["customers"][ckey]["revenue_paise"] += item_row.line_total_paise
        bucket["customers"][ckey]["bill_ids"].add(tx.id)

        bucket["bills"].append(
            ProductBillBreakdown(
                bill_id=tx.id,
                date=ledger.format_utc_iso(tx.created_at),
                customer_name=cname or "Walk-in (cash)",
                qty=billing.clean_qty(qty_dec),
                line_total=billing.paise_to_rupees(item_row.line_total_paise),
            )
        )

    result: list[ProductSalesOut] = []
    for data in sorted(
        grouped.values(), key=lambda x: int(x["total_revenue_paise"]), reverse=True
    ):
        customers_list = [
            ProductCustomerBreakdown(
                customer_id=cid,
                customer_name=cname,
                qty=billing.clean_qty(cdata["qty"]),
                revenue=billing.paise_to_rupees(cdata["revenue_paise"]),
                bill_count=len(cdata["bill_ids"]),
            )
            for (cid, cname), cdata in sorted(
                data["customers"].items(),
                key=lambda kv: int(kv[1]["revenue_paise"]),
                reverse=True,
            )
        ]
        result.append(
            ProductSalesOut(
                catalog_item_id=data["catalog_item_id"],
                item_name=data["item_name"],
                unit=data["unit"],
                unit_price=billing.paise_to_rupees(data["unit_price_paise"]),
                total_qty=billing.clean_qty(data["total_qty"]),
                total_revenue=billing.paise_to_rupees(data["total_revenue_paise"]),
                bill_count=len(data["bill_ids"]),
                customers=customers_list,
                bills=data["bills"],
            )
        )
    return result


def get_customer_product_sales(db: Session, customer_id: int) -> list[CustomerProductSaleOut]:
    """Return customer-wise product purchases for a single customer."""
    rows = (
        db.query(TransactionItem, Transaction)
        .join(Transaction, TransactionItem.transaction_id == Transaction.id)
        .filter(
            Transaction.customer_id == customer_id,
            Transaction.type == "bill",
            Transaction.status == "closed",
            Transaction.voided.is_(False),
        )
        .all()
    )
    grouped: dict[tuple[int | None, str, str], dict[str, Any]] = {}
    for item_row, tx in rows:
        key = (item_row.catalog_item_id, item_row.item_name, item_row.unit)
        if key not in grouped:
            grouped[key] = {
                "catalog_item_id": item_row.catalog_item_id,
                "item_name": item_row.item_name,
                "unit": item_row.unit,
                "total_qty": Decimal("0"),
                "total_revenue_paise": 0,
                "bill_ids": set(),
            }
        grouped[key]["total_qty"] += Decimal(str(item_row.qty))
        grouped[key]["total_revenue_paise"] += item_row.line_total_paise
        grouped[key]["bill_ids"].add(tx.id)

    return [
        CustomerProductSaleOut(
            catalog_item_id=d["catalog_item_id"],
            item_name=d["item_name"],
            unit=d["unit"],
            total_qty=billing.clean_qty(d["total_qty"]),
            total_revenue=billing.paise_to_rupees(d["total_revenue_paise"]),
            bill_count=len(d["bill_ids"]),
        )
        for d in sorted(grouped.values(), key=lambda x: x["total_revenue_paise"], reverse=True)
    ]


def get_sales_analytics(
    db: Session,
    *,
    shop_timezone: str = "Asia/Kolkata",
    days: int = 7,
) -> SalesAnalyticsOut:
    """Compute pre-aggregated analytics series and breakdowns for sales visualization."""
    tz = ZoneInfo(shop_timezone)
    today_local = datetime.now(tz).date()

    txs = (
        db.query(Transaction)
        .filter(Transaction.voided.is_(False), Transaction.status == "closed")
        .all()
    )

    total_rev_paise = sum(tx.total_paise for tx in txs if tx.type in ("bill", "credit"))
    cash_paise = sum(tx.cash_paise for tx in txs if tx.type == "bill")
    credit_paise = sum(tx.credit_paise for tx in txs)
    payments_paise = sum(tx.cash_paise for tx in txs if tx.type == "payment")
    bill_txs = [tx for tx in txs if tx.type == "bill"]
    bill_count = len(bill_txs)

    item_rows = (
        db.query(TransactionItem, Transaction)
        .join(Transaction, TransactionItem.transaction_id == Transaction.id)
        .filter(
            Transaction.type == "bill",
            Transaction.status == "closed",
            Transaction.voided.is_(False),
        )
        .all()
    )
    total_items_sold = len(item_rows)

    avg_bill_paise = total_rev_paise // bill_count if bill_count > 0 else 0

    # Daily series for last N days
    day_buckets: dict[str, dict[str, Any]] = {}
    day_order: list[str] = []
    for offset in range(days - 1, -1, -1):
        d = today_local - timedelta(days=offset)
        key = d.isoformat()
        day_order.append(key)
        day_buckets[key] = {
            "date": key,
            "label": d.strftime("%d %b"),
            "cash_paise": 0,
            "credit_paise": 0,
            "total_paise": 0,
            "bills": 0,
        }

    for tx in txs:
        if tx.type not in ("bill", "credit"):
            continue
        utc_dt = tx.created_at.replace(tzinfo=timezone.utc)
        local_date = utc_dt.astimezone(tz).date().isoformat()
        if local_date in day_buckets:
            day_buckets[local_date]["cash_paise"] += tx.cash_paise if tx.type == "bill" else 0
            day_buckets[local_date]["credit_paise"] += tx.credit_paise
            day_buckets[local_date]["total_paise"] += tx.total_paise
            if tx.type == "bill":
                day_buckets[local_date]["bills"] += 1

    daily_series = [
        DailySeriesPoint(
            date=day_buckets[k]["date"],
            label=day_buckets[k]["label"],
            cash=billing.paise_to_rupees(day_buckets[k]["cash_paise"]),
            credit=billing.paise_to_rupees(day_buckets[k]["credit_paise"]),
            total=billing.paise_to_rupees(day_buckets[k]["total_paise"]),
            bills=day_buckets[k]["bills"],
        )
        for k in day_order
    ]

    # Top products
    prod_agg: dict[tuple[str, str], dict[str, Any]] = {}
    prod_total_paise = 0
    for item_row, _tx in item_rows:
        pkey = (item_row.item_name, item_row.unit)
        if pkey not in prod_agg:
            prod_agg[pkey] = {"qty": Decimal("0"), "rev_paise": 0}
        prod_agg[pkey]["qty"] += Decimal(str(item_row.qty))
        prod_agg[pkey]["rev_paise"] += item_row.line_total_paise
        prod_total_paise += item_row.line_total_paise

    top_products = [
        TopProductAnalytics(
            item_name=name,
            unit=unit,
            qty=billing.clean_qty(pdata["qty"]),
            revenue=billing.paise_to_rupees(pdata["rev_paise"]),
            share_pct=round((pdata["rev_paise"] / prod_total_paise) * 100, 1)
            if prod_total_paise > 0
            else 0.0,
        )
        for (name, unit), pdata in sorted(
            prod_agg.items(), key=lambda kv: int(kv[1]["rev_paise"]), reverse=True
        )[:8]
    ]

    # Payment mix
    split_total = cash_paise + credit_paise
    cash_pct = round((cash_paise / split_total) * 100, 1) if split_total > 0 else 0.0
    credit_pct = round(100.0 - cash_pct, 1) if split_total > 0 else 0.0
    payment_mix = PaymentMixOut(
        cash=billing.paise_to_rupees(cash_paise),
        credit=billing.paise_to_rupees(credit_paise),
        cash_pct=cash_pct,
        credit_pct=credit_pct,
    )

    # Top customers
    customers = {c.id: c.name for c in db.query(Customer).all()}
    balances = ledger.get_all_customer_balances_paise(db)
    cust_spend: dict[int | None, dict[str, Any]] = defaultdict(
        lambda: {"spent_paise": 0, "bills": 0}
    )
    for tx in txs:
        if tx.type in ("bill", "credit"):
            cust_spend[tx.customer_id]["spent_paise"] += tx.total_paise
            if tx.type == "bill":
                cust_spend[tx.customer_id]["bills"] += 1

    top_customers = [
        TopCustomerAnalytics(
            customer_id=cid,
            customer_name=customers.get(cid, "Walk-in (cash)") if cid else "Walk-in (cash)",
            total_spent=billing.paise_to_rupees(cdata["spent_paise"]),
            balance=billing.paise_to_rupees(balances.get(cid, 0)) if cid else 0,
            bill_count=cdata["bills"],
        )
        for cid, cdata in sorted(
            cust_spend.items(), key=lambda kv: int(kv[1]["spent_paise"]), reverse=True
        )[:8]
    ]

    return SalesAnalyticsOut(
        kpis=AnalyticsKPIs(
            total_revenue=billing.paise_to_rupees(total_rev_paise),
            cash_sales=billing.paise_to_rupees(cash_paise),
            credit_sales=billing.paise_to_rupees(credit_paise),
            payments_received=billing.paise_to_rupees(payments_paise),
            bill_count=bill_count,
            total_items_sold=total_items_sold,
            avg_bill_value=billing.paise_to_rupees(avg_bill_paise),
        ),
        daily_series=daily_series,
        top_products=top_products,
        payment_mix=payment_mix,
        top_customers=top_customers,
    )
