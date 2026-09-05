"""
Product catalog persistence -- Phase 2B.

*** DEMO / DEVELOPMENT CATALOG ONLY. *** These tables hold the small, fixed,
generated fixture catalog from app/catalog/fixtures.py (see its module
docstring). They are not, and must never be presented as, real merchant
inventory data.

Design note: `ProductReferenceImage` is a separate table from `Product`
(rather than a single `image_path` column on `Product`) specifically so a
SKU can have multiple reference images in the future without a schema
change -- Phase 2B's seeding only creates one per SKU, but the interface
already supports more (see app.services.analysis_service._lookup_catalog,
which explicitly documents that it picks one policy -- the earliest -- among
possibly several).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Product(Base):
    __tablename__ = "products"

    sku: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    # Always True for every row this project ever inserts -- an explicit,
    # queryable marker (not just a docstring) that this is never real
    # merchant catalog data, per the Phase 2B scientific-integrity rules.
    is_demo_catalog: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    reference_images: Mapped[list["ProductReferenceImage"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )


class ProductReferenceImage(Base):
    __tablename__ = "product_reference_images"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    sku: Mapped[str] = mapped_column(String(64), ForeignKey("products.sku"))

    stored_path: Mapped[str] = mapped_column(String(1024))
    sha256_hash: Mapped[str] = mapped_column(String(64))
    feature_version: Mapped[str] = mapped_column(String(50))
    # Precomputed feature vector (see app.imaging.product_features), stored
    # as a JSON array of floats -- small and fixed-length, cheap to store
    # and load, avoids recomputing it from the image file on every analysis
    # call. Analogous to Evidence.perceptual_hash as a precomputed index
    # value rather than a raw asset.
    feature_vector: Mapped[list] = mapped_column(JSON)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    product: Mapped["Product"] = relationship(back_populates="reference_images")
