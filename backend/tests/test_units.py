"""Unit tests for unit normalization and conversion."""

from decimal import Decimal

from app.services.units import convert_to_catalog_unit, normalize_unit


def test_normalize_unit_aliases() -> None:
    assert normalize_unit("kilo") == "kg"
    assert normalize_unit("किलो") == "kg"
    assert normalize_unit("gm") == "g"
    assert normalize_unit("ग्राम") == "g"
    assert normalize_unit("litre") == "l"
    assert normalize_unit("लीटर") == "l"
    assert normalize_unit("ml") == "ml"
    assert normalize_unit("pkt") == "packet"
    assert normalize_unit("पैकेट") == "packet"
    assert normalize_unit("pcs") == "piece"
    assert normalize_unit("नग") == "piece"
    assert normalize_unit("दर्जन") == "dozen"


def test_unit_conversions() -> None:
    qty, mismatch = convert_to_catalog_unit(100, "g", "kg")
    assert qty == Decimal("0.100")
    assert mismatch is False

    qty, mismatch = convert_to_catalog_unit(250, "ml", "l")
    assert qty == Decimal("0.250")
    assert mismatch is False

    qty, mismatch = convert_to_catalog_unit(2, "dozen", "piece")
    assert qty == Decimal("24")
    assert mismatch is False


def test_unit_mismatch_warning() -> None:
    qty, mismatch = convert_to_catalog_unit(2, "packet", "kg")
    assert qty == Decimal("2")
    assert mismatch is True
