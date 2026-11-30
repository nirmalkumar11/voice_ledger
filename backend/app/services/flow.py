"""Dialogue state machine managing pending actions, confirmations, clarifications, and corrections."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import CatalogItem, Customer, PendingAction, Transaction, utcnow
from app.schemas import ParsedIntent, ParsedItem, PreviewLine
from app.services import billing, bills_service, ledger, matcher, numbers, parser_service, rule_parser, speak, units

CONFIRM_WORDS = {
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
    "sahi",
    "theek",
    "thik",
    "theek hai",
    "kar do",
    "save",
    "confirm",
    "हाँ",
    "हां",
    "हा",
    "हाँ जी",
    "हां जी",
    "जी हाँ",
    "जी हां",
    "जी",
    "सही",
    "ठीक",
    "ठीक है",
    "कर दो",
    "ओके",
    "यस",
    "कन्फर्म",
    "सेव",
    "सेव करो",
    "सेव कर दो",
}

CANCEL_WORDS = {
    "nahi",
    "nahin",
    "nahi ji",
    "no",
    "cancel",
    "rehne do",
    "mat karo",
    "chhodo",
    "नहीं",
    "नही",
    "ना",
    "नहीं जी",
    "रहने दो",
    "मत करो",
    "कैंसिल",
    "छोड़ो",
}

NEGATION_PREFIXES = {
    "nahi",
    "nahin",
    "no",
    "galat",
    "actually",
    "change",
    "नहीं",
    "नही",
    "गलत",
}


class PendingNotFoundError(Exception):
    """Raised when a pending_id does not exist."""


class PendingExpiredError(Exception):
    """Raised when a pending action has expired or is no longer active."""


class PendingNotReadyError(Exception):
    """Raised when confirming a pending action that still needs clarification."""


def _new_pending_id() -> str:
    """Generate a short unique pending action identifier."""
    return f"p_{uuid.uuid4().hex[:6]}"


def _is_expired(pending: PendingAction) -> bool:
    """Return True if pending action is past its expiry or already inactive."""
    if pending.status in {"expired", "cancelled", "superseded"}:
        return True
    if pending.status in {"awaiting_confirmation", "awaiting_clarification"}:
        return pending.expires_at < utcnow()
    return False


def _error_payload(code: str, message: str, reply_lang: str, note: str | None = None) -> dict[str, Any]:
    """Build standard conversational error response dictionary."""
    payload: dict[str, Any] = {
        "status": "error",
        "code": code,
        "message": message,
        "speak_text": speak.speak_error(code, lang=reply_lang),
    }
    if note:
        payload["note"] = note
    return payload


def _build_confirmed_response(
    db: Session,
    tx: Transaction,
    customer: Customer | None,
    reply_lang: str,
) -> dict[str, Any]:
    """Build confirmed response payload from a saved transaction."""
    balance_after: int | float | None = None
    cust_name: str | None = None
    bal_paise: int | None = None
    if customer is not None:
        bal_paise = ledger.get_customer_balance_paise(db, customer.id)
        balance_after = billing.paise_to_rupees(bal_paise)
        cust_name = customer.name

    return {
        "status": "confirmed",
        "transaction": {
            "id": tx.id,
            "type": tx.type,
            "total": billing.paise_to_rupees(tx.total_paise),
            "customer_id": tx.customer_id,
            "created_at": ledger.format_utc_iso(tx.created_at),
        },
        "balance_after": balance_after,
        "speak_text": speak.speak_confirmed(cust_name, bal_paise, lang=reply_lang),
    }


def confirm_pending(
    db: Session,
    pending_id: str,
    *,
    reply_lang: str = "hinglish",
) -> dict[str, Any]:
    """Confirm a pending entry atomically in one database transaction (idempotent)."""
    pending = db.query(PendingAction).filter(PendingAction.id == pending_id).first()
    if pending is None:
        raise PendingNotFoundError(f"Unknown pending_id: {pending_id}")

    # Idempotent return if already confirmed
    if pending.status == "confirmed" and pending.transaction_id is not None:
        tx = db.query(Transaction).filter(Transaction.id == pending.transaction_id).first()
        if tx is None:
            raise PendingNotFoundError("Associated transaction missing")
        customer = (
            db.query(Customer).filter(Customer.id == tx.customer_id).first()
            if tx.customer_id is not None
            else None
        )
        return _build_confirmed_response(db, tx, customer, reply_lang)

    if pending.status == "awaiting_clarification":
        if pending.expires_at < utcnow():
            pending.status = "expired"
            db.commit()
            raise PendingExpiredError(f"Pending action {pending_id} has expired")
        raise PendingNotReadyError("Pending entry is awaiting clarification and cannot be confirmed yet")

    if _is_expired(pending):
        if pending.status != "expired":
            pending.status = "expired"
            db.commit()
        raise PendingExpiredError(f"Pending action {pending_id} has expired")

    draft = json.loads(pending.draft_json)
    preview = draft["preview"]
    intent = draft["intent"]

    tx_type = "bill" if intent == "create_bill" else ("credit" if intent == "add_credit" else "payment")
    payment_type = preview.get("payment_type", "cash")
    total_paise = int(draft["total_paise"])
    total_p, cash_p, credit_p = billing.compute_transaction_split(tx_type, payment_type, total_paise)

    try:
        customer_obj: Customer | None = None
        cust_info = preview.get("customer")
        if cust_info:
            if cust_info.get("is_new") or cust_info.get("id") is None:
                cust_name = cust_info["name"]
                customer_obj = Customer(
                    name=cust_name,
                    aliases=json.dumps([cust_name.lower()], ensure_ascii=False),
                    phone=None,
                )
                db.add(customer_obj)
                db.flush()
            else:
                customer_obj = db.query(Customer).filter(Customer.id == cust_info["id"]).first()

        replaces_id = draft.get("replaces_transaction_id")
        if replaces_id is not None:
            old_tx = db.query(Transaction).filter(Transaction.id == replaces_id).first()
            if old_tx is not None:
                old_tx.voided = True

        items_payload = draft.get("tx_items", [])
        tx = Transaction(
            customer_id=customer_obj.id if customer_obj else None,
            type=tx_type,
            items_json=json.dumps(items_payload, ensure_ascii=False),
            total_paise=total_p,
            cash_paise=cash_p,
            credit_paise=credit_p,
            note=None,
            status="closed",
            voided=False,
            replaces_id=replaces_id,
        )
        db.add(tx)
        db.flush()
        bills_service.sync_transaction_items(db, tx)

        pending.status = "confirmed"
        pending.transaction_id = tx.id
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _build_confirmed_response(db, tx, customer_obj, reply_lang)


def cancel_pending(
    db: Session,
    pending_id: str,
    *,
    reply_lang: str = "hinglish",
) -> dict[str, Any]:
    """Cancel a pending entry."""
    pending = db.query(PendingAction).filter(PendingAction.id == pending_id).first()
    if pending is None:
        raise PendingNotFoundError(f"Unknown pending_id: {pending_id}")

    if pending.status == "cancelled":
        return {"status": "cancelled", "speak_text": speak.speak_cancelled(reply_lang)}

    if pending.status == "confirmed":
        raise PendingNotReadyError("Pending entry is already confirmed")

    if pending.status in {"expired", "superseded"} or pending.expires_at < utcnow():
        pending.status = "expired"
        db.commit()
        raise PendingExpiredError(f"Pending action {pending_id} has expired")

    pending.status = "cancelled"
    db.commit()
    return {"status": "cancelled", "speak_text": speak.speak_cancelled(reply_lang)}


def _save_clarification(
    db: Session,
    draft: dict[str, Any],
    clarification: dict[str, Any],
    pending: PendingAction | None,
    settings: Settings,
    note: str | None = None,
) -> dict[str, Any]:
    """Persist or update a pending row in awaiting_clarification state."""
    expires_at = utcnow() + timedelta(minutes=settings.pending_ttl_minutes)
    if pending is None:
        pending = PendingAction(
            id=_new_pending_id(),
            status="awaiting_clarification",
            draft_json=json.dumps(draft, ensure_ascii=False),
            clarification_json=json.dumps(clarification, ensure_ascii=False),
            expires_at=expires_at,
        )
        db.add(pending)
    else:
        pending.status = "awaiting_clarification"
        pending.draft_json = json.dumps(draft, ensure_ascii=False)
        pending.clarification_json = json.dumps(clarification, ensure_ascii=False)
        pending.expires_at = expires_at

    db.commit()
    resp: dict[str, Any] = {
        "status": "needs_clarification",
        "pending_id": pending.id,
        "question": clarification["question"],
        "speak_text": clarification["question"],
    }
    if clarification.get("options") is not None:
        resp["options"] = clarification["options"]
    if note:
        resp["note"] = note
    return resp


def _resolve_and_preview(
    db: Session,
    draft: dict[str, Any],
    pending: PendingAction | None,
    parser_used: str,
    reply_lang: str,
    settings: Settings,
    note: str | None = None,
) -> dict[str, Any]:
    """Run steps 3 to 6: resolve customer/items, compute totals, store pending, build preview."""
    catalog = db.query(CatalogItem).all()
    customers = db.query(Customer).all()
    intent = draft["intent"]

    # Step 3a: Customer resolution
    if draft.get("customer") is None:
        cust_query = draft.get("customer_query")
        if cust_query:
            res = matcher.match_customer(
                cust_query, customers, threshold=settings.fuzzy_threshold
            )
            if res.status == "matched" and res.customer is not None:
                draft["customer"] = {
                    "id": res.customer.id,
                    "name": res.customer.name,
                    "is_new": False,
                }
            elif res.status == "ambiguous":
                options = [c.name for c in res.candidates]
                question = speak.speak_customer_choice(options, lang=reply_lang)
                return _save_clarification(
                    db,
                    draft,
                    {
                        "type": "customer_choice",
                        "question": question,
                        "options": options,
                        "attempts": 0,
                    },
                    pending,
                    settings,
                    note=note,
                )
            else:
                if intent in {"record_payment", "query_balance"}:
                    if pending is not None:
                        pending.status = "cancelled"
                        db.commit()
                    return _error_payload(
                        "customer_not_found",
                        f"Customer '{cust_query}' not found.",
                        reply_lang,
                        note=note,
                    )
                draft["customer"] = {"id": None, "name": cust_query, "is_new": True}
        else:
            needs_customer = (
                (intent == "create_bill" and draft.get("payment_type") == "credit")
                or intent in {"add_credit", "record_payment", "query_balance"}
            )
            if needs_customer:
                question = speak.speak_customer_missing(lang=reply_lang)
                return _save_clarification(
                    db,
                    draft,
                    {
                        "type": "customer_missing",
                        "question": question,
                        "options": None,
                        "attempts": 0,
                    },
                    pending,
                    settings,
                    note=note,
                )

    # Read-only balance query resolved after disambiguation
    if intent == "query_balance":
        cust = draft["customer"]
        if pending is not None:
            pending.status = "confirmed"
            db.commit()
        bal_paise = ledger.get_customer_balance_paise(db, cust["id"])
        bal_rupees = billing.paise_to_rupees(bal_paise)
        resp: dict[str, Any] = {
            "status": "answer",
            "intent": "query_balance",
            "answer": {
                "customer": {"id": cust["id"], "name": cust["name"]},
                "balance": bal_rupees,
            },
            "speak_text": speak.speak_balance(cust["name"], bal_paise, after_save=False, lang=reply_lang),
        }
        if note:
            resp["note"] = note
        return resp

    # Step 3b & 4: Resolve items & calculate billing
    warnings: list[str] = []
    preview_lines: list[PreviewLine] = []
    tx_items: list[dict[str, Any]] = []
    total_paise = 0

    if intent == "create_bill":
        line_totals_paise: list[int] = []
        raw_items: list[dict[str, Any]] = draft.get("items", [])
        for idx, raw_item in enumerate(raw_items):
            item_name = raw_item.get("name") or ""
            hit = matcher.match_item(item_name, catalog, threshold=settings.fuzzy_threshold)
            if hit.item is None:
                display_name = item_name.strip() or "Item"
                question = speak.speak_item_price_question(display_name, lang=reply_lang)
                return _save_clarification(
                    db,
                    draft,
                    {
                        "type": "item_price",
                        "question": question,
                        "options": None,
                        "item_index": idx,
                        "attempts": 0,
                    },
                    pending,
                    settings,
                    note=note,
                )

            cat_item = hit.item
            qty_val = raw_item.get("qty")
            qty_dec = Decimal(str(qty_val if qty_val is not None else 1))
            spoken_unit = raw_item.get("unit")
            conv_qty, mismatch = units.convert_to_catalog_unit(
                qty_dec, spoken_unit, cat_item.unit
            )
            if mismatch and "unit_mismatch" not in warnings:
                warnings.append("unit_mismatch")

            line_paise = billing.calc_line_total_paise(conv_qty, cat_item.price_paise)
            line_totals_paise.append(line_paise)

            clean_q = billing.clean_qty(conv_qty)
            unit_price_rs = billing.paise_to_rupees(cat_item.price_paise)
            line_total_rs = billing.paise_to_rupees(line_paise)

            preview_lines.append(
                PreviewLine(
                    item_id=cat_item.id,
                    item=cat_item.name,
                    qty=clean_q,
                    unit=cat_item.unit,
                    unit_price=unit_price_rs,
                    line_total=line_total_rs,
                )
            )
            tx_items.append(
                {
                    "item_id": cat_item.id,
                    "item": cat_item.name,
                    "qty": clean_q,
                    "unit": cat_item.unit,
                    "unit_price": unit_price_rs,
                    "line_total": line_total_rs,
                    "line_total_paise": line_paise,
                }
            )

        total_paise = billing.calc_bill_total_paise(line_totals_paise)
        payment_type = draft.get("payment_type") or "cash"
        cust_info = draft.get("customer")
        speak_text = speak.speak_bill_preview(
            lines=preview_lines,
            total_paise=total_paise,
            payment_type=payment_type,
            customer_name=cust_info["name"] if cust_info else None,
            is_new_customer=bool(cust_info and cust_info.get("is_new")),
            lang=reply_lang,
        )
        preview_type = "bill"

    elif intent == "add_credit":
        amount = draft.get("amount")
        if amount is None or amount <= 0:
            return _error_payload("unknown_intent", "Could not understand the amount.", reply_lang, note=note)
        total_paise = billing.rupees_to_paise(amount)
        payment_type = "credit"
        cust_info = draft["customer"]
        speak_text = speak.speak_credit_preview(
            customer_name=cust_info["name"],
            amount_paise=total_paise,
            is_new_customer=bool(cust_info.get("is_new")),
            lang=reply_lang,
        )
        preview_type = "credit"

    else:  # record_payment
        amount = draft.get("amount")
        if amount is None or amount <= 0:
            return _error_payload("unknown_intent", "Could not understand the amount.", reply_lang, note=note)
        total_paise = billing.rupees_to_paise(amount)
        payment_type = "cash"
        cust_info = draft["customer"]
        speak_text = speak.speak_payment_preview(
            customer_name=cust_info["name"],
            amount_paise=total_paise,
            lang=reply_lang,
        )
        preview_type = "payment"

    preview_dict = {
        "type": preview_type,
        "customer": draft.get("customer"),
        "lines": [line.model_dump() for line in preview_lines],
        "total": billing.paise_to_rupees(total_paise),
        "payment_type": payment_type,
        "warnings": warnings,
        "replaces_transaction_id": draft.get("replaces_transaction_id"),
    }

    draft["preview"] = preview_dict
    draft["total_paise"] = total_paise
    draft["tx_items"] = tx_items

    expires_at = utcnow() + timedelta(minutes=settings.pending_ttl_minutes)
    if pending is None:
        pending = PendingAction(
            id=_new_pending_id(),
            status="awaiting_confirmation",
            draft_json=json.dumps(draft, ensure_ascii=False),
            clarification_json=None,
            expires_at=expires_at,
        )
        db.add(pending)
    else:
        pending.status = "awaiting_confirmation"
        pending.draft_json = json.dumps(draft, ensure_ascii=False)
        pending.clarification_json = None
        pending.expires_at = expires_at

    db.commit()

    response: dict[str, Any] = {
        "status": "ok",
        "intent": intent,
        "pending_id": pending.id,
        "preview": preview_dict,
        "speak_text": speak_text,
        "parser_used": parser_used,
    }
    if note:
        response["note"] = note
    return response


def _handle_clarification_answer(
    db: Session,
    pending: PendingAction,
    transcript: str,
    reply_lang: str,
    settings: Settings,
) -> dict[str, Any]:
    """Process the user's answer to a pending clarification question."""
    draft = json.loads(pending.draft_json)
    clarification = json.loads(pending.clarification_json or "{}")
    ctype = clarification.get("type")
    attempts = int(clarification.get("attempts", 0))

    def _retry_or_fail() -> dict[str, Any]:
        if attempts >= 1:
            pending.status = "cancelled"
            db.commit()
            return _error_payload(
                "unclear_answer",
                "Could not understand the clarification answer.",
                reply_lang,
            )
        clarification["attempts"] = attempts + 1
        return _save_clarification(db, draft, clarification, pending, settings)

    if ctype == "customer_choice":
        options: list[str] = clarification.get("options") or []
        chosen_name = matcher.match_customer_options(
            transcript, options, threshold=settings.fuzzy_threshold
        )
        if not chosen_name:
            return _retry_or_fail()
        cust = db.query(Customer).filter(Customer.name == chosen_name).first()
        if cust is None:
            return _retry_or_fail()
        draft["customer"] = {"id": cust.id, "name": cust.name, "is_new": False}
        draft["customer_query"] = cust.name
        return _resolve_and_preview(db, draft, pending, "rule", reply_lang, settings)

    if ctype == "customer_missing":
        tokens = rule_parser.preprocess(transcript)
        strip_words = {
            "ko", "ke", "ka", "ki", "ne", "mein", "me", "khate", "khata",
            "likh", "do", "for", "to", "customer", "naam", "name",
            "को", "के", "का", "की", "ने", "में", "खाते", "खाता", "लिख", "दो", "नाम",
        }
        cleaned_name = " ".join(t for t in tokens if t not in strip_words).strip()
        if not cleaned_name:
            return _retry_or_fail()
        customers = db.query(Customer).all()
        res = matcher.match_customer(cleaned_name, customers, threshold=settings.fuzzy_threshold)
        if res.status == "matched" and res.customer is not None:
            draft["customer"] = {"id": res.customer.id, "name": res.customer.name, "is_new": False}
            draft["customer_query"] = res.customer.name
        elif res.status == "ambiguous":
            draft["customer_query"] = cleaned_name
            draft["customer"] = None
        else:
            if draft["intent"] in {"record_payment", "query_balance"}:
                pending.status = "cancelled"
                db.commit()
                return _error_payload(
                    "customer_not_found",
                    f"Customer '{cleaned_name}' not found.",
                    reply_lang,
                )
            display_name = (
                " ".join(w.capitalize() for w in cleaned_name.split())
                if all(ord(c) < 128 for c in cleaned_name)
                else cleaned_name
            )
            draft["customer"] = {"id": None, "name": display_name, "is_new": True}
            draft["customer_query"] = display_name
        return _resolve_and_preview(db, draft, pending, "rule", reply_lang, settings)

    if ctype == "item_price":
        price_val = numbers.parse_price(transcript)
        if price_val is None or price_val <= 0:
            return _retry_or_fail()

        idx = int(clarification.get("item_index", 0))
        raw_items = draft.get("items", [])
        if idx >= len(raw_items):
            return _retry_or_fail()

        item_entry = raw_items[idx]
        raw_name = (item_entry.get("name") or "Item").strip()
        display_name = (
            " ".join(w.capitalize() for w in raw_name.split())
            if all(ord(c) < 128 for c in raw_name)
            else raw_name
        )
        unit = units.normalize_unit(item_entry.get("unit")) or "piece"
        price_paise = billing.rupees_to_paise(price_val)

        # Create catalog item if not already created
        existing = (
            db.query(CatalogItem)
            .filter(func.lower(CatalogItem.name) == display_name.lower())
            .first()
        )
        if existing is None:
            cat_item = CatalogItem(
                name=display_name,
                aliases=json.dumps([raw_name.lower()], ensure_ascii=False),
                unit=unit,
                price_paise=price_paise,
                added_by_voice=True,
            )
            db.add(cat_item)
            db.commit()
        else:
            display_name = existing.name

        item_entry["name"] = display_name
        return _resolve_and_preview(db, draft, pending, "rule", reply_lang, settings)

    return _retry_or_fail()


