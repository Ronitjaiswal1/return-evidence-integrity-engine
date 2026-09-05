"""Data shapes for the risk-aggregation layer -- Phase 2E-B."""
from __future__ import annotations

import enum
from dataclasses import dataclass, field


class RiskTier(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class RecommendedAction(str, enum.Enum):
    AUTO_APPROVE = "AUTO_APPROVE"
    MANUAL_REVIEW = "MANUAL_REVIEW"
    HOLD_REQUEST_ADDITIONAL_EVIDENCE = "HOLD_REQUEST_ADDITIONAL_EVIDENCE"


# The one, fixed mapping from tier to action -- never configurable per
# merchant in this phase (ARCHITECTURE.md's "no auto-deny, ever" constraint
# is enforced here structurally: HOLD is the most aggressive action that
# exists, never a denial).
ACTION_BY_TIER: dict[RiskTier, RecommendedAction] = {
    RiskTier.LOW: RecommendedAction.AUTO_APPROVE,
    RiskTier.MEDIUM: RecommendedAction.MANUAL_REVIEW,
    RiskTier.HIGH: RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE,
}


class SignalAvailability(str, enum.Enum):
    """Whether a signal produced usable information for aggregation, and if
    not, why -- kept distinct from "risk" throughout this package. See the
    task brief's explicit requirement: an inability to verify something is
    not evidence of a problem."""

    AVAILABLE = "AVAILABLE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    ERROR = "ERROR"
    MISSING = "MISSING"  # the signal did not appear in the analysis report at all


@dataclass(frozen=True)
class NormalizedSignal:
    """One signal's contribution, on a common scale, ready for aggregation.

    `normalized_risk`: 0.0 (no concern) to 1.0 (maximum concern this signal
    can express) -- always populated with *some* number for documentation
    purposes, but MUST be ignored by the aggregator whenever `confidence` is
    0.0 (see `availability`).

    `confidence`: 0.0 to 1.0, this specific case's weight-within-the-signal
    -type -- NOT the signal-type's general reliability (that lives in
    `config.SignalWeight.base_weight`). 0.0 whenever `availability` is not
    AVAILABLE; reduced (not 0, not 1) for a signal's own documented
    ambiguous/"ask a human" status (e.g. SKU_REVIEW, CLAIM_REVIEW,
    INTEGRITY_REVIEW); 1.0 for a definitive reading.
    """

    signal_name: str
    availability: SignalAvailability
    normalized_risk: float
    confidence: float
    raw_status: str | None
    raw_value: float | None
    factor_summary: str

    def as_dict(self) -> dict:
        return {
            "signal_name": self.signal_name,
            "availability": self.availability.value,
            "normalized_risk": round(self.normalized_risk, 4),
            "confidence": round(self.confidence, 4),
            "raw_status": self.raw_status,
            "raw_value": self.raw_value,
        }


@dataclass(frozen=True)
class KeyFactor:
    signal_name: str
    direction: str  # "CONCERN" or "REASSURING"
    text: str
    impact: float  # magnitude used only for ranking, never shown to the user as a fabricated confidence


@dataclass(frozen=True)
class EvidenceIntegrityAssessment:
    claim_id: str
    evidence_id: str
    evidence_integrity_score: int | None  # 0-100, None only if literally no signal ran at all
    risk_tier: RiskTier
    recommended_action: RecommendedAction
    coverage: float  # fraction of total possible signal weight that was actually usable, 0-1
    signals: tuple[NormalizedSignal, ...]
    key_factors: tuple[KeyFactor, ...]
    explanation: str
    claim_value_inr: float | None
    potential_exposure_inr: float | None
    aggregation_version: str
    analysis_timestamp: str
    insufficient_evidence_note: str | None = field(default=None)
