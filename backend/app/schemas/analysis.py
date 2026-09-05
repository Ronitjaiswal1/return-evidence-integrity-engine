from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AnalysisRead(BaseModel):
    """One signal's result. `signal_status` is a plain string, not a fixed
    enum: each signal defines its own status vocabulary (see
    app.models.analysis.SignalStatus's docstring for why), so this schema
    accepts whatever value that signal produced rather than enumerating every
    signal's statuses in one shared type. Existing consumers comparing this
    field to a specific string (e.g. "BASELINE_ONLY") are unaffected."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    claim_id: str
    evidence_id: str
    signal_name: str
    signal_value: float | None
    signal_status: str
    explanation: str
    raw_signals: dict
    analysis_timestamp: datetime
    model_version: str


class AnalysisReport(BaseModel):
    """The full analysis result for one piece of evidence: every signal that
    has been run against it, latest result per signal. Phase 1 had exactly
    one signal, so its API returned a single AnalysisRead object directly;
    Phase 2A adds a second signal, so the endpoint now returns this wrapper
    instead. Each individual signal's shape (AnalysisRead) is unchanged."""

    claim_id: str
    evidence_id: str
    signals: list[AnalysisRead] = Field(default_factory=list)
