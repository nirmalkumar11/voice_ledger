"""Unit alias normalization and conversions to catalog units."""

from __future__ import annotations

from decimal import Decimal

UNIT_ALIASES: dict[str, str] = {
    "kilo": "kg",
    "kg": "kg",
    "kgs": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "किलो": "kg",
    "केजी": "kg",
    "किलोग्राम": "kg",
    "किग्रा": "kg",
    "gram": "g",
    "grams": "g",
    "gm": "g",
    "gms": "g",
    "g": "g",
    "ग्राम": "g",
    "litre": "l",
    "litres": "l",
    "liter": "l",
    "liters": "l",
    "ltr": "l",
    "ltrs": "l",
    "l": "l",
    "लीटर": "l",
    "लीटर्स": "l",
    "लिटर": "l",
    "ml": "ml",
    "millilitre": "ml",
    "millilitres": "ml",
    "milliliter": "ml",
    "milliliters": "ml",
    "मिली": "ml",
    "मिलीलीटर": "ml",
    "packet": "packet",
    "packets": "packet",
    "pkt": "packet",
    "pkts": "packet",
    "पैकेट": "packet",
    "पैकेट्स": "packet",
    "piece": "piece",
    "pieces": "piece",
    "pcs": "piece",
    "pc": "piece",
    "nag": "piece",
    "नग": "piece",
    "पीस": "piece",
    "पीसेस": "piece",
    "dozen": "dozen",
    "dozens": "dozen",
    "darjan": "dozen",
    "दर्जन": "dozen",
    "bottle": "piece",
    "bottles": "piece",
    "बोतल": "piece",
    "pack": "packet",
    "packs": "packet",
    "pouch": "packet",
    "pouches": "packet",
    "sachet": "packet",
    "sachets": "packet",
    "box": "piece",
    "boxes": "piece",
    "jar": "piece",
    "jars": "piece",
    "tin": "piece",
    "tins": "piece",
    "cup": "piece",
    "cups": "piece",
    "bar": "piece",
    "bars": "piece",
    "tube": "piece",
    "tubes": "piece",
    "roll": "piece",
    "rolls": "piece",
    "plate": "piece",
    "plates": "piece",
    "dibba": "piece",
    "डिब्बा": "piece",
    "peti": "piece",
    "पेटी": "piece",
    "bori": "piece",
    "बोरी": "piece",
    "bag": "piece",
    "bags": "piece",
}

_CONVERSION_FACTORS: dict[tuple[str, str], Decimal] = {
    ("g", "kg"): Decimal("0.001"),
    ("kg", "g"): Decimal("1000"),
    ("ml", "l"): Decimal("0.001"),
    ("l", "ml"): Decimal("1000"),
    ("dozen", "piece"): Decimal("12"),
    ("piece", "dozen"): Decimal("1") / Decimal("12"),
}


def normalize_unit(unit_text: str | None) -> str | None:
    """Normalize a spoken unit string to a canonical unit, or return None if unknown."""
    if not unit_text:
        return None
    return UNIT_ALIASES.get(unit_text.strip().lower())


def is_unit_token(token: str) -> bool:
    """Return True if token is a recognized unit alias."""
    return token.strip().lower() in UNIT_ALIASES


def convert_to_catalog_unit(
    qty: Decimal | float | int,
    spoken_unit: str | None,
    catalog_unit: str,
) -> tuple[Decimal, bool]:
    """Convert quantity from spoken_unit to catalog_unit.

    Returns `(converted_qty, unit_mismatch)`.
    When `spoken_unit` is None or matches `catalog_unit`, no conversion is needed.
    When `spoken_unit` cannot convert to `catalog_unit` (e.g. `packet` -> `kg`),
    returns `(Decimal(str(qty)), True)` so the billing code still produces a line total
    while surfacing a `unit_mismatch` warning.
    """
    qty_dec = qty if isinstance(qty, Decimal) else Decimal(str(qty))
    if not spoken_unit:
        return qty_dec, False

    norm_from = normalize_unit(spoken_unit) or spoken_unit.strip().lower()
    norm_to = normalize_unit(catalog_unit) or catalog_unit.strip().lower()

    if norm_from == norm_to:
        return qty_dec, False

    factor = _CONVERSION_FACTORS.get((norm_from, norm_to))
    if factor is not None:
        return qty_dec * factor, False

    return qty_dec, True
