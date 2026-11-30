"""Bill sessions, bill editing, product-wise sales, and analytics endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.schemas import (
    BillDetailOut,
    BillItemInput,
    BillOpenRequest,
    BillSpeakRequest,
    BillUpdateRequest,
    CustomerProductSaleOut,
    ProductSalesOut,
    SalesAnalyticsOut,
)
from app.services import bills_service

router = APIRouter(prefix="/api", tags=["bills"])


def _not_found(msg: str) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"status": "error", "code": "bill_not_found", "message": msg},
    )


def _bad_request(msg: str) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"status": "error", "code": "invalid_bill_operation", "message": msg},
    )


@router.post("/bills/open", response_model=BillDetailOut, status_code=status.HTTP_201_CREATED)
def open_new_bill(
    payload: BillOpenRequest,
    db: Session = Depends(get_db),
) -> BillDetailOut:
    """Open a new bill draft session to accumulate spoken items."""
    return bills_service.open_bill(
        db,
        customer_id=payload.customer_id,
        customer_name=payload.customer_name,
        payment_type=payload.payment_type,
    )


@router.get("/bills", response_model=list[BillDetailOut])
def list_bills_endpoint(
    status_filter: str = Query(default="all", alias="status"),
    customer_id: int | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[BillDetailOut]:
    """List all bills newest first."""
    return bills_service.list_bills(
        db, status_filter=status_filter, customer_id=customer_id, limit=limit
    )


@router.get("/bills/{bill_id}", response_model=BillDetailOut)
def get_bill_endpoint(
    bill_id: int,
    db: Session = Depends(get_db),
) -> BillDetailOut | JSONResponse:
    """Get details of a specific bill."""
    try:
        return bills_service.get_bill_detail(db, bill_id)
    except bills_service.BillNotFoundError as exc:
        return _not_found(str(exc))


@router.post("/bills/{bill_id}/speak")
def speak_into_bill_endpoint(
    bill_id: int,
    payload: BillSpeakRequest,
    db: Session = Depends(get_db),
) -> Any:
    """Parse spoken/typed products and store them into an open or editable bill."""
    settings = get_settings()
    try:
        return bills_service.speak_into_bill(
            db,
            bill_id,
            payload.transcript,
            reply_lang=payload.reply_lang,
            pending_id=payload.pending_id,
            settings=settings,
        )
    except bills_service.BillNotFoundError as exc:
        return _not_found(str(exc))
    except bills_service.BillValidationError as exc:
        return _bad_request(str(exc))


@router.post("/bills/{bill_id}/items", response_model=BillDetailOut)
def add_manual_item_endpoint(
    bill_id: int,
    payload: BillItemInput,
    db: Session = Depends(get_db),
) -> BillDetailOut | JSONResponse:
    """Add a product manually to a bill and recalculate totals."""
    try:
        return bills_service.add_manual_item_to_bill(db, bill_id, payload)
    except bills_service.BillNotFoundError as exc:
        return _not_found(str(exc))
    except bills_service.BillValidationError as exc:
        return _bad_request(str(exc))


@router.put("/bills/{bill_id}", response_model=BillDetailOut)
def update_bill_endpoint(
    bill_id: int,
    payload: BillUpdateRequest,
    db: Session = Depends(get_db),
) -> BillDetailOut | JSONResponse:
    """Edit customer, payment type, or items of any bill and recalculate total."""
    try:
        return bills_service.update_bill(db, bill_id, payload)
    except bills_service.BillNotFoundError as exc:
        return _not_found(str(exc))
    except bills_service.BillValidationError as exc:
        return _bad_request(str(exc))


@router.post("/bills/{bill_id}/close")
def close_bill_endpoint(
    bill_id: int,
    reply_lang: str = Query(default="hinglish"),
    db: Session = Depends(get_db),
) -> Any:
    """Close an open bill, calculate final total, and store."""
    try:
        return bills_service.close_bill(db, bill_id, reply_lang=reply_lang)
    except bills_service.BillNotFoundError as exc:
        return _not_found(str(exc))
    except bills_service.BillValidationError as exc:
        return _bad_request(str(exc))


@router.delete("/bills/{bill_id}")
def discard_bill_endpoint(
    bill_id: int,
    db: Session = Depends(get_db),
) -> Any:
    """Discard an unclosed draft bill."""
    try:
        return bills_service.discard_bill(db, bill_id)
    except bills_service.BillNotFoundError as exc:
        return _not_found(str(exc))
    except bills_service.BillValidationError as exc:
        return _bad_request(str(exc))


@router.get("/sales/products", response_model=list[ProductSalesOut])
def product_sales_endpoint(db: Session = Depends(get_db)) -> list[ProductSalesOut]:
    """Return product-wise sales aggregated across closed bills."""
    return bills_service.get_product_sales(db)


@router.get("/sales/customers/{customer_id}/products", response_model=list[CustomerProductSaleOut])
def customer_product_sales_endpoint(
    customer_id: int,
    db: Session = Depends(get_db),
) -> list[CustomerProductSaleOut]:
    """Return customer-wise products bought summary."""
    return bills_service.get_customer_product_sales(db, customer_id)


@router.get("/sales/analytics", response_model=SalesAnalyticsOut)
def sales_analytics_endpoint(
    days: int = Query(default=7, ge=1, le=30),
    db: Session = Depends(get_db),
) -> SalesAnalyticsOut:
    """Return aggregated analytics data for sales visualization charts."""
    settings = get_settings()
    return bills_service.get_sales_analytics(
        db, shop_timezone=settings.shop_timezone, days=days
    )