def _apply_correction(
    db: Session,
    draft: dict[str, Any],
    parsed: ParsedIntent,
    settings: Settings,
) -> dict[str, Any]:
    """Apply ParsedIntent correction fields to an existing draft dictionary."""
    catalog = db.query(CatalogItem).all()

    if parsed.payment_type is not None:
        draft["payment_type"] = parsed.payment_type

    if parsed.customer is not None:
        draft["customer_query"] = parsed.customer
        draft["customer"] = None

    if parsed.amount is not None:
        if draft["intent"] in {"add_credit", "record_payment"}:
            draft["amount"] = parsed.amount
        elif draft["intent"] == "create_bill" and draft.get("items"):
            draft["items"][-1]["qty"] = parsed.amount

    if parsed.items and draft["intent"] == "create_bill":
        draft_items: list[dict[str, Any]] = list(draft.get("items", []))
        for corr in parsed.items:
            if corr.name is None:
                # "nahi, 3 kilo" -> update last (or only) line
                if draft_items:
                    if corr.qty is not None:
                        draft_items[-1]["qty"] = corr.qty
                    if corr.unit is not None:
                        draft_items[-1]["unit"] = corr.unit
            else:
                # Match against catalog first to get canonical name
                hit = matcher.match_item(
                    corr.name, catalog, threshold=settings.fuzzy_threshold
                )
                target_name = hit.item.name if hit.item else corr.name

                # Look for existing line in draft_items
                matched_idx: int | None = None
                for i, existing in enumerate(draft_items):
                    ex_hit = matcher.match_item(
                        existing.get("name", ""), catalog, threshold=settings.fuzzy_threshold
                    )
                    ex_name = ex_hit.item.name if ex_hit.item else existing.get("name", "")
                    if ex_name.lower() == target_name.lower():
                        matched_idx = i
                        break

                if matched_idx is not None and corr.qty is not None:
                    draft_items[matched_idx]["qty"] = corr.qty
                    if corr.unit is not None:
                        draft_items[matched_idx]["unit"] = corr.unit
                else:
                    # "nahi, doodh bhi" or new item added in correction
                    draft_items.append(
                        {
                            "name": target_name,
                            "qty": corr.qty if corr.qty is not None else 1.0,
                            "unit": corr.unit,
                        }
                    )
        draft["items"] = draft_items

    return draft


