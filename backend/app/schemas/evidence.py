from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    claim_id: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str
    width: int
    height: int
    image_format: str
    exif_present: bool
    perceptual_hash: str | None
    uploaded_at: datetime
