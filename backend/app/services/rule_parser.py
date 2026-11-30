"""Keyword and pattern-based parser (zero network calls)."""

from __future__ import annotations

import re
import unicodedata
from typing import Sequence

from app.models import CatalogItem, Customer
from app.schemas import ParsedIntent, ParsedItem
from app.services import matcher, numbers, units

_PAYMENT_WORDS = {
    "diye",
    "diya",
    "di",
    "jama",
    "chuka",
    "chukaya",
    "paid",
    "received",
    "payment",
    "दिए",
    "दिया",
    "दी",
    "दिये",
    "जमा",
    "चुका",
    "चुकाया",
    "मिले",
    "पेमेंट",
    "पेड",
    "mile",
}
_PAYMENT_PHRASES = ("de gaya", "de gayi", "दे गया", "दे गई")

_BALANCE_WORDS = {
    "baaki",
    "baki",
    "bakaya",
    "balance",
    "owe",
    "owes",
    "बाकी",
    "बकाया",
    "बैलेंस",
    "हिसाब",
    "hisaab",
    "hisab",
}
_BALANCE_PHRASES = ("kitna dena", "कितना देना")

_SUMMARY_WORDS = {
    "aaj",
    "today",
    "summary",
    "bikri",
    "hisaab",
    "hisab",
    "आज",
    "बिक्री",
    "हिसाब",
    "समरी",
}

_FLAT_CREDIT_WORDS = {
    "khate",
    "khata",
    "udhaar",
    "udhar",
    "credit",
    "खाते",
    "खाता",
    "उधार",
    "उदार",
    "क्रेडिट",
    "लिख",
}
_FLAT_CREDIT_PHRASES = ("likh do", "लिख दो", "likh de", "लिख दे")

_CREDIT_PAYMENT_TYPE_WORDS = {
    "udhaar",
    "udhar",
    "credit",
    "khate",
    "khata",
    "उधार",
    "उदार",
    "क्रेडिट",
    "खाते",
    "खाता",
}
_CASH_PAYMENT_TYPE_WORDS = {"cash", "nagad", "nakad", "नकद", "कैश"}

