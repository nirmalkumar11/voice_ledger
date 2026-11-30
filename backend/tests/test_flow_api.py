"""End-to-end API tests covering every acceptance example and edge case."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db import Base, create_db_engine, get_db
from app.main import create_app
from app.models import PendingAction, utcnow
from app.seed import seed_database


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Create a TestClient backed by an isolated temporary SQLite database and no API key."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("SEED_ON_START", "false")

    db_file = tmp_path / "test_awaaz.db"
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


def test_health_and_seed_endpoints(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["llm_enabled"] is False

    catalog = client.get("/api/catalog")
    assert catalog.status_code == 200
    assert len(catalog.json()) == 20

    customers = client.get("/api/customers")
    assert customers.status_code == 200
    assert len(customers.json()) == 5


def test_catalog_and_customer_crud(client: TestClient) -> None:
    res = client.post(
        "/api/catalog",
        json={"name": "Kurkure", "unit": "packet", "price": 20, "aliases": ["kurkure"]},
    )
    assert res.status_code == 201
    assert res.json()["name"] == "Kurkure"

    dup = client.post(
        "/api/catalog",
        json={"name": "kurkure", "unit": "packet", "price": 20, "aliases": []},
    )
    assert dup.status_code == 409
    assert dup.json()["status"] == "error"

    cust = client.post(
        "/api/customers",
        json={"name": "Suresh", "phone": "9876500009", "aliases": ["सुरेश"]},
    )
    assert cust.status_code == 201
    assert cust.json()["balance"] == 0

    missing_ledger = client.get("/api/ledger/9999")
    assert missing_ledger.status_code == 404


def test_acceptance_bill_confirm_idempotent_and_ledger(client: TestClient) -> None:
    # Row 1: Ramesh Sharma ko 2 kilo chawal aur 1 litre tel udhaar
    r1 = client.post(
        "/api/parse",
        json={"transcript": "Ramesh Sharma ko 2 kilo chawal aur 1 litre tel udhaar"},
    ).json()
    assert r1["status"] == "ok"
    assert r1["intent"] == "create_bill"
    assert r1["preview"]["payment_type"] == "credit"
    assert [line["line_total"] for line in r1["preview"]["lines"]] == [120, 150]
    assert r1["preview"]["total"] == 270
    assert r1["parser_used"] == "rule"

    pid = r1["pending_id"]

    # Row 17 & 19: confirm twice -> idempotent
    c1 = client.post("/api/confirm", json={"pending_id": pid})
    assert c1.status_code == 200
    c1_json = c1.json()
    assert c1_json["status"] == "confirmed"
    assert c1_json["balance_after"] == 270

    c2 = client.post("/api/confirm", json={"pending_id": pid})
    assert c2.status_code == 200
    assert c2.json()["transaction"]["id"] == c1_json["transaction"]["id"]

    # Ledger has exactly 1 entry
    ledger_res = client.get("/api/ledger/1").json()
    assert ledger_res["balance"] == 270
    assert len(ledger_res["entries"]) == 1

    # Row 2: cash bill no customer
    r2 = client.post("/api/parse", json={"transcript": "2 kilo chawal aur ek Parle-G"}).json()
    assert r2["status"] == "ok"
    assert r2["preview"]["payment_type"] == "cash"
    assert r2["preview"]["customer"] is None
    assert r2["preview"]["total"] == 130

    # Row 4, 5, 6, 7, 12
    assert client.post("/api/parse", json={"transcript": "dedh kilo cheeni"}).json()["preview"]["total"] == 66
    assert client.post("/api/parse", json={"transcript": "100 gram haldi"}).json()["preview"]["total"] == 22
    assert client.post("/api/parse", json={"transcript": "dhai sau gram jeera"}).json()["preview"]["total"] == 120
    assert client.post("/api/parse", json={"transcript": "Maggi 3 packet"}).json()["preview"]["total"] == 42

    r12 = client.post("/api/parse", json={"transcript": "रमेश शर्मा को 2 किलो चावल उधार"}).json()
    assert r12["status"] == "ok"
    assert r12["preview"]["customer"]["name"] == "Ramesh Sharma"
    assert r12["preview"]["total"] == 120


def test_acceptance_credit_payment_balance_and_summary(client: TestClient) -> None:
    # Row 8: Sunita ke khate mein 340 likh do
    r8 = client.post("/api/parse", json={"transcript": "Sunita ke khate mein 340 likh do"}).json()
    assert r8["status"] == "ok"
    assert r8["intent"] == "add_credit"
    assert r8["preview"]["total"] == 340
    client.post("/api/parse", json={"transcript": "haan", "pending_id": r8["pending_id"]})

    # Row 10: balance 340
    q1 = client.post("/api/parse", json={"transcript": "Sunita ka kitna baaki hai"}).json()
    assert q1["status"] == "answer"
    assert q1["answer"]["balance"] == 340

    # Row 9: Sunita ne 200 diye
    r9 = client.post("/api/parse", json={"transcript": "Sunita ne 200 diye"}).json()
    assert r9["status"] == "ok"
    assert r9["intent"] == "record_payment"
    assert r9["preview"]["total"] == 200
    client.post("/api/confirm", json={"pending_id": r9["pending_id"]})

    # Row 10 after payment: balance 140
    q2 = client.post("/api/parse", json={"transcript": "Sunita ka kitna baaki hai"}).json()
    assert q2["status"] == "answer"
    assert q2["answer"]["balance"] == 140

    # Row 11: Daily summary
    s = client.post("/api/parse", json={"transcript": "आज का हिसाब"}).json()
    assert s["status"] == "answer"
    assert s["answer"]["total_sales"] == 340
    assert s["answer"]["credit_given"] == 340
    assert s["answer"]["payments_received"] == 200

    summary_get = client.get("/api/summary/today").json()
    assert summary_get["credit_given"] == 340

    tx_list = client.get("/api/transactions").json()
    assert len(tx_list) == 2


def test_acceptance_clarifications_new_customer_and_errors(client: TestClient) -> None:
    # Row 3 & 20: Ambiguous Ramesh -> pehla chooses Ramesh Sharma
    r3 = client.post("/api/parse", json={"transcript": "Ramesh ko 1 kilo atta udhaar"}).json()
    assert r3["status"] == "needs_clarification"
    assert set(r3["options"]) == {"Ramesh Sharma", "Ramesh Kumar"}

    # Cannot confirm while awaiting clarification
    not_ready = client.post("/api/confirm", json={"pending_id": r3["pending_id"]})
    assert not_ready.status_code == 409

    r20 = client.post(
        "/api/parse", json={"transcript": "pehla", "pending_id": r3["pending_id"]}
    ).json()
    assert r20["status"] == "ok"
    assert r20["preview"]["customer"]["name"] == "Ramesh Sharma"
    assert r20["preview"]["total"] == 45

    # Row 13: New customer Suresh (not created until confirmed)
    r13 = client.post("/api/parse", json={"transcript": "Suresh ko 1 kilo atta udhaar"}).json()
    assert r13["status"] == "ok"
    assert r13["preview"]["customer"]["is_new"] is True
    assert r13["preview"]["total"] == 45

    # Row 14: Suresh balance before confirmation -> customer_not_found
    r14 = client.post("/api/parse", json={"transcript": "Suresh ka kitna baaki"}).json()
    assert r14["status"] == "error"
    assert r14["code"] == "customer_not_found"

    # Row 15: Unknown item clarification -> creates catalog item & preview
    r15 = client.post("/api/parse", json={"transcript": "kurkure 2 packet"}).json()
    assert r15["status"] == "needs_clarification"
    r15_ans = client.post(
        "/api/parse", json={"transcript": "20 rupaye", "pending_id": r15["pending_id"]}
    ).json()
    assert r15_ans["status"] == "ok"
    assert r15_ans["preview"]["lines"][0]["line_total"] == 40
    catalog_names = [item["name"] for item in client.get("/api/catalog").json()]
    assert "Kurkure" in catalog_names

    # Row 21: unknown command
    r21 = client.post("/api/parse", json={"transcript": "blah blah"}).json()
    assert r21["status"] == "error"
    assert r21["code"] == "unknown_intent"


def test_corrections_cancel_expired_and_llm_fallback(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Row 16: Pending correction
    r = client.post("/api/parse", json={"transcript": "2 kilo chawal"}).json()
    pid = r["pending_id"]
    corr = client.post(
        "/api/parse", json={"transcript": "nahi, 3 kilo", "pending_id": pid}
    ).json()
    assert corr["status"] == "ok"
    assert corr["pending_id"] == pid
    assert corr["preview"]["lines"][0]["qty"] == 3
    assert corr["preview"]["total"] == 180

    # Confirm then correct saved transaction
    confirmed = client.post("/api/confirm", json={"pending_id": pid}).json()
    old_tx_id = confirmed["transaction"]["id"]

    corr_saved = client.post("/api/parse", json={"transcript": "pichla entry 500 kar do"}).json()
    assert corr_saved["status"] == "ok"
    assert corr_saved["preview"]["replaces_transaction_id"] == old_tx_id
    client.post("/api/confirm", json={"pending_id": corr_saved["pending_id"]})

    txs = client.get("/api/transactions").json()
    old_tx = [t for t in txs if t["id"] == old_tx_id][0]
    assert old_tx["voided"] is True

    # Row 18: Cancel via transcript
    r_cancel = client.post("/api/parse", json={"transcript": "1 kilo atta"}).json()
    cancelled = client.post(
        "/api/parse", json={"transcript": "nahi", "pending_id": r_cancel["pending_id"]}
    ).json()
    assert cancelled["status"] == "cancelled"

    # Row 22: Expired pending
    r_exp = client.post("/api/parse", json={"transcript": "1 kilo atta"}).json()
    exp_id = r_exp["pending_id"]
    with client.app.state.test_session_factory() as db:
        row = db.query(PendingAction).filter(PendingAction.id == exp_id).first()
        assert row is not None
        row.expires_at = utcnow() - timedelta(minutes=5)
        db.commit()

    exp_res = client.post(
        "/api/parse", json={"transcript": "2 kilo chawal", "pending_id": exp_id}
    ).json()
    assert exp_res["status"] == "ok"
    assert exp_res.get("note") == "pending_expired"

    # Confirming expired pending returns 410
    assert client.post("/api/confirm", json={"pending_id": exp_id}).status_code == 410

    # LLM fallback test: set a Gemini key, mock parse_with_llm to raise, ensure fallback to rule
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-fake-test-key")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(
        "app.services.llm_parser.parse_with_llm",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("API down")),
    )
    fb = client.post("/api/parse", json={"transcript": "2 kilo chawal"}).json()
    assert fb["status"] == "ok"
    assert fb["parser_used"] == "rule"
    assert fb["preview"]["total"] == 120


def test_edge_cases_unit_mismatch_clarification_loop_advance_and_read_only_pending(
    client: TestClient,
) -> None:
    # 1. Unit mismatch warning ("2 packet chawal")
    mm = client.post("/api/parse", json={"transcript": "2 packet chawal"}).json()
    assert mm["status"] == "ok"
    assert "unit_mismatch" in mm["preview"]["warnings"]
    assert mm["preview"]["total"] == 120

    # 2. Read-only query leaves pending untouched, then pending can still be confirmed
    q = client.post("/api/parse", json={"transcript": "aaj ka hisaab"}).json()
    assert q["status"] == "answer"
    conf = client.post("/api/confirm", json={"pending_id": mm["pending_id"]}).json()
    assert conf["status"] == "confirmed"

    # 3. Correction adding an item ("nahi, doodh bhi") & switching to credit without customer
    b = client.post("/api/parse", json={"transcript": "2 kilo chawal", "reply_lang": "en"}).json()
    pid = b["pending_id"]
    b_add = client.post(
        "/api/parse",
        json={"transcript": "nahi, doodh bhi", "pending_id": pid, "reply_lang": "en"},
    ).json()
    assert len(b_add["preview"]["lines"]) == 2
    assert b_add["preview"]["lines"][1]["item"] == "Doodh"
    assert b_add["preview"]["lines"][1]["qty"] == 1

    b_cred = client.post(
        "/api/parse",
        json={"transcript": "nahi, udhaar", "pending_id": pid, "reply_lang": "en"},
    ).json()
    assert b_cred["status"] == "needs_clarification"
    b_cust = client.post(
        "/api/parse",
        json={"transcript": "Sunita", "pending_id": pid, "reply_lang": "en"},
    ).json()
    assert b_cust["status"] == "ok"
    assert b_cust["preview"]["payment_type"] == "credit"
    assert b_cust["preview"]["customer"]["name"] == "Sunita Devi"

    # 4. Clarification retry limit (max 2 unclear answers -> error & discard)
    amb = client.post("/api/parse", json={"transcript": "Ramesh ko 1 kilo atta udhaar"}).json()
    amb_pid = amb["pending_id"]
    retry1 = client.post(
        "/api/parse", json={"transcript": "xyz", "pending_id": amb_pid}
    ).json()
    assert retry1["status"] == "needs_clarification"
    assert retry1["options"] == amb["options"]

    retry2 = client.post(
        "/api/parse", json={"transcript": "xyz", "pending_id": amb_pid}
    ).json()
    assert retry2["status"] == "error"
    assert retry2["code"] == "unclear_answer"

    # 5. Advance payment (negative balance)
    pay = client.post("/api/parse", json={"transcript": "Lakshmi ne 500 diye"}).json()
    pay_conf = client.post("/api/confirm", json={"pending_id": pay["pending_id"]}).json()
    assert pay_conf["balance_after"] == -500
    assert "advance" in pay_conf["speak_text"].lower()

