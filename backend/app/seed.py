"""Initial seed data for catalog items and customers."""

from __future__ import annotations

import json
from sqlalchemy.orm import Session

from app.models import CatalogItem, Customer

SEED_CATALOG: list[dict[str, object]] = [
    {"name": "Chawal", "unit": "kg", "price": 60, "aliases": ["rice", "chaval", "चावल"]},
    {"name": "Atta", "unit": "kg", "price": 45, "aliases": ["aata", "flour", "आटा"]},
    {"name": "Cheeni", "unit": "kg", "price": 44, "aliases": ["chini", "sugar", "चीनी"]},
    {"name": "Namak", "unit": "kg", "price": 20, "aliases": ["salt", "नमक"]},
    {"name": "Tel", "unit": "l", "price": 150, "aliases": ["oil", "sarson tel", "तेल"]},
    {"name": "Dal", "unit": "kg", "price": 130, "aliases": ["daal", "toor dal", "arhar", "दाल"]},
    {"name": "Chai Patti", "unit": "packet", "price": 110, "aliases": ["chaipatti", "tea", "चाय पत्ती"]},
    {"name": "Doodh", "unit": "l", "price": 56, "aliases": ["milk", "दूध"]},
    {"name": "Parle-G", "unit": "packet", "price": 10, "aliases": ["parle g", "parleg", "biscuit", "पारले जी"]},
    {"name": "Maggi", "unit": "packet", "price": 14, "aliases": ["noodles", "मैगी"]},
    {"name": "Sabun", "unit": "piece", "price": 35, "aliases": ["soap", "साबुन"]},
    {"name": "Haldi", "unit": "kg", "price": 220, "aliases": ["turmeric", "हल्दी"]},
    {"name": "Jeera", "unit": "kg", "price": 480, "aliases": ["zeera", "cumin", "जीरा"]},
    {"name": "Mirch", "unit": "kg", "price": 320, "aliases": ["lal mirch", "chilli", "मिर्च"]},
    {"name": "Aloo", "unit": "kg", "price": 30, "aliases": ["potato", "आलू"]},
    {"name": "Pyaaz", "unit": "kg", "price": 35, "aliases": ["onion", "प्याज"]},
    {"name": "Tamatar", "unit": "kg", "price": 40, "aliases": ["tomato", "टमाटर"]},
    {"name": "Anda", "unit": "piece", "price": 7, "aliases": ["egg", "ande", "अंडा"]},
    {"name": "Bread", "unit": "packet", "price": 40, "aliases": ["double roti", "ब्रेड"]},
    {"name": "Surf", "unit": "packet", "price": 20, "aliases": ["detergent", "washing powder", "सर्फ"]},
]

SEED_CUSTOMERS: list[dict[str, object]] = [
    {"name": "Ramesh Sharma", "aliases": ["ramesh sharma", "रमेश शर्मा"], "phone": "9876500001"},
    {"name": "Ramesh Kumar", "aliases": ["ramesh kumar", "रमेश कुमार"], "phone": "9876500002"},
    {"name": "Sunita Devi", "aliases": ["sunita", "सुनीता"], "phone": "9876500003"},
    {"name": "Mohammed Imran", "aliases": ["imran", "इमरान"], "phone": "9876500004"},
    {"name": "Lakshmi Amma", "aliases": ["lakshmi", "लक्ष्मी"], "phone": "9876500005"},
]


def seed_database(db: Session) -> None:
    """Seed catalog_items and customers if their respective tables are empty."""
    if db.query(CatalogItem).count() == 0:
        for item in SEED_CATALOG:
            db.add(
                CatalogItem(
                    name=str(item["name"]),
                    unit=str(item["unit"]),
                    price_paise=int(item["price"]) * 100,
                    aliases=json.dumps(item["aliases"], ensure_ascii=False),
                    added_by_voice=False,
                )
            )
        db.commit()

    if db.query(Customer).count() == 0:
        for cust in SEED_CUSTOMERS:
            db.add(
                Customer(
                    name=str(cust["name"]),
                    aliases=json.dumps(cust["aliases"], ensure_ascii=False),
                    phone=str(cust["phone"]),
                )
            )
        db.commit()
