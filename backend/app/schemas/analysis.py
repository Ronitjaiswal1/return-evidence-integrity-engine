from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.analysis import SignalStatus


class AnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    claim_id: str
    evidence_id: str
    signal_name: str
    signal_value: float | None
    signal_status: SignalStatus
    explanation: str
    raw_signals: dict
    analysis_timestamp: datetime
    model_version: str
