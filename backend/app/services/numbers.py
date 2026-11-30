"""Number parsing for digits, Devanagari numerals, and Hindi/Hinglish/English number words."""

from __future__ import annotations

import re

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_UNITS_MAP: dict[str, float] = {
    "zero": 0,
    "shunya": 0,
    "शून्य": 0,
    "ek": 1,
    "एक": 1,
    "one": 1,
    "do": 2,
    "दो": 2,
    "two": 2,
    "teen": 3,
    "तीन": 3,
    "three": 3,
    "char": 4,
    "chaar": 4,
    "चार": 4,
    "four": 4,
    "paanch": 5,
    "panch": 5,
    "पांच": 5,
    "पाँच": 5,
    "five": 5,
    "chhe": 6,
    "chhah": 6,
    "cheh": 6,
    "छह": 6,
    "छः": 6,
    "six": 6,
    "saat": 7,
    "sat": 7,
    "सात": 7,
    "seven": 7,
    "aath": 8,
    "ath": 8,
    "आठ": 8,
    "eight": 8,
    "nau": 9,
    "नौ": 9,
    "nine": 9,
    "das": 10,
    "दस": 10,
    "ten": 10,
    # Common 11-19 in Roman/Devanagari/English
    "gyarah": 11,
    "ग्यारह": 11,
    "eleven": 11,
    "barah": 12,
    "बारह": 12,
    "twelve": 12,
    "terah": 13,
    "तेरह": 13,
    "thirteen": 13,
    "chaudah": 14,
    "चौदह": 14,
    "fourteen": 14,
    "pandrah": 15,
    "पंद्रह": 15,
    "fifteen": 15,
    "solah": 16,
    "सोलह": 16,
    "sixteen": 16,
    "satrah": 17,
    "सत्रह": 17,
    "seventeen": 17,
    "atharah": 18,
    "अठारह": 18,
    "eighteen": 18,
    "unnis": 19,
    "उन्नीस": 19,
    "nineteen": 19,
    # Tens
    "bees": 20,
    "बीस": 20,
    "twenty": 20,
    "tees": 30,
    "तीस": 30,
    "thirty": 30,
    "chalis": 40,
    "chaalis": 40,
    "चालीस": 40,
    "forty": 40,
    "pachas": 50,
    "pachaas": 50,
    "पचास": 50,
    "fifty": 50,
    "saath": 60,
    "साठ": 60,
    "sixty": 60,
    "sattar": 70,
    "सत्तर": 70,
    "seventy": 70,
    "assi": 80,
    "अस्सी": 80,
    "eighty": 80,
    "nabbe": 90,
    "नब्बे": 90,
    "ninety": 90,
    # Common 25, 75 etc.
    "pachis": 25,
    "pachchis": 25,
    "पच्चीस": 25,
    "pachhattar": 75,
    "पचहत्तर": 75,
}

_FRACTION_STANDALONE: dict[str, float] = {
    "aadha": 0.5,
    "adha": 0.5,
    "आधा": 0.5,
    "half": 0.5,
    "dedh": 1.5,
    "डेढ़": 1.5,
    "डेढ": 1.5,
    "dhai": 2.5,
    "dhaai": 2.5,
    "adhai": 2.5,
    "ढाई": 2.5,
}

_SAU_WORDS = {"sau", "सौ", "hundred"}
_HAZAAR_WORDS = {"hazaar", "hajar", "हज़ार", "हजार", "thousand"}
_SAVA_WORDS = {"sava", "sawa", "सवा"}
_PAUNE_WORDS = {"paune", "पौने"}
_SAADE_WORDS = {"saade", "sade", "saadhe", "साढ़े", "साढे"}

_NUMERIC_RE = re.compile(r"^\d+(?:,\d+)*(?:\.\d+)?$")


def normalize_digits(text: str) -> str:
    """Convert Devanagari digits (०-९) to ASCII digits (0-9)."""
    return text.translate(DEVANAGARI_DIGITS)


def _parse_numeric_token(token: str) -> float | None:
    """Parse an ASCII/Devanagari digit token like '2', '2.5', or '1,200'."""
    norm = normalize_digits(token.strip())
    if not _NUMERIC_RE.match(norm):
        return None
    val = float(norm.replace(",", ""))
    return int(val) if val.is_integer() else val


def _parse_simple_base(token: str) -> float | None:
    """Parse a single non-compound number token (digit or base word)."""
    num = _parse_numeric_token(token)
    if num is not None:
        return num
    low = token.lower()
    if low in _UNITS_MAP:
        return _UNITS_MAP[low]
    if low in _FRACTION_STANDALONE:
        return _FRACTION_STANDALONE[low]
    return None


def _clean_num(value: float) -> float | int:
    """Return int when float has zero fractional part, else rounded float."""
    if abs(value - round(value)) < 1e-9:
        return int(round(value))
    return round(value, 6)


