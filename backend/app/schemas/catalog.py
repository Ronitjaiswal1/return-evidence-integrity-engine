from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ProductRead(BaseModel):
    """Demo/development catalog entry -- see app/catalog/fixtures.py. Never
    exposes stored_path or any other filesystem detail."""

    model_config = ConfigDict(from_attributes=True)

    sku: str
    name: str
    category: str
    description: str
    is_demo_catalog: bool
