#!/usr/bin/env python3
"""Stdlib-only end-to-end smoke test for Awaaz Khata."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request


def http_get(url: str) -> tuple[int, bytes]:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status, resp.read()


def http_post_json(url: str, payload: dict) -> tuple[int, dict]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test Awaaz Khata stack")
    parser.add_argument(
        "--base",
        default="http://localhost:3000",
        help="Base URL of frontend (default: http://localhost:3000)",
    )
    args = parser.parse_args()
    base = args.base.rstrip("/")

    failures = 0
    sunita_start_balance = 0.0
    credit_pending_id = None
    first_tx_id = None

    def record(step: str, passed: bool, reason: str) -> None:
        nonlocal failures
        tag = "PASS" if passed else "FAIL"
        print(f"[{tag}] {step}: {reason}")
        if not passed:
            failures += 1

    # 1. GET / returns HTML containing "Awaaz Khata"
    try:
        status, raw = http_get(f"{base}/")
        html = raw.decode("utf-8", errors="replace")
        ok = status == 200 and "Awaaz Khata" in html
        record("1. GET /", ok, f"status={status}, title_found={'Awaaz Khata' in html}")
    except Exception as exc:
        record("1. GET /", False, str(exc))

    # 2. GET /health returns status: "ok"
    try:
        status, raw = http_get(f"{base}/health")
        data = json.loads(raw.decode("utf-8"))
        ok = status == 200 and data.get("status") == "ok"
        record(
            "2. GET /health",
            ok,
            f"status={data.get('status')}, llm_enabled={data.get('llm_enabled')}",
        )
    except Exception as exc:
        record("2. GET /health", False, str(exc))

    # 3. GET /api/catalog returns 20 items
    try:
        status, raw = http_get(f"{base}/api/catalog")
        items = json.loads(raw.decode("utf-8"))
        ok = status == 200 and isinstance(items, list) and len(items) >= 20
        record("3. GET /api/catalog", ok, f"count={len(items) if isinstance(items, list) else 'invalid'}")
    except Exception as exc:
        record("3. GET /api/catalog", False, str(exc))

    # 4. GET /api/customers returns at least 5 customers; remember Sunita Devi's balance
    try:
        status, raw = http_get(f"{base}/api/customers")
        custs = json.loads(raw.decode("utf-8"))
        sunita = next(
            (c for c in custs if "sunita" in str(c.get("name", "")).lower()),
            None,
        )
        ok = status == 200 and isinstance(custs, list) and len(custs) >= 5 and sunita is not None
        if sunita is not None:
            sunita_start_balance = float(sunita.get("balance", 0))
        record(
            "4. GET /api/customers",
            ok,
            f"count={len(custs) if isinstance(custs, list) else 'invalid'}, sunita_balance={sunita_start_balance}",
        )
    except Exception as exc:
        record("4. GET /api/customers", False, str(exc))

    # 5. POST /api/parse flat credit for Sunita (340)
    try:
        status, data = http_post_json(
            f"{base}/api/parse",
            {"transcript": "Sunita ke khate mein 340 likh do"},
        )
        credit_pending_id = data.get("pending_id")
        total = data.get("preview", {}).get("total")
        ok = (
            status == 200
            and data.get("status") == "ok"
            and total == 340
            and bool(credit_pending_id)
        )
        record(
            "5. POST /api/parse (credit 340)",
            ok,
            f"status={data.get('status')}, total={total}, pending_id={credit_pending_id}",
        )
    except Exception as exc:
        record("5. POST /api/parse (credit 340)", False, str(exc))

    # 6. POST /api/confirm confirms the pending entry
    try:
        if not credit_pending_id:
            raise RuntimeError("No pending_id from step 5")
        status, data = http_post_json(
            f"{base}/api/confirm",
            {"pending_id": credit_pending_id},
        )
        first_tx_id = data.get("transaction", {}).get("id")
        ok = status == 200 and data.get("status") == "confirmed" and first_tx_id is not None
        record("6. POST /api/confirm", ok, f"status={data.get('status')}, tx_id={first_tx_id}")
    except Exception as exc:
        record("6. POST /api/confirm", False, str(exc))

    # 7. Confirm the same pending_id again -> idempotent
    try:
        if not credit_pending_id:
            raise RuntimeError("No pending_id from step 5")
        status, data = http_post_json(
            f"{base}/api/confirm",
            {"pending_id": credit_pending_id},
        )
        second_tx_id = data.get("transaction", {}).get("id")
        ok = (
            status == 200
            and data.get("status") == "confirmed"
            and first_tx_id is not None
            and second_tx_id == first_tx_id
        )
        record(
            "7. POST /api/confirm (idempotent)",
            ok,
            f"first_tx_id={first_tx_id}, second_tx_id={second_tx_id}",
        )
    except Exception as exc:
        record("7. POST /api/confirm (idempotent)", False, str(exc))

    # 8. Balance query for Sunita == remembered + 340
    try:
        status, data = http_post_json(
            f"{base}/api/parse",
            {"transcript": "Sunita ka kitna baaki hai"},
        )
        bal = data.get("answer", {}).get("balance")
        expected = sunita_start_balance + 340
        ok = (
            status == 200
            and data.get("status") == "answer"
            and bal is not None
            and abs(float(bal) - expected) < 1e-6
        )
        record("8. POST /api/parse (balance query)", ok, f"balance={bal}, expected={expected}")
    except Exception as exc:
        record("8. POST /api/parse (balance query)", False, str(exc))

    # 9. Ambiguous Ramesh clarification then cancel
    try:
        status, data = http_post_json(
            f"{base}/api/parse",
            {"transcript": "Ramesh ko 1 kilo atta udhaar"},
        )
        clar_pid = data.get("pending_id")
        options = data.get("options") or []
        ok_clar = (
            status == 200
            and data.get("status") == "needs_clarification"
            and len(options) == 2
            and bool(clar_pid)
        )
        if ok_clar:
            c_status, c_data = http_post_json(
                f"{base}/api/cancel",
                {"pending_id": clar_pid},
            )
            ok = c_status == 200 and c_data.get("status") == "cancelled"
            record(
                "9. Clarification + Cancel",
                ok,
                f"options={options}, cancel_status={c_data.get('status')}",
            )
        else:
            record("9. Clarification + Cancel", False, f"unexpected parse response: {data}")
    except Exception as exc:
        record("9. Clarification + Cancel", False, str(exc))

    # 10. GET /api/summary/today total_sales >= 340
    try:
        status, raw = http_get(f"{base}/api/summary/today")
        data = json.loads(raw.decode("utf-8"))
        total_sales = data.get("total_sales")
        ok = (
            status == 200
            and isinstance(total_sales, (int, float))
            and float(total_sales) >= 340
        )
        record("10. GET /api/summary/today", ok, f"total_sales={total_sales}")
    except Exception as exc:
        record("10. GET /api/summary/today", False, str(exc))

    if failures == 0:
        print("ALL CHECKS PASSED")
        return 0
    print(f"{failures} CHECKS FAILED")
    return 1


if __name__ == "__main__":
    sys.exit(main())
