"""Unit tests for fuzzy matching of catalog items and customers."""

import json

from app.models import CatalogItem, Customer
from app.seed import SEED_CATALOG, SEED_CUSTOMERS
from app.services.matcher import match_customer, match_customer_options, match_item


def _build_catalog() -> list[CatalogItem]:
    return [
        CatalogItem(
            id=idx + 1,
            name=str(row["name"]),
            unit=str(row["unit"]),
            price_paise=int(row["price"]) * 100,
            aliases=json.dumps(row["aliases"], ensure_ascii=False),
            added_by_voice=False,
        )
        for idx, row in enumerate(SEED_CATALOG)
    ]


def _build_customers() -> list[Customer]:
    return [
        Customer(
            id=idx + 1,
            name=str(row["name"]),
            aliases=json.dumps(row["aliases"], ensure_ascii=False),
            phone=str(row["phone"]),
        )
        for idx, row in enumerate(SEED_CUSTOMERS)
    ]


def test_item_matches_alias_devanagari_and_variant() -> None:
    catalog = _build_catalog()

    res_alias = match_item("rice", catalog)
    assert res_alias.item is not None and res_alias.item.name == "Chawal"

    res_dev = match_item("चावल", catalog)
    assert res_dev.item is not None and res_dev.item.name == "Chawal"

    res_zeera = match_item("zeera", catalog)
    assert res_zeera.item is not None and res_zeera.item.name == "Jeera"

    res_none = match_item("kurkure", catalog)
    assert res_none.item is None


def test_customer_matching_and_ambiguity() -> None:
    customers = _build_customers()

    exact = match_customer("Ramesh Sharma", customers)
    assert exact.status == "matched"
    assert exact.customer is not None and exact.customer.name == "Ramesh Sharma"

    alias = match_customer("सुनीता", customers)
    assert alias.status == "matched"
    assert alias.customer is not None and alias.customer.name == "Sunita Devi"

    ambiguous = match_customer("Ramesh", customers)
    assert ambiguous.status == "ambiguous"
    assert {c.name for c in ambiguous.candidates} == {"Ramesh Sharma", "Ramesh Kumar"}

    missing = match_customer("Suresh", customers)
    assert missing.status == "not_found"


def test_customer_option_disambiguation() -> None:
    options = ["Ramesh Sharma", "Ramesh Kumar"]
    assert match_customer_options("pehla", options) == "Ramesh Sharma"
    assert match_customer_options("doosra", options) == "Ramesh Kumar"
    assert match_customer_options("Ramesh Kumar", options) == "Ramesh Kumar"