def _draft_from_transaction(db: Session, tx: Transaction) -> dict[str, Any]:
    """Reconstruct an editable draft from a saved Transaction for correct_last."""
    customer_dict = None
    customer_query = None
    if tx.customer_id is not None:
        cust = db.query(Customer).filter(Customer.id == tx.customer_id).first()
        if cust is not None:
            customer_dict = {"id": cust.id, "name": cust.name, "is_new": False}
            customer_query = cust.name

    if tx.type == "bill":
        raw_lines = json.loads(tx.items_json or "[]")
        items = [
            {
                "name": line.get("item"),
                "qty": line.get("qty", 1),
                "unit": line.get("unit"),
            }
            for line in raw_lines
        ]
        payment_type = "credit" if tx.credit_paise > 0 else "cash"
        return {
            "intent": "create_bill",
            "customer_query": customer_query,
            "customer": customer_dict,
            "items": items,
            "payment_type": payment_type,
            "amount": None,
            "replaces_transaction_id": tx.id,
        }

    if tx.type == "credit":
        return {
            "intent": "add_credit",
            "customer_query": customer_query,
            "customer": customer_dict,
            "items": [],
            "payment_type": "credit",
            "amount": float(billing.paise_to_rupees(tx.total_paise)),
            "replaces_transaction_id": tx.id,
        }

    return {
        "intent": "record_payment",
        "customer_query": customer_query,
        "customer": customer_dict,
        "items": [],
        "payment_type": "cash",
        "amount": float(billing.paise_to_rupees(tx.cash_paise)),
        "replaces_transaction_id": tx.id,
    }


