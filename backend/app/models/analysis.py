from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class SignalStatus(str, enum.Enum):
    """Status vocabulary for the baseline evidence-quality signal specifically.

    Phase 1 bound AnalysisResult.signal_status directly to this one enum,
    implicitly assuming every signal would share one closed set of statuses.
    That assumption broke in Phase 2A: the evidence-reuse signal needs its
    own vocabulary (NO_PRIOR_MATCH / POSSIBLE_REUSE / HIGH_SIMILARITY_REUSE --
    see app.signals.evidence_reuse.ReuseStatus) that has nothing to do with
    "is this image sharp enough". Rather than force every future signal
    through one shared enum (which would either be a meaningless superset or
    would require constant edits to this file for every new signal),
    AnalysisResult.signal_status is now a plain string column: each signal
    module defines and documents its own small closed enum, and this column
    just stores whichever value that signal produced. SignalStatus itself is
    unchanged and still used by the baseline signal.
    """

    # A real baseline analysis completed. This is NOT a full fraud
    # determination -- see ARCHITECTURE.md; only two of four planned
    # signals exist as of Phase 2A.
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
    # Plain string, not a bound Python Enum -- see the SignalStatus docstring
    # above for why. Values are still one of a signal-specific closed set;
    # that set just isn't enforced at the DB layer across all signals at once.
    signal_status: Mapped[str] = mapped_column(String(50))
    explanation: Mapped[str] = mapped_column(Text)
    raw_signals: Mapped[dict] = mapped_column(JSON, default=dict)

    analysis_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    model_version: Mapped[str] = mapped_column(String(100))
