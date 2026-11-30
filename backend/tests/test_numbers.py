"""Unit tests for number parsing (digits, Devanagari, Hindi words and fractions)."""

from app.services.numbers import extract_number_spans, normalize_digits, parse_number


def test_digits_and_decimals() -> None:
    assert parse_number("2") == 2
    assert parse_number("2.5") == 2.5
    assert parse_number("1,200") == 1200
    assert normalize_digits("२५०") == "250"
    assert parse_number("२० रुपये") == 20


def test_hindi_fractions_and_words() -> None:
    assert parse_number("dedh") == 1.5
    assert parse_number("dhai") == 2.5
    assert parse_number("aadha") == 0.5
    assert parse_number("sava") == 1.25
    assert parse_number("paune") == 0.75
    assert parse_number("sava do") == 2.25
    assert parse_number("paune do") == 1.75
    assert parse_number("saade teen") == 3.5


def test_compound_sau_and_hazaar() -> None:
    assert parse_number("dhai sau") == 250
    assert parse_number("paanch sau") == 500
    assert parse_number("teen sau pachas") == 350
    assert parse_number("do hazaar") == 2000
    assert parse_number("do hazaar paanch sau") == 2500


def test_devanagari_number_words() -> None:
    assert parse_number("डेढ़ किलो") == 1.5
    assert parse_number("ढाई सौ ग्राम") == 250
    assert parse_number("पांच सौ") == 500
    assert parse_number("तीन सौ पचास") == 350
    assert parse_number("सवा दो") == 2.25
    assert parse_number("पौने दो") == 1.75
    assert parse_number("साढ़े तीन") == 3.5


def test_extract_number_spans() -> None:
    tokens = ["2", "kilo", "chawal", "aur", "dhai", "sau", "gram", "jeera"]
    spans = extract_number_spans(tokens)
    assert spans == [(0, 1, 2), (4, 6, 250)]
