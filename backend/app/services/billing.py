"""Exact money arithmetic in paise using Decimal."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP


def rupees_to_paise(rupees: Decimal | float | int) -> int:
    """Convert a rupee amount to integer paise using ROUND_HALF_UP."""
    dec = rupees if isinstance(rupees, Decimal) else Decimal(str(rupees))
    return int((dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def paise_to_rupees(paise: int) -> int | float:
    """Convert integer paise to rupees as int when whole, else float with <= 2 decimals."""
    if paise % 100 == 0:
        return paise // 100
    dec = (Decimal(paise) / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(dec)


def clean_qty(qty: Decimal | float | int) -> int | float:
    """Format quantity cleanly as int when whole, else float without trailing noise."""
    dec = qty if isinstance(qty, Decimal) else Decimal(str(qty))
    normalized = dec.normalize()
    if normalized == normalized.to_integral_value():
        return int(normalized)
    return float(round(dec, 4))


def calc_line_total_paise(qty_in_catalog_unit: Decimal | float | int, price_paise: int) -> int:
    """Compute line total in paise with Decimal ROUND_HALF_UP."""
    qty_dec = (
        qty_in_catalog_unit
        if isinstance(qty_in_catalog_unit, Decimal)
        else Decimal(str(qty_in_catalog_unit))
    )
    total = (qty_dec * Decimal(price_paise)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(total)


def calc_bill_total_paise(line_totals_paise: list[int]) -> int:
    """Sum line totals in paise."""
    return sum(line_totals_paise)


def compute_transaction_split(
    tx_type: str,
    payment_type: str | None,
    amount_paise: int,
) -> tuple[int, int, int]:
    """Return `(total_paise, cash_paise, credit_paise)` for a transaction type.

    Matches spec section 9.2:
    - cash bill: total, total, 0
    - credit bill: total, 0, total
    - flat credit: amount, 0, amount
    - payment: 0, amount, 0
    """
    if tx_type == "bill":
        if payment_type == "credit":
            return amount_paise, 0, amount_paise
        return amount_paise, amount_paise, 0
    if tx_type == "credit":
        return amount_paise, 0, amount_paise
    if tx_type == "payment":
        return 0, amount_paise, 0
    raise ValueError(f"Unsupported transaction type: {tx_type}")