_NEGATION_PREFIXES = {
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

_PREVIOUS_WORDS = {"pichla", "pichli", "last", "previous", "पिछला", "पिछली"}

_POSTPOSITIONS = {"ko", "ke", "ne", "ka", "ki", "se", "को", "के", "ने", "का", "की", "से"}
_CONJUNCTIONS = {"aur", "and", "or", "ya", "और", "या", "bhi", "भी"}
_CURRENCY_WORDS = {"rupaye", "rupees", "rupee", "rs", "₹", "रुपये", "रुपए", "रुपया"}
_AUX_AFTER_VERB_DO = {"likh", "kar", "de", "rehne", "लिख", "कर", "दे", "रहने", "bhej", "भेज"}

_STOPWORDS = (
    _POSTPOSITIONS
    | _CONJUNCTIONS
    | _CURRENCY_WORDS
    | _CREDIT_PAYMENT_TYPE_WORDS
    | _CASH_PAYMENT_TYPE_WORDS
    | _PAYMENT_WORDS
    | _BALANCE_WORDS
    | _SUMMARY_WORDS
    | _NEGATION_PREFIXES
    | _PREVIOUS_WORDS
    | {
        "mein",
        "me",
        "hai",
        "hain",
        "ho",
        "kitna",
        "kya",
        "likh",
        "do",
        "kar",
        "gaya",
        "gayi",
        "please",
        "entry",
        "bill",
        "में",
        "है",
        "हैं",
        "कितना",
        "क्या",
        "लिख",
        "दो",
        "कर",
        "गया",
        "गई",
        "एंट्री",
        "का",
        "की",
    }
)


def preprocess(text: str) -> list[str]:
    """Normalize Unicode NFC, convert Devanagari digits, strip punctuation, and tokenize."""
    norm = unicodedata.normalize("NFC", text).lower()
    norm = numbers.normalize_digits(norm)
    # Keep decimal dot inside numbers; turn other dots into space
    norm = re.sub(r"(?<!\d)\.(?!\d)", " ", norm)
    # Remove thousands separator commas inside digits (e.g. 1,200 -> 1200)
    norm = re.sub(r"(?<=\d),(?=\d{3}\b)", "", norm)
    # Replace remaining punctuation with space
    norm = re.sub(r"[,?!।|;:\"'()\[\]{}₹]", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    if not norm:
        return []
    return norm.split(" ")


def _token_is_protected_for_number(tokens: list[str], idx: int) -> bool:
    """Guard verb 'do' in phrases like 'likh do' or 'kar do' from being read as number 2."""
    tok = tokens[idx]
    if tok == "do" and idx > 0 and tokens[idx - 1] in _AUX_AFTER_VERB_DO:
        return True
    if tok == "दो" and idx > 0 and tokens[idx - 1] in _AUX_AFTER_VERB_DO:
        return True
    return False


def _extract_safe_number_spans(
    tokens: list[str],
    blocked_indices: set[int] | None = None,
) -> list[tuple[int, int, float | int]]:
    """Extract number spans skipping blocked token indices and verb 'do'."""
    blocked = blocked_indices or set()
    spans: list[tuple[int, int, float | int]] = []
    i = 0
    while i < len(tokens):
        if i in blocked or _token_is_protected_for_number(tokens, i):
            i += 1
            continue
        val, consumed = numbers.parse_number_tokens(tokens, i)
        if val is not None and consumed > 0:
            if any((j in blocked or _token_is_protected_for_number(tokens, j)) for j in range(i, i + consumed)):
                i += 1
                continue
            spans.append((i, i + consumed, val))
            i += consumed
        else:
            i += 1
    return spans


def _is_non_name_token(tok: str) -> bool:
    """Return True if token cannot be part of a customer name window."""
    if tok in _STOPWORDS or units.is_unit_token(tok):
        return True
    val, consumed = numbers.parse_number_tokens([tok], 0)
    return val is not None and consumed > 0


def _title_case_if_roman(name: str) -> str:
    """Title-case Roman names while leaving Devanagari/non-ASCII scripts untouched."""
    if all(ord(ch) < 128 for ch in name):
        return " ".join(part.capitalize() for part in name.split())
    return name


def _extract_customer(
    tokens: list[str],
    customers: Sequence[Customer],
    catalog: Sequence[CatalogItem],
    threshold: int,
) -> tuple[str | None, set[int]]:
    """Find customer name in tokens and return `(customer_name, span_indices)`."""
    n = len(tokens)
    best_score = 0.0
    best_len = 0
    best_span: tuple[int, int] | None = None
    best_name: str | None = None

    # 1. Fuzzy match 1..3 token windows against existing customers
    for win_len in (3, 2, 1):
        for i in range(0, n - win_len + 1):
            window_tokens = tokens[i : i + win_len]
            if any(_is_non_name_token(t) for t in window_tokens):
                continue
            phrase = " ".join(window_tokens)
            # Avoid stealing an exact catalog item name
            item_hit = matcher.match_item(phrase, catalog, threshold=max(threshold, 85))
            if item_hit.item is not None:
                continue

            res = matcher.match_customer(phrase, customers, threshold=threshold)
            if res.status == "matched" and res.customer is not None:
                score = res.score
                if score > best_score or (score == best_score and win_len > best_len):
                    best_score = score
                    best_len = win_len
                    best_span = (i, i + win_len)
                    best_name = res.customer.name
            elif res.status == "ambiguous":
                score = res.score
                if score > best_score or (score == best_score and win_len > best_len):
                    best_score = score
                    best_len = win_len
                    best_span = (i, i + win_len)
                    # Keep spoken phrase so downstream flow triggers customer_choice
                    best_name = _title_case_if_roman(phrase)

    if best_name is not None and best_span is not None:
        span_indices = set(range(best_span[0], best_span[1]))
        # Also mark immediately following postposition (ko/ke/ne/ka/ki) if present
        if best_span[1] < n and tokens[best_span[1]] in _POSTPOSITIONS:
            span_indices.add(best_span[1])
        return best_name, span_indices

    # 2. New customer pattern: <1-3 tokens> ko|ke|ne|ka|ki
    for idx, tok in enumerate(tokens):
        if tok in {"ko", "ke", "ne", "ka", "ki", "को", "के", "ने", "का", "की"} and idx > 0:
            cand_tokens: list[str] = []
            start = max(0, idx - 3)
            for j in range(idx - 1, start - 1, -1):
                t = tokens[j]
                if _is_non_name_token(t):
                    break
                cand_tokens.insert(0, t)
            if not cand_tokens:
                continue
            phrase = " ".join(cand_tokens)
            item_hit = matcher.match_item(phrase, catalog, threshold=threshold)
            if item_hit.item is not None:
                continue
            span_start = idx - len(cand_tokens)
            span_indices = set(range(span_start, idx + 1))
            return _title_case_if_roman(phrase), span_indices

    return None, set()


def _extract_catalog_items(
    tokens: list[str],
    catalog: Sequence[CatalogItem],
    blocked_indices: set[int],
    threshold: int,
) -> tuple[list[tuple[int, int, CatalogItem]], set[int]]:
    """Slide 1..3 token window over unblocked tokens and match non-overlapping catalog items."""
    n = len(tokens)
    candidates: list[tuple[float, int, int, int, CatalogItem]] = []

    for win_len in (3, 2, 1):
        for i in range(0, n - win_len + 1):
            indices = range(i, i + win_len)
            if any(j in blocked_indices for j in indices):
                continue
            win_tokens = tokens[i : i + win_len]
            if all(_is_non_name_token(t) for t in win_tokens):
                continue
            # Single tokens must not be stopwords/numbers/units; multi-token phrases must not start with one
            if win_len == 1 and _is_non_name_token(win_tokens[0]):
                continue
            if win_len > 1 and (
                _is_non_name_token(win_tokens[0])
                or any(
                    t in _STOPWORDS
                    or (numbers.parse_number_tokens([t], 0)[0] is not None)
                    for t in win_tokens
                )
            ):
                continue
            phrase = " ".join(win_tokens)
            if len(phrase) < 2:
                continue
            res = matcher.match_item(phrase, catalog, threshold=threshold)
            if res.item is not None:
                candidates.append((res.score, win_len, i, i + win_len, res.item))

    # Sort by highest score, then longest window, then earliest position
    candidates.sort(key=lambda c: (-c[0], -c[1], c[2]))

    used_indices: set[int] = set(blocked_indices)
    chosen: list[tuple[int, int, CatalogItem]] = []
    for _score, _wlen, start, end, item in candidates:
        if any(idx in used_indices for idx in range(start, end)):
            continue
        chosen.append((start, end, item))
        used_indices.update(range(start, end))

    chosen.sort(key=lambda c: c[0])
    return chosen, used_indices


def _build_qty_chunks(
    tokens: list[str],
    blocked_indices: set[int],
) -> list[tuple[int, int, float | int, str | None]]:
    """Combine number spans with an immediately following unit token when present."""
    num_spans = _extract_safe_number_spans(tokens, blocked_indices)
    chunks: list[tuple[int, int, float | int, str | None]] = []
    for start, end, val in num_spans:
        unit: str | None = None
        chunk_end = end
        if end < len(tokens) and end not in blocked_indices:
            norm_u = units.normalize_unit(tokens[end])
            if norm_u is not None:
                unit = norm_u
                chunk_end = end + 1
        chunks.append((start, chunk_end, val, unit))
    return chunks


def _assign_quantities_to_items(
    tokens: list[str],
    item_spans: list[tuple[int, int, CatalogItem]],
    qty_chunks: list[tuple[int, int, float | int, str | None]],
) -> list[ParsedItem]:
    """Attach closest left quantity chunk (else right) to each matched catalog item."""
    used_chunks: set[int] = set()
    parsed_items: list[ParsedItem] = []

    for idx, (i_start, i_end, item) in enumerate(item_spans):
        prev_end = item_spans[idx - 1][1] if idx > 0 else 0
        next_start = item_spans[idx + 1][0] if idx + 1 < len(item_spans) else len(tokens)

        chosen_chunk_idx: int | None = None
        best_dist = 10**9

        # 1. Closest chunk on the LEFT (not crossing a conjunction or previous item)
        for c_idx, (c_start, c_end, _val, _unit) in enumerate(qty_chunks):
            if c_idx in used_chunks:
                continue
            if c_end <= i_start and c_start >= prev_end:
                between = tokens[c_end:i_start]
                if any(t in _CONJUNCTIONS for t in between):
                    continue
                dist = i_start - c_end
                if dist < best_dist:
                    best_dist = dist
                    chosen_chunk_idx = c_idx

        # 2. Otherwise closest chunk on the RIGHT (not crossing a conjunction or next item)
        if chosen_chunk_idx is None:
            best_dist = 10**9
            for c_idx, (c_start, c_end, _val, _unit) in enumerate(qty_chunks):
                if c_idx in used_chunks:
                    continue
                if c_start >= i_end and c_end <= next_start:
                    between = tokens[i_end:c_start]
                    if any(t in _CONJUNCTIONS for t in between):
                        continue
                    dist = c_start - i_end
                    if dist < best_dist:
                        best_dist = dist
                        chosen_chunk_idx = c_idx

        if chosen_chunk_idx is not None:
            used_chunks.add(chosen_chunk_idx)
            _, _, qty_val, unit_val = qty_chunks[chosen_chunk_idx]
            parsed_items.append(
                ParsedItem(
                    name=item.name,
                    qty=float(qty_val),
                    unit=unit_val or item.unit,
                )
            )
        else:
            parsed_items.append(ParsedItem(name=item.name, qty=1.0, unit=item.unit))

    return parsed_items


def _extract_unknown_bill_items(
    tokens: list[str],
    blocked_indices: set[int],
) -> list[ParsedItem]:
    """Detect unknown item + qty + unit (e.g. 'kurkure 2 packet' or '2 packet kurkure')."""
    qty_chunks = _build_qty_chunks(tokens, blocked_indices)
    chunks_with_unit = [c for c in qty_chunks if c[3] is not None]
    if not chunks_with_unit:
        return []

    chunk_indices = set(blocked_indices)
    for c_start, c_end, _val, _unit in chunks_with_unit:
        chunk_indices.update(range(c_start, c_end))

    items: list[ParsedItem] = []
    for c_start, c_end, val, unit_val in chunks_with_unit:
        # Look left or right for 1-2 candidate item tokens
        left_tokens: list[str] = []
        for j in range(c_start - 1, max(-1, c_start - 3), -1):
            if j in chunk_indices or _is_non_name_token(tokens[j]):
                break
            left_tokens.insert(0, tokens[j])

        right_tokens: list[str] = []
        for j in range(c_end, min(len(tokens), c_end + 2)):
            if j in chunk_indices or _is_non_name_token(tokens[j]):
                break
            right_tokens.append(tokens[j])

        name_tokens = right_tokens if right_tokens else left_tokens
        if name_tokens:
            raw_name = " ".join(name_tokens)
            items.append(
                ParsedItem(
                    name=_title_case_if_roman(raw_name),
                    qty=float(val),
                    unit=unit_val,
                )
            )
    return items


def _extract_amount(tokens: list[str], blocked_indices: set[int]) -> float | None:
    """Extract spoken rupee amount for add_credit / record_payment / correction."""
    qty_chunks = _build_qty_chunks(tokens, blocked_indices)
    if not qty_chunks:
        return None

    # 1. Prefer number adjacent to a currency word (rupaye, rs, etc.)
    for start, end, val, unit in qty_chunks:
        if unit is not None:
            continue
        prev_tok = tokens[start - 1] if start > 0 else ""
        next_tok = tokens[end] if end < len(tokens) else ""
        if prev_tok in _CURRENCY_WORDS or next_tok in _CURRENCY_WORDS:
            return float(val)

    # 2. Otherwise the number not attached to a unit
    no_unit = [val for _s, _e, val, unit in qty_chunks if unit is None]
    if no_unit:
        return float(no_unit[0])
    return None


def parse_transcript(
    transcript: str,
    catalog: Sequence[CatalogItem],
    customers: Sequence[Customer],
    *,
    has_pending: bool = False,
    threshold: int = 80,
) -> ParsedIntent:
    """Parse a shopkeeper transcript into a structured `ParsedIntent` without network calls."""
    tokens = preprocess(transcript)
    if not tokens:
        return ParsedIntent(intent="unknown")

    joined = " ".join(tokens)
    token_set = set(tokens)

    # Check correction first when pending exists or text explicitly refers to previous entry
    starts_with_negation = tokens[0] in _NEGATION_PREFIXES and len(tokens) > 1
    mentions_previous = bool(token_set & _PREVIOUS_WORDS)
    if (has_pending and starts_with_negation) or mentions_previous:
        return _parse_correction(tokens, catalog, customers, threshold)

    # Extract customer and mark its span as blocked for item/amount extraction
    customer_name, customer_indices = _extract_customer(tokens, customers, catalog, threshold)

    # Extract catalog items from remaining tokens
    item_spans, item_and_cust_indices = _extract_catalog_items(
        tokens, catalog, customer_indices, threshold
    )

    # Determine payment_type
    payment_type: str = (
        "credit" if (token_set & _CREDIT_PAYMENT_TYPE_WORDS) else "cash"
    )

    # 1. Payment: payment word + number + customer
    has_payment_word = bool(token_set & _PAYMENT_WORDS) or any(
        p in joined for p in _PAYMENT_PHRASES
    )
    amount = _extract_amount(tokens, customer_indices)
    if has_payment_word and amount is not None and customer_name is not None:
        return ParsedIntent(
            intent="record_payment",
            customer=customer_name,
            items=[],
            payment_type="cash",
            amount=amount,
        )

    # 2. Balance query: balance word + customer
    has_balance_word = bool(token_set & _BALANCE_WORDS) or any(
        p in joined for p in _BALANCE_PHRASES
    )
    if has_balance_word and customer_name is not None:
        return ParsedIntent(
            intent="query_balance",
            customer=customer_name,
        )

    # 3. Daily summary: summary word and no customer
    has_summary_word = bool(token_set & _SUMMARY_WORDS)
    if has_summary_word and customer_name is None:
        return ParsedIntent(intent="daily_summary")

    # 4. Flat credit: credit/khate/likh word + customer + number + NO catalog item
    has_flat_credit_word = bool(token_set & _FLAT_CREDIT_WORDS) or any(
        p in joined for p in _FLAT_CREDIT_PHRASES
    )
    if (
        has_flat_credit_word
        and customer_name is not None
        and amount is not None
        and not item_spans
    ):
        return ParsedIntent(
            intent="add_credit",
            customer=customer_name,
            items=[],
            payment_type="credit",
            amount=amount,
        )

    # 5. Bill: at least one catalog item found
    if item_spans:
        qty_chunks = _build_qty_chunks(tokens, item_and_cust_indices)
        parsed_items = _assign_quantities_to_items(tokens, item_spans, qty_chunks)
        return ParsedIntent(
            intent="create_bill",
            customer=customer_name,
            items=parsed_items,
            payment_type=payment_type,  # type: ignore[arg-type]
            amount=None,
        )

    # 5b. Unknown item bill (e.g., "kurkure 2 packet")
    unknown_items = _extract_unknown_bill_items(tokens, customer_indices)
    if unknown_items and not has_payment_word and not has_balance_word:
        return ParsedIntent(
            intent="create_bill",
            customer=customer_name,
            items=unknown_items,
            payment_type=payment_type,  # type: ignore[arg-type]
            amount=None,
        )

    # 6. Fallback correction check if starts with negation even without has_pending
    if starts_with_negation:
        return _parse_correction(tokens, catalog, customers, threshold)

    return ParsedIntent(intent="unknown")


def _parse_correction(
    tokens: list[str],
    catalog: Sequence[CatalogItem],
    customers: Sequence[Customer],
    threshold: int,
) -> ParsedIntent:
    """Parse a correction utterance ('nahi, 3 kilo', 'pichla entry 500 kar do', etc.)."""
    # Strip leading negation/previous filler words
    start = 0
    while start < len(tokens) and tokens[start] in (
        _NEGATION_PREFIXES | _PREVIOUS_WORDS | {"entry", "bill", "wala", "एंट्री"}
    ):
        start += 1

    sub_tokens = tokens[start:] if start < len(tokens) else tokens
    if not sub_tokens:
        return ParsedIntent(intent="unknown")

    sub_set = set(sub_tokens)

    # Payment type switch
    payment_type: str | None = None
    if sub_set & _CREDIT_PAYMENT_TYPE_WORDS:
        payment_type = "credit"
    elif sub_set & _CASH_PAYMENT_TYPE_WORDS:
        payment_type = "cash"

    # Customer override
    customer_name, customer_indices = _extract_customer(
        sub_tokens, customers, catalog, threshold
    )

    # Catalog items in correction
    item_spans, blocked = _extract_catalog_items(
        sub_tokens, catalog, customer_indices, threshold
    )
    qty_chunks = _build_qty_chunks(sub_tokens, blocked)

    parsed_items: list[ParsedItem] = []
    if item_spans:
        for idx, (i_start, i_end, item) in enumerate(item_spans):
            # Look for qty+unit attached
            assigned = _assign_quantities_to_items(sub_tokens, [(i_start, i_end, item)], qty_chunks)
            # If user said "nahi, doodh bhi" with no qty in correction, keep qty=None so flow knows to add 1
            if not qty_chunks:
                parsed_items.append(ParsedItem(name=item.name, qty=None, unit=None))
            else:
                parsed_items.extend(assigned)
    else:
        # No item named: check for qty + unit ("nahi, 3 kilo") vs plain amount ("nahi, 500 kar do")
        chunks_with_unit = [c for c in qty_chunks if c[3] is not None]
        if chunks_with_unit:
            _, _, val, unit_val = chunks_with_unit[0]
            parsed_items.append(ParsedItem(name=None, qty=float(val), unit=unit_val))

    amount: float | None = None
    if not parsed_items:
        amount = _extract_amount(sub_tokens, customer_indices)

    if not parsed_items and payment_type is None and customer_name is None and amount is None:
        return ParsedIntent(intent="unknown")

    return ParsedIntent(
        intent="correct_last",
        customer=customer_name,
        items=parsed_items,
        payment_type=payment_type,  # type: ignore[arg-type]
        amount=amount,
    )
