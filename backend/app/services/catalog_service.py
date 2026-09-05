from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Product


def list_products(db: Session) -> list[Product]:
    return list(db.scalars(select(Product).order_by(Product.sku.asc())))
