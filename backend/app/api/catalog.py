from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.catalog import ProductRead
from app.services import catalog_service

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


@router.get("/products", response_model=list[ProductRead])
def list_products(db: Session = Depends(get_db)) -> list[ProductRead]:
    """The demo/development product catalog (see app/catalog/fixtures.py).
    Never real merchant data -- see `is_demo_catalog` on every entry."""
    products = catalog_service.list_products(db)
    return [ProductRead.model_validate(p) for p in products]
