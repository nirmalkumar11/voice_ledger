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


def test_open_bill_spoken_customer_select_or_create(client: TestClient) -> None:
    opened = client.post("/api/bills/open", json={"payment_type": "cash"}).json()
    bill_id = opened["id"]
    assert opened["customer_id"] is None

    # 1. Speak an existing customer name alone (with trailing STT period) -> selects existing customer
    res_exist = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "Sunita."},
    ).json()
    assert res_exist["status"] == "ok"
    assert res_exist["bill"]["customer_id"] == 3
    assert res_exist["bill"]["customer_name"] == "Sunita Devi"

    # 2. Speak a new customer name alone -> creates customer and selects it
    res_new = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "Nirmal."},
    ).json()
    assert res_new["status"] == "ok"
    assert res_new["bill"]["customer_name"] == "Nirmal"
    new_cust_id = res_new["bill"]["customer_id"]
    assert new_cust_id is not None

    customers = client.get("/api/customers").json()
    assert any(c["id"] == new_cust_id and c["name"] == "Nirmal" for c in customers)

    # 3. Speaking the newly created name again selects the existing customer without duplicating
    res_reselect = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "for Nirmal"},
    ).json()
    assert res_reselect["status"] == "ok"
    assert res_reselect["bill"]["customer_id"] == new_cust_id
    customers_after = client.get("/api/customers").json()
    assert sum(1 for c in customers_after if c["name"] == "Nirmal") == 1

    # 4. Items + English new customer phrasing creates & selects customer and adds items
    res_combo = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "2 kg rice for Arjun."},
    ).json()
    assert res_combo["status"] == "ok"
    assert res_combo["bill"]["customer_name"] == "Arjun"
    assert res_combo["bill"]["total"] == 120

    # 5. Ambiguous existing name triggers clarification and selects chosen customer
    res_ambig = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "Ramesh"},
    ).json()
    assert res_ambig["status"] == "needs_clarification"
    res_pick = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "Ramesh Kumar", "pending_id": res_ambig["pending_id"]},
    ).json()
    assert res_pick["status"] == "ok"
    assert res_pick["bill"]["customer_id"] == 2
    assert res_pick["bill"]["customer_name"] == "Ramesh Kumar"

    # 6. Non-customer utterances (confirm word / numbers) must not create fake customers
    res_non = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "haan"},
    ).json()
    assert res_non["status"] == "error"
    assert res_non["code"] == "unknown_intent"


def test_open_bill_unknown_items_and_clarification_answers(client: TestClient) -> None:
    opened = client.post("/api/bills/open", json={"payment_type": "cash"}).json()
    bill_id = opened["id"]

    # 1. Unknown item '2 kg of paneer' -> asks price (not NameError, not 'Of Paneer')
    c1 = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "2 kg of paneer"},
    ).json()
    assert c1["status"] == "needs_clarification"
    assert "Paneer" in c1["question"]
    pid = c1["pending_id"]

    # 2. Unclear answer keeps pending alive so retry still works
    bad = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "pata nahi", "pending_id": pid},
    ).json()
    assert bad["status"] == "error"
    assert bad["code"] == "unclear_answer"

    # 3. Voice STT answer with trailing dot ('50.') creates item & adds to bill (no NameError!)
    ans = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "50.", "pending_id": pid},
    ).json()
    assert ans["status"] == "ok"
    assert ans["bill"]["total"] == 100
    assert ans["bill"]["items"][0]["item"] == "Paneer"

    # 4. Multiple unknown items in one utterance ask price sequentially
    c2 = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "2 samosa aur 1 bottle pepsi"},
    ).json()
    assert c2["status"] == "needs_clarification"
    assert "Samosa" in c2["question"]
    pid2 = c2["pending_id"]

    c2_next = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "₹15.", "pending_id": pid2},
    ).json()
    assert c2_next["status"] == "needs_clarification"
    assert c2_next["pending_id"] == pid2
    assert "Pepsi" in c2_next["question"]
    assert c2_next["bill"]["total"] == 130  # 100 + 2*15

    c2_done = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "20 rupaye.", "pending_id": pid2},
    ).json()
    assert c2_done["status"] == "ok"
    assert c2_done["bill"]["total"] == 150  # 130 + 1*20

    # 5. '2 dairy milk' must NOT misidentify as Doodh; asks price for Dairy Milk
    c3 = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "2 dairy milk"},
    ).json()
    assert c3["status"] == "needs_clarification"
    assert "Dairy Milk" in c3["question"]

    # Cancel clarification via voice keeps open bill intact
    cancelled = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "cancel", "pending_id": c3["pending_id"]},
    ).json()
    assert cancelled["status"] == "ok"
    assert cancelled["bill"]["total"] == 150