def _draft_from_parsed(parsed: ParsedIntent) -> dict[str, Any]:
    """Create initial draft dictionary from a ParsedIntent."""
    return {
        "intent": parsed.intent,
        "customer_query": parsed.customer,
        "customer": None,
        "items": [item.model_dump() for item in parsed.items],
        "payment_type": parsed.payment_type or ("credit" if parsed.intent == "add_credit" else "cash"),
        "amount": parsed.amount,
        "replaces_transaction_id": None,
    }


def handle_parse(
    db: Session,
    transcript: str,
    *,
    pending_id: str | None = None,
    reply_lang: str = "hinglish",
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Main entry point for POST /api/parse."""
    cfg = settings or get_settings()
    if not transcript or not transcript.strip():
        return _error_payload("invalid_input", "Transcript cannot be empty.", reply_lang)

    tokens = rule_parser.preprocess(transcript)
    norm_text = " ".join(tokens)
    note: str | None = None
    active_pending: PendingAction | None = None

    if pending_id:
        pending = db.query(PendingAction).filter(PendingAction.id == pending_id).first()
        if pending is None:
            note = "pending_expired"
        elif pending.status == "confirmed":
            if norm_text in CONFIRM_WORDS and pending.transaction_id is not None:
                return confirm_pending(db, pending.id, reply_lang=reply_lang)
            active_pending = None
        elif _is_expired(pending):
            if pending.status != "expired":
                pending.status = "expired"
                db.commit()
            note = "pending_expired"
        else:
            active_pending = pending

    # Handle active pending interactions first
    if active_pending is not None:
        if active_pending.status == "awaiting_clarification":
            if norm_text in CANCEL_WORDS:
                return cancel_pending(db, active_pending.id, reply_lang=reply_lang)
            return _handle_clarification_answer(
                db, active_pending, transcript, reply_lang, cfg
            )

        if active_pending.status == "awaiting_confirmation":
            if norm_text in CONFIRM_WORDS:
                return confirm_pending(db, active_pending.id, reply_lang=reply_lang)
            if norm_text in CANCEL_WORDS:
                return cancel_pending(db, active_pending.id, reply_lang=reply_lang)

    catalog = db.query(CatalogItem).all()
    customers = db.query(Customer).all()
    has_active_confirm = (
        active_pending is not None and active_pending.status == "awaiting_confirmation"
    )

    parsed, parser_used = parser_service.parse_transcript(
        transcript,
        catalog,
        customers,
        has_pending=has_active_confirm,
        settings=cfg,
    )

    # Read-only queries leave any active pending untouched (spec section 5.4)
    if parsed.intent == "daily_summary":
        summary = ledger.get_daily_summary(db, cfg.shop_timezone, reply_lang=reply_lang)
        resp: dict[str, Any] = {
            "status": "answer",
            "intent": "daily_summary",
            "answer": summary.model_dump(),
            "speak_text": summary.speak_text,
        }
        if note:
            resp["note"] = note
        return resp

    if parsed.intent == "query_balance":
        draft = _draft_from_parsed(parsed)
        return _resolve_and_preview(
            db, draft, None, parser_used, reply_lang, cfg, note=note
        )

    # Confirm / Cancel / Correction on active pending
    if has_active_confirm and active_pending is not None:
        if parsed.intent == "confirm":
            return confirm_pending(db, active_pending.id, reply_lang=reply_lang)
        if parsed.intent == "cancel":
            return cancel_pending(db, active_pending.id, reply_lang=reply_lang)
        if parsed.intent == "correct_last":
            draft = json.loads(active_pending.draft_json)
            draft = _apply_correction(db, draft, parsed, cfg)
            return _resolve_and_preview(
                db, draft, active_pending, parser_used, reply_lang, cfg, note=note
            )
        # New command supersedes old pending
        active_pending.status = "superseded"
        db.commit()

    # Correction on last saved transaction (when no pending active)
    if parsed.intent == "correct_last":
        last_tx = (
            db.query(Transaction)
            .filter(Transaction.voided.is_(False), Transaction.status == "closed")
            .order_by(Transaction.id.desc())
            .first()
        )
        if last_tx is None:
            return _error_payload(
                "unknown_intent",
                "Could not understand the command.",
                reply_lang,
                note=note,
            )
        draft = _draft_from_transaction(db, last_tx)
        draft = _apply_correction(db, draft, parsed, cfg)
        return _resolve_and_preview(db, draft, None, parser_used, reply_lang, cfg, note=note)

    if parsed.intent in {"create_bill", "add_credit", "record_payment"}:
        # Guard: if an LLM returns add_credit with items and no flat amount, treat as credit bill
        if parsed.intent == "add_credit" and parsed.items and parsed.amount is None:
            parsed = parsed.model_copy(update={"intent": "create_bill", "payment_type": "credit"})
        draft = _draft_from_parsed(parsed)
        return _resolve_and_preview(db, draft, None, parser_used, reply_lang, cfg, note=note)

    if note == "pending_expired":
        return _error_payload(
            "pending_expired",
            "Pending entry has expired.",
            reply_lang,
            note=note,
        )

    return _error_payload(
        "unknown_intent",
        "Could not understand the command.",
        reply_lang,
        note=note,
    )
