from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import NotFoundError
from app.models.catalog import Product, ProductReferenceImage
from app.storage.file_storage import read_bytes


def list_products(db: Session) -> list[Product]:
    return list(db.scalars(select(Product).order_by(Product.sku.asc())))


def get_reference_image_png(db: Session, sku: str, max_dimension: int | None = None) -> bytes:
    """The demo catalog's reference image for `sku`, as PNG bytes.

    With `max_dimension`, the image is downscaled (aspect ratio kept) so its
    longer side is at most that many pixels -- used by the one-click demo
    scenarios, e.g. the MEDIUM scenario's deliberately low-resolution photo.
    The stored path comes from the database row, never from the request.
    """
    reference = db.scalars(
        select(ProductReferenceImage)
        .where(ProductReferenceImage.sku == sku)
        .order_by(ProductReferenceImage.created_at.asc())
    ).first()
    if reference is None:
        raise NotFoundError(f"No reference image for catalog SKU '{sku}'.")

    data = read_bytes(Path(reference.stored_path))
    if max_dimension is None:
        return data

    with Image.open(BytesIO(data)) as image:
        image = image.convert("RGB")
        image.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
        buf = BytesIO()
        image.save(buf, format="PNG")
        return buf.getvalue()