def test_open_bill_customer_persists_when_next_turn_uses_pronouns(client: TestClient) -> None:
    opened = client.post("/api/bills/open", json={"payment_type": "cash"}).json()
    bill_id = opened["id"]

    # Turn 1: Customer name spoken with first product
    t1 = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "Kishore buys 2 packets of Maggi."},
    ).json()
    assert t1["status"] == "ok"
    assert t1["bill"]["customer_name"] == "Kishore"
    kishore_id = t1["bill"]["customer_id"]
    assert kishore_id is not None

    # Turn 2: Next product uses pronoun 'He buys...' -> must NOT create 'He' or overwrite Kishore
    t2 = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "He buys 1 kg of chawal."},
    ).json()
    assert t2["status"] == "ok"
    assert t2["bill"]["customer_id"] == kishore_id
    assert t2["bill"]["customer_name"] == "Kishore"
    assert t2["bill"]["total"] == 88  # 28 + 60

    # Turn 3: Unknown product with pronoun 'He buys 2 packets of laces.' + price answer
    t3 = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "He buys 2 packets of laces."},
    ).json()
    assert t3["status"] == "needs_clarification"
    assert t3["bill"]["customer_id"] == kishore_id
    assert t3["bill"]["customer_name"] == "Kishore"

    t3_ans = client.post(
        f"/api/bills/{bill_id}/speak",
        json={"transcript": "20.", "pending_id": t3["pending_id"]},
    ).json()
    assert t3_ans["status"] == "ok"
    assert t3_ans["bill"]["customer_id"] == kishore_id
    assert t3_ans["bill"]["customer_name"] == "Kishore"
    assert t3_ans["bill"]["total"] == 128  # 88 + 40

    # Ensure no fake 'He' or 'The Shop' customers exist
    names = {c["name"].lower() for c in client.get("/api/customers").json()}
    assert "he" not in names
    assert "the shop" not in names


def test_ledger_and_customers_reflect_cash_and_credit_sales(client: TestClient) -> None:
    # Cash sale for Ramesh Sharma (id=1): 2 kg Chawal = 120
    b1 = client.post("/api/bills/open", json={"customer_id": 1, "payment_type": "cash"}).json()
    client.post(f"/api/bills/{b1['id']}/speak", json={"transcript": "2 kilo chawal"})
    client.post(f"/api/bills/{b1['id']}/close")

    # Credit sale for Ramesh Sharma (id=1): 1 litre Tel = 150
    b2 = client.post("/api/bills/open", json={"customer_id": 1, "payment_type": "credit"}).json()
    client.post(f"/api/bills/{b2['id']}/speak", json={"transcript": "1 litre tel"})
    client.post(f"/api/bills/{b2['id']}/close")

    custs = client.get("/api/customers").json()
    ramesh = [c for c in custs if c["id"] == 1][0]
    assert ramesh["balance"] == 150
    assert ramesh["total_sales"] == 270
    assert ramesh["cash_sales"] == 120
    assert ramesh["bill_count"] == 2

    led = client.get("/api/ledger/1").json()
    assert led["balance"] == 150
    assert led["total_sales"] == 270
    assert led["cash_sales"] == 120
    assert len(led["entries"]) == 2
    assert led["entries"][0]["cash_paid"] == 120
    assert led["entries"][0]["credit_added"] == 0
    assert led["entries"][0]["total"] == 120
    assert led["entries"][0]["payment_type"] == "cash"
    assert led["entries"][1]["cash_paid"] == 0
    assert led["entries"][1]["credit_added"] == 150
    assert led["entries"][1]["total"] == 150
    assert led["entries"][1]["payment_type"] == "credit"
