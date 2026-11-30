"""Catalog management endpoints."""

from __future__ import annotations

import json
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CatalogItem
from app.schemas import CatalogCreate, CatalogOut
from app.services import billing, matcher

router = APIRouter(prefix="/api", tags=["catalog"])


def _to_catalog_out(item: CatalogItem) -> CatalogOut:
    """Serialize CatalogItem ORM model to CatalogOut."""
    return CatalogOut(
        id=item.id,
        name=item.name,
        unit=item.unit,
        price=billing.paise_to_rupees(item.price_paise),
        aliases=matcher.parse_aliases(item.aliases),
    )


@router.get("/catalog", response_model=list[CatalogOut])
def list_catalog(db: Session = Depends(get_db)) -> list[CatalogOut]:
    """List all catalog items."""
    items = db.query(CatalogItem).order_by(CatalogItem.id.asc()).all()
    return [_to_catalog_out(item) for item in items]


@router.post("/catalog", response_model=CatalogOut, status_code=status.HTTP_201_CREATED)
def create_catalog_item(
    payload: CatalogCreate,
    db: Session = Depends(get_db),
) -> CatalogOut | JSONResponse:
    """Create a new catalog item; returns 409 if the name already exists."""
    clean_name = payload.name.strip()
    existing = (
        db.query(CatalogItem)
        .filter(func.lower(CatalogItem.name) == clean_name.lower())
        .first()
    )
    if existing is not None:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "status": "error",
                "code": "duplicate_item",
                "message": f"Catalog item '{clean_name}' already exists.",
                "speak_text": f"{clean_name} pehle se catalog mein hai.",
            },
        )

    item = CatalogItem(
        name=clean_name,
        unit=payload.unit,
        price_paise=billing.rupees_to_paise(payload.price),
        aliases=json.dumps(payload.aliases, ensure_ascii=False),
        added_by_voice=False,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _to_catalog_out(item)
