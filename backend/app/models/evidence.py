from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    claim_id: Mapped[str] = mapped_column(String(32), ForeignKey("claims.id"))

    original_filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(1024))
    mime_type: Mapped[str] = mapped_column(String(100))
    file_size_bytes: Mapped[int] = mapped_column(Integer)
    sha256_hash: Mapped[str] = mapped_column(String(64))

    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    image_format: Mapped[str] = mapped_column(String(20))
    exif_present: Mapped[bool] = mapped_column(Boolean, default=False)

    # Perceptual hash (pHash), computed once at upload time -- this column IS
    # the evidence-reuse similarity index (see app.signals.evidence_reuse):
    # every future upload is compared against the perceptual_hash of every
    # prior row here. Nullable only as a defensive fallback (e.g. a row
    # written before this column existed); analysis_service recomputes it on
    # the fly if it's ever missing.
    perceptual_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    claim: Mapped["Claim"] = relationship(back_populates="evidence")  # noqa: F821
