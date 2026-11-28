from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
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


@router.get(
    "/products/{sku}/reference-image",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
def get_reference_image(
    sku: str,
    max_dimension: int | None = Query(default=None, ge=32, le=2048),
    db: Session = Depends(get_db),
) -> Response:
    """The demo catalog's reference photo for one SKU (PNG), optionally
    downscaled so its longer side is at most `max_dimension` pixels."""
    png = catalog_service.get_reference_image_png(db, sku, max_dimension)
    return Response(
        content=png,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )
