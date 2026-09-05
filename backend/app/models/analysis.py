from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Enum, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class SignalStatus(str, enum.Enum):
    # A real baseline analysis completed. This is NOT a full fraud
    # determination -- see ARCHITECTURE.md; only one of four planned
    # signals exists in Phase 1.
    BASELINE_ONLY = "BASELINE_ONLY"
    # The image decoded successfully but is too small/degenerate for the
    # baseline signal to compute a meaningful quality estimate.
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    # The signal itself failed unexpectedly (bug, unreadable pixel data
    # after passing validation, etc.) -- surfaced explicitly, never
    # silently converted into a "clean" result.
    ERROR = "ERROR"


def _uuid() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    claim_id: Mapped[str] = mapped_column(String(32), ForeignKey("claims.id"))
    evidence_id: Mapped[str] = mapped_column(String(32), ForeignKey("evidence.id"))

    signal_name: Mapped[str] = mapped_column(String(100))
    signal_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    signal_status: Mapped[SignalStatus] = mapped_column(Enum(SignalStatus))
    explanation: Mapped[str] = mapped_column(Text)
    raw_signals: Mapped[dict] = mapped_column(JSON, default=dict)

    analysis_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    model_version: Mapped[str] = mapped_column(String(100))
