"""Unit tests for billing paise arithmetic and balance computation."""

from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Customer, Transaction
from app.services.billing import (
    calc_bill_total_paise,
    calc_line_total_paise,
    compute_transaction_split,
    paise_to_rupees,
)
from app.services.ledger import get_customer_balance_paise


def test_line_rounding_and_totals() -> None:
    # 0.1 kg * ₹220 (22000 paise) = 2200 paise = ₹22
    haldi_paise = calc_line_total_paise(Decimal("0.1"), 22000)
    assert haldi_paise == 2200
    assert paise_to_rupees(haldi_paise) == 22

    # 1.5 kg * ₹44 (4400 paise) = 6600 paise = ₹66
    cheeni_paise = calc_line_total_paise(Decimal("1.5"), 4400)
    assert cheeni_paise == 6600
    assert paise_to_rupees(cheeni_paise) == 66

    # Multi-line total
    total = calc_bill_total_paise([haldi_paise, cheeni_paise])
    assert total == 8800
    assert paise_to_rupees(total) == 88

    # Half-up rounding: 0.335 * 100 paise = 33.5 -> 34 paise
    assert calc_line_total_paise(Decimal("0.335"), 100) == 34


def test_transaction_split_rules() -> None:
    assert compute_transaction_split("bill", "cash", 10000) == (10000, 10000, 0)
    assert compute_transaction_split("bill", "credit", 10000) == (10000, 0, 10000)
    assert compute_transaction_split("credit", "credit", 34000) == (34000, 0, 34000)
    assert compute_transaction_split("payment", "cash", 20000) == (0, 20000, 0)


def test_balance_excludes_voided_transactions() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()

    cust = Customer(name="Sunita Devi", aliases='["sunita"]', phone="9876500003")
    db.add(cust)
    db.flush()

    db.add(Transaction(customer_id=cust.id, type="credit", total_paise=34000, credit_paise=34000, cash_paise=0))
    db.add(Transaction(customer_id=cust.id, type="payment", total_paise=0, credit_paise=0, cash_paise=20000))
    # Voided transaction should be ignored
    db.add(
        Transaction(
            customer_id=cust.id,
            type="credit",
            total_paise=50000,
            credit_paise=50000,
            cash_paise=0,
            voided=True,
        )
    )
    db.commit()

    assert get_customer_balance_paise(db, cust.id) == 14000
    db.close()
