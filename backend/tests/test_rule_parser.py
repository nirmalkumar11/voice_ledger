"""Tests for rule_parser across Roman and Devanagari transcripts."""

import json
import pytest

from app.models import CatalogItem, Customer
from app.seed import SEED_CATALOG, SEED_CUSTOMERS
from app.services.rule_parser import parse_transcript


@pytest.fixture
def seed_data() -> tuple[list[CatalogItem], list[Customer]]:
    catalog = [
        CatalogItem(
            id=i + 1,
            name=str(row["name"]),
            unit=str(row["unit"]),
            price_paise=int(row["price"]) * 100,
            aliases=json.dumps(row["aliases"], ensure_ascii=False),
            added_by_voice=False,
        )
        for i, row in enumerate(SEED_CATALOG)
    ]
    customers = [
        Customer(
            id=i + 1,
            name=str(row["name"]),
            aliases=json.dumps(row["aliases"], ensure_ascii=False),
            phone=str(row["phone"]),
        )
        for i, row in enumerate(SEED_CUSTOMERS)
    ]
    return catalog, customers


def test_bill_credit_roman_and_devanagari(seed_data: tuple[list[CatalogItem], list[Customer]]) -> None:
    catalog, customers = seed_data

    # Row 1
    res = parse_transcript(
        "Ramesh Sharma ko 2 kilo chawal aur 1 litre tel udhaar", catalog, customers
    )
    assert res.intent == "create_bill"
    assert res.customer == "Ramesh Sharma"
    assert res.payment_type == "credit"
    assert [(i.name, i.qty, i.unit) for i in res.items] == [
        ("Chawal", 2.0, "kg"),
        ("Tel", 1.0, "l"),
    ]

    # Row 12 (Devanagari)
    res_dev = parse_transcript("रमेश शर्मा को 2 किलो चावल उधार", catalog, customers)
    assert res_dev.intent == "create_bill"
    assert res_dev.customer == "Ramesh Sharma"
    assert res_dev.payment_type == "credit"
    assert [(i.name, i.qty, i.unit) for i in res_dev.items] == [("Chawal", 2.0, "kg")]


def test_bill_cash_no_customer_and_quantities(seed_data: tuple[list[CatalogItem], list[Customer]]) -> None:
    catalog, customers = seed_data

    # Row 2
    res = parse_transcript("2 kilo chawal aur ek Parle-G", catalog, customers)
    assert res.intent == "create_bill"
    assert res.customer is None
    assert res.payment_type == "cash"
    assert [(i.name, i.qty) for i in res.items] == [("Chawal", 2.0), ("Parle-G", 1.0)]

    # Row 4
    res4 = parse_transcript("dedh kilo cheeni", catalog, customers)
    assert res4.intent == "create_bill"
    assert res4.items[0].name == "Cheeni"
    assert res4.items[0].qty == 1.5
    assert res4.items[0].unit == "kg"

    # Row 5
    res5 = parse_transcript("100 gram haldi", catalog, customers)
    assert res5.items[0].name == "Haldi"
    assert res5.items[0].qty == 100.0
    assert res5.items[0].unit == "g"

    # Row 6
    res6 = parse_transcript("dhai sau gram jeera", catalog, customers)
    assert res6.items[0].name == "Jeera"
    assert res6.items[0].qty == 250.0
    assert res6.items[0].unit == "g"

    # Row 7 (number on right)
    res7 = parse_transcript("Maggi 3 packet", catalog, customers)
    assert res7.items[0].name == "Maggi"
    assert res7.items[0].qty == 3.0
    assert res7.items[0].unit == "packet"

    # Devanagari equivalents
    res_dev = parse_transcript("डेढ़ किलो चीनी", catalog, customers)
    assert res_dev.intent == "create_bill"
    assert res_dev.items[0].name == "Cheeni"
    assert res_dev.items[0].qty == 1.5


def test_ambiguous_and_new_customer(seed_data: tuple[list[CatalogItem], list[Customer]]) -> None:
    catalog, customers = seed_data

    # Row 3
    res3 = parse_transcript("Ramesh ko 1 kilo atta udhaar", catalog, customers)
    assert res3.intent == "create_bill"
    assert res3.customer == "Ramesh"
    assert res3.payment_type == "credit"

    # Row 13
    res13 = parse_transcript("Suresh ko 1 kilo atta udhaar", catalog, customers)
    assert res13.intent == "create_bill"
    assert res13.customer == "Suresh"
    assert res13.payment_type == "credit"

    # Devanagari new customer
    res13_dev = parse_transcript("सुरेश को १ किलो आटा उधार", catalog, customers)
    assert res13_dev.intent == "create_bill"
    assert res13_dev.customer == "सुरेश"
    assert res13_dev.items[0].name == "Atta"
    assert res13_dev.items[0].qty == 1.0


