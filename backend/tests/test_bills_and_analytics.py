"""Tests for open bill sessions, bill editing, relational product storage, and analytics."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db import Base, create_db_engine, get_db
from app.main import create_app
from app.models import TransactionItem
from app.seed import seed_database


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("SEED_ON_START", "false")

    db_file = tmp_path / "test_bills.db"
    test_engine = create_db_engine(f"sqlite:///{db_file}")
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    with TestingSessionLocal() as db:
        seed_database(db)

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.state.test_session_factory = TestingSessionLocal

    with TestClient(app) as tc:
        yield tc

    test_engine.dispose()


def test_open_bill_speak_accumulate_close_and_ledger_isolation(client: TestClient) -> None:
    # 1. Open a new credit bill for Ramesh Sharma
    opened = client.post(
        "/api/bills/open",
        json={"customer_id": 1, "payment_type": "credit"},
    )
    assert opened.status_code == 201
    bill = opened.json()
    bill_id = bill["id"]
    assert bill["status"] == "open"
    assert bill["payment_type"] == "credit"
    assert bill["total"] == 0

    # 2. Speak products while bill is open -> transcribed and stored in bill
    s1 = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "2 kilo chawal"},
    ).json()
    assert s1["status"] == "ok"
    assert s1["bill"]["total"] == 120
    assert s1["bill"]["payment_type"] == "credit"  # preserved

    s2 = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "1 litre tel aur 2 Parle-G"},
    ).json()
    assert s2["status"] == "ok"
    assert s2["bill"]["total"] == 290
    assert len(s2["bill"]["items"]) == 3
    assert s2["bill"]["transcript_log"] == ["2 kilo chawal", "1 litre tel aur 2 Parle-G"]

    # While open, customer ledger balance must remain 0
    custs_before = client.get("/api/customers").json()
    ramesh_before = [c for c in custs_before if c["id"] == 1][0]
    assert ramesh_before["balance"] == 0

    # 3. Close bill -> calculates total of all products and stores
    closed = client.post(f"/api/bills/{bill_id}/close").json()
    assert closed["status"] == "closed"
    assert closed["bill"]["status"] == "closed"
    assert closed["bill"]["total"] == 290
    assert closed["bill"]["credit"] == 290

    # Customer balance now reflects closed bill
    custs_after = client.get("/api/customers").json()
    ramesh_after = [c for c in custs_after if c["id"] == 1][0]
    assert ramesh_after["balance"] == 290

    # Relational transaction_items exist (bill-wise, customer-wise, product-wise)
    with client.app.state.test_session_factory() as db:
        rows = db.query(TransactionItem).filter(TransactionItem.transaction_id == bill_id).all()
        assert len(rows) == 3
        assert all(r.customer_id == 1 for r in rows)
        assert all(r.catalog_item_id is not None for r in rows)


def test_edit_saved_bill_add_forgotten_product_and_sales_views(client: TestClient) -> None:
    # Create & close a cash bill
    opened = client.post("/api/bills/open", json={"payment_type": "cash"}).json()
    bill_id = opened["id"]
    client.post(f"/api/bills/{bill_id}/speak", json={"transcript": "2 kilo chawal"})
    client.post(f"/api/bills/{bill_id}/close")

    # Shop owner forgot 1 kilo Atta -> edit saved bill via manual add + full update
    added = client.post(
        f"/api/bills/{bill_id}/items",
        json={"item_name": "Atta", "qty": 1, "unit": "kg"},
    )
    assert added.status_code == 200
    assert added.json()["total"] == 165  # 120 + 45

    # Full edit: attach customer Sunita Devi (id=3) on credit and update Chawal to 3 kg
    edited = client.put(
        f"/api/bills/{bill_id}",
        json={
            "customer_id": 3,
            "payment_type": "credit",
            "items": [
                {"item_name": "Chawal", "qty": 3, "unit": "kg"},
                {"item_name": "Atta", "qty": 1, "unit": "kg"},
            ],
        },
    )
    assert edited.status_code == 200
    ed_json = edited.json()
    assert ed_json["total"] == 225  # 180 + 45
    assert ed_json["credit"] == 225
    assert ed_json["customer_name"] == "Sunita Devi"

    # All bills tab API
    bills = client.get("/api/bills").json()
    assert len(bills) == 1
    assert bills[0]["id"] == bill_id

    # Product-wise sales API
    prod_sales = client.get("/api/sales/products").json()
    chawal_row = [p for p in prod_sales if p["item_name"] == "Chawal"][0]
    assert chawal_row["total_qty"] == 3
    assert chawal_row["total_revenue"] == 180
    assert chawal_row["customers"][0]["customer_name"] == "Sunita Devi"
    assert chawal_row["bills"][0]["bill_id"] == bill_id

    # Customer-wise products API
    cust_prods = client.get("/api/sales/customers/3/products").json()
    assert len(cust_prods) == 2

    # Analytics visualization API
    analytics = client.get("/api/sales/analytics").json()
    assert analytics["kpis"]["total_revenue"] == 225
    assert analytics["kpis"]["credit_sales"] == 225
    assert analytics["kpis"]["bill_count"] == 1
    assert len(analytics["daily_series"]) == 7
    assert len(analytics["top_products"]) == 2
