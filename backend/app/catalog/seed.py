"""Idempotently populate the demo product catalog (see fixtures.py)."""
from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

from PIL import Image
from sqlalchemy.orm import Session

from app.catalog.fixtures import CATALOG_FIXTURES
from app.config import Settings
from app.imaging.product_features import FEATURE_VERSION, compute_product_features
from app.models.catalog import Product, ProductReferenceImage
from app.storage.file_storage import safe_file_path, write_atomic


def seed_demo_catalog(db: Session, settings: Settings) -> None:
    """Insert any demo catalog product that isn't already present.

    Safe to call on every startup: a SKU already in the database is left
    untouched (no regeneration, no duplicate rows), so this never overwrites
    manually-edited catalog data in a longer-running dev environment.
    """
    for fixture in CATALOG_FIXTURES:
        if db.get(Product, fixture.sku) is not None:
            continue

        product = Product(
            sku=fixture.sku,
            name=fixture.name,
            category=fixture.category,
            description=fixture.description,
            is_demo_catalog=True,
        )
        db.add(product)

        image = fixture.image_generator()
        image_bytes = _encode_png(image)
        sha256_hash = hashlib.sha256(image_bytes).hexdigest()
        feature_vector = compute_product_features(image)

        dest_path: Path = safe_file_path(settings.catalog_storage_dir, fixture.sku, "png")
        write_atomic(dest_path, image_bytes)

        reference = ProductReferenceImage(
            sku=fixture.sku,
            stored_path=str(dest_path),
            sha256_hash=sha256_hash,
            feature_version=FEATURE_VERSION,
            feature_vector=feature_vector,
        )
        db.add(reference)

    db.commit()


def _encode_png(image: Image.Image) -> bytes:
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()
