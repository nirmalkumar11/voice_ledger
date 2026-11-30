"""Customer management and customer ledger endpoints."""

from __future__ import annotations

import json
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Customer
from app.schemas import CustomerCreate, CustomerOut, LedgerOut
from app.services import billing, ledger, speak

router = APIRouter(prefix="/api", tags=["customers"])


@router.get("/customers", response_model=list[CustomerOut])
def list_customers(db: Session = Depends(get_db)) -> list[CustomerOut]:
    """List all customers along with their current balances and sales totals."""
    customers = db.query(Customer).order_by(Customer.id.asc()).all()
    balances = ledger.get_all_customer_balances_paise(db)
    sales_stats = ledger.get_all_customer_sales_stats(db)
    return [
        CustomerOut(
            id=cust.id,
            name=cust.name,
            phone=cust.phone,
            balance=billing.paise_to_rupees(balances.get(cust.id, 0)),
            total_sales=billing.paise_to_rupees(
                sales_stats.get(cust.id, {}).get("total_sales_paise", 0)
            ),
            cash_sales=billing.paise_to_rupees(
                sales_stats.get(cust.id, {}).get("cash_sales_paise", 0)
            ),
            bill_count=sales_stats.get(cust.id, {}).get("bill_count", 0),
        )
        for cust in customers
    ]


@router.post("/customers", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    db: Session = Depends(get_db),
) -> CustomerOut:
    """Create a new customer."""
    clean_name = payload.name.strip()
    aliases = list(payload.aliases)
    if clean_name.lower() not in [a.lower() for a in aliases]:
        aliases.insert(0, clean_name.lower())

    customer = Customer(
        name=clean_name,
        phone=payload.phone,
        aliases=json.dumps(aliases, ensure_ascii=False),
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return CustomerOut(
        id=customer.id,
        name=customer.name,
        phone=customer.phone,
        balance=0,
    )


@router.get("/ledger/{customer_id}", response_model=LedgerOut)
def get_ledger(
    customer_id: int,
    db: Session = Depends(get_db),
) -> LedgerOut | JSONResponse:
    """Return full transaction ledger and running balance for a customer."""
    result = ledger.get_customer_ledger(db, customer_id)
    if result is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={
                "status": "error",
                "code": "customer_not_found",
                "message": f"Customer {customer_id} not found.",
                "speak_text": speak.speak_error("customer_not_found"),
            },
        )
    return result