def test_credit_payment_balance_summary_and_unknown_item(
    seed_data: tuple[list[CatalogItem], list[Customer]],
) -> None:
    catalog, customers = seed_data

    # Row 8
    res8 = parse_transcript("Sunita ke khate mein 340 likh do", catalog, customers)
    assert res8.intent == "add_credit"
    assert res8.customer == "Sunita Devi"
    assert res8.amount == 340.0

    # Devanagari credit
    res8_dev = parse_transcript("सुनीता के खाते में ३४० लिख दो", catalog, customers)
    assert res8_dev.intent == "add_credit"
    assert res8_dev.customer == "Sunita Devi"
    assert res8_dev.amount == 340.0

    # Row 9
    res9 = parse_transcript("Sunita ne 200 diye", catalog, customers)
    assert res9.intent == "record_payment"
    assert res9.customer == "Sunita Devi"
    assert res9.amount == 200.0

    # Devanagari payment
    res9_dev = parse_transcript("सुनीता ने २०० दिए", catalog, customers)
    assert res9_dev.intent == "record_payment"
    assert res9_dev.customer == "Sunita Devi"
    assert res9_dev.amount == 200.0

    # Row 10 & 14
    res10 = parse_transcript("Sunita ka kitna baaki hai", catalog, customers)
    assert res10.intent == "query_balance"
    assert res10.customer == "Sunita Devi"

    res10_dev = parse_transcript("सुनीता का कितना बाकी है", catalog, customers)
    assert res10_dev.intent == "query_balance"
    assert res10_dev.customer == "Sunita Devi"

    res14 = parse_transcript("Suresh ka kitna baaki", catalog, customers)
    assert res14.intent == "query_balance"
    assert res14.customer == "Suresh"

    # Row 11
    res11 = parse_transcript("आज का हिसाब", catalog, customers)
    assert res11.intent == "daily_summary"
    assert parse_transcript("aaj ka hisaab", catalog, customers).intent == "daily_summary"

    # Row 15
    res15 = parse_transcript("kurkure 2 packet", catalog, customers)
    assert res15.intent == "create_bill"
    assert res15.items[0].name == "Kurkure"
    assert res15.items[0].qty == 2.0
    assert res15.items[0].unit == "packet"

    # Row 21
    assert parse_transcript("blah blah", catalog, customers).intent == "unknown"


def test_corrections(seed_data: tuple[list[CatalogItem], list[Customer]]) -> None:
    catalog, customers = seed_data

    c1 = parse_transcript("nahi, 3 kilo", catalog, customers, has_pending=True)
    assert c1.intent == "correct_last"
    assert c1.items[0].name is None
    assert c1.items[0].qty == 3.0
    assert c1.items[0].unit == "kg"

    c2 = parse_transcript("nahi, doodh bhi", catalog, customers, has_pending=True)
    assert c2.intent == "correct_last"
    assert c2.items[0].name == "Doodh"
    assert c2.items[0].qty is None

    c3 = parse_transcript("pichla entry 500 kar do", catalog, customers, has_pending=False)
    assert c3.intent == "correct_last"
    assert c3.amount == 500.0

    c4 = parse_transcript("नहीं, ३ किलो", catalog, customers, has_pending=True)
    assert c4.intent == "correct_last"
    assert c4.items[0].qty == 3.0
    assert c4.items[0].unit == "kg"


def test_unknown_products_and_filler_words(seed_data: tuple[list[CatalogItem], list[Customer]]) -> None:
    catalog, customers = seed_data

    # Unknown products that previously false-matched catalog items
    dm = parse_transcript("2 dairy milk", catalog, customers)
    assert dm.intent == "create_bill"
    assert [(i.name, i.qty, i.unit) for i in dm.items] == [("Dairy Milk", 2.0, "piece")]

    co = parse_transcript("1 bottle coconut oil", catalog, customers)
    assert co.intent == "create_bill"
    assert [(i.name, i.qty, i.unit) for i in co.items] == [("Coconut Oil", 1.0, "piece")]

    matar = parse_transcript("2 kg matar", catalog, customers)
    assert matar.intent == "create_bill"
    assert [(i.name, i.qty, i.unit) for i in matar.items] == [("Matar", 2.0, "kg")]

    candle = parse_transcript("1 candle", catalog, customers)
    assert candle.intent == "create_bill"
    assert [(i.name, i.qty, i.unit) for i in candle.items] == [("Candle", 1.0, "piece")]

    # English filler 'of' stripped cleanly; incomplete 'Add 2 packets of.' does not create 'Of'
    of_paneer = parse_transcript("2 kg of paneer", catalog, customers)
    assert [(i.name, i.qty, i.unit) for i in of_paneer.items] == [("Paneer", 2.0, "kg")]
    assert parse_transcript("Add 2 packets of.", catalog, customers).intent == "unknown"

    # Mixed known + unknown items in one utterance
    mixed = parse_transcript("1 litre doodh aur 2 kg paneer", catalog, customers)
    assert mixed.intent == "create_bill"
    assert [(i.name, i.qty, i.unit) for i in mixed.items] == [
        ("Doodh", 1.0, "l"),
        ("Paneer", 2.0, "kg"),
    ]

    # Bare unknown item on credit is create_bill (not flat add_credit of ₹2)
    cred_samosa = parse_transcript("Ramesh Sharma ko 2 samosa udhaar", catalog, customers)
    assert cred_samosa.intent == "create_bill"
    assert cred_samosa.customer == "Ramesh Sharma"
    assert cred_samosa.payment_type == "credit"
    assert [(i.name, i.qty, i.unit) for i in cred_samosa.items] == [("Samosa", 2.0, "piece")]