def parse_number_tokens(tokens: list[str], start: int = 0) -> tuple[float | int | None, int]:
    """Parse a number expression starting at `tokens[start]`.

    Returns `(value, tokens_consumed)`. If no number starts at `start`, returns `(None, 0)`.
    Supports digits, decimals, Devanagari numerals, Hindi fractions (`dedh`, `dhai`, `aadha`,
    `sava`, `paune`, `saade`), and compound multipliers (`sau`, `hazaar`).
    """
    n = len(tokens)
    if start >= n:
        return None, 0

    tok = normalize_digits(tokens[start]).lower()
    idx = start
    base: float | None = None

    # 1. Prefix fraction modifiers: sava, paune, saade
    if tok in _SAVA_WORDS:
        if idx + 1 < n:
            nxt = normalize_digits(tokens[idx + 1]).lower()
            if nxt in _SAU_WORDS:
                base = 125
                idx += 2
            elif nxt in _HAZAAR_WORDS:
                base = 1250
                idx += 2
            else:
                nxt_val = _parse_simple_base(nxt)
                if nxt_val is not None:
                    base = nxt_val + 0.25
                    idx += 2
                else:
                    base = 1.25
                    idx += 1
        else:
            base = 1.25
            idx += 1

    elif tok in _PAUNE_WORDS:
        if idx + 1 < n:
            nxt = normalize_digits(tokens[idx + 1]).lower()
            if nxt in _SAU_WORDS:
                base = 75
                idx += 2
            elif nxt in _HAZAAR_WORDS:
                base = 750
                idx += 2
            else:
                nxt_val = _parse_simple_base(nxt)
                if nxt_val is not None:
                    base = nxt_val - 0.25
                    idx += 2
                else:
                    base = 0.75
                    idx += 1
        else:
            base = 0.75
            idx += 1

    elif tok in _SAADE_WORDS:
        if idx + 1 >= n:
            return None, 0
        nxt = normalize_digits(tokens[idx + 1]).lower()
        if nxt in _SAU_WORDS:
            base = 150
            idx += 2
        elif nxt in _HAZAAR_WORDS:
            base = 1500
            idx += 2
        else:
            nxt_val = _parse_simple_base(nxt)
            if nxt_val is None:
                return None, 0
            base = nxt_val + 0.5
            idx += 2

    elif tok in _SAU_WORDS:
        base = 100
        idx += 1
        if idx < n:
            rem_val, rem_len = parse_number_tokens(tokens, idx)
            if rem_val is not None and rem_val < 100:
                base += rem_val
                idx += rem_len
        return _clean_num(base), idx - start

    elif tok in _HAZAAR_WORDS:
        base = 1000
        idx += 1
        if idx < n:
            rem_val, rem_len = parse_number_tokens(tokens, idx)
            if rem_val is not None and rem_val < 1000:
                base += rem_val
                idx += rem_len
        return _clean_num(base), idx - start

    else:
        base = _parse_simple_base(tok)
        if base is None:
            return None, 0
        idx += 1

    # 2. Check trailing multipliers: hazaar / sau
    if idx < n:
        mult_tok = normalize_digits(tokens[idx]).lower()
        if mult_tok in _HAZAAR_WORDS:
            total = base * 1000
            idx += 1
            if idx < n:
                rem_val, rem_len = parse_number_tokens(tokens, idx)
                if rem_val is not None and rem_val < 1000:
                    total += rem_val
                    idx += rem_len
            return _clean_num(total), idx - start

        if mult_tok in _SAU_WORDS:
            total = base * 100
            idx += 1
            if idx < n:
                rem_val, rem_len = parse_number_tokens(tokens, idx)
                if rem_val is not None and rem_val < 100:
                    total += rem_val
                    idx += rem_len
            return _clean_num(total), idx - start

    return _clean_num(base), idx - start


def extract_number_spans(tokens: list[str]) -> list[tuple[int, int, float | int]]:
    """Find all non-overlapping number spans `(start_idx, end_idx_exclusive, value)`."""
    spans: list[tuple[int, int, float | int]] = []
    i = 0
    while i < len(tokens):
        val, consumed = parse_number_tokens(tokens, i)
        if val is not None and consumed > 0:
            spans.append((i, i + consumed, val))
            i += consumed
        else:
            i += 1
    return spans


def _tokenize_for_number(text: str) -> list[str]:
    """Normalize digits and strip punctuation (preserving decimal dots and thousand commas)."""
    cleaned = normalize_digits(text).replace("₹", " ")
    # Turn non-decimal dots (e.g. '50.', 'Rs.50', 'Fifty.') into spaces
    cleaned = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", cleaned)
    cleaned = re.sub(r"(?<!\d),(?!\d)|,(?!\d{3})", " ", cleaned)
    cleaned = re.sub(r"[/\-?!।|;:\"'()\[\]{}]+", " ", cleaned)
    return [t for t in cleaned.split() if t]


def parse_number(text: str) -> float | int | None:
    """Extract the first valid number expression from a short text snippet."""
    tokens = _tokenize_for_number(text)
    for i in range(len(tokens)):
        val, consumed = parse_number_tokens(tokens, i)
        if val is not None and consumed > 0:
            return val
    return None


def parse_price(text: str) -> float | int | None:
    """Extract spoken price from a clarification answer (e.g. '50.', 'Rs. 50', '1 kg 50 rupees')."""
    from app.services import units as units_mod

    tokens = _tokenize_for_number(text)
    spans = extract_number_spans(tokens)
    if not spans:
        return None
    if len(spans) == 1:
        return spans[0][2]

    currency_words = {"rupaye", "rupees", "rupee", "rs", "रुपये", "रुपए", "रुपया", "ka", "का"}
    for start, end, val in spans:
        prev_tok = tokens[start - 1].lower() if start > 0 else ""
        next_tok = tokens[end].lower() if end < len(tokens) else ""
        if prev_tok in currency_words or next_tok in currency_words:
            return val

    for start, end, val in spans:
        next_tok = tokens[end].lower() if end < len(tokens) else ""
        if not units_mod.is_unit_token(next_tok):
            return val

    return spans[-1][2]
