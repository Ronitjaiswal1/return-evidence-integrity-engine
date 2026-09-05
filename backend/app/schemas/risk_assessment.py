from __future__ import annotations

from pydantic import BaseModel

from app.aggregation.schema import EvidenceIntegrityAssessment
from app.economics.calculator import Economics
from app.schemas.economics import EconomicsRead


class NormalizedSignalRead(BaseModel):
    signal_name: str
    availability: str
    normalized_risk: float
    confidence: float
    raw_status: str | None
    raw_value: float | None


class KeyFactorRead(BaseModel):
    signal_name: str
    direction: str
    text: str


class RiskAssessmentRead(BaseModel):
    """The merchant-facing risk assessment for one piece of evidence --
    combines all implemented signals (see app.aggregation) into one
    transparent score/tier/action, WITHOUT hiding the individual signal
    results behind it (see `signals` below). Never a fraud determination --
    see `explanation`'s fixed closing disclaimer, present in every response."""

    claim_id: str
    evidence_id: str
    evidence_integrity_score: int | None
    risk_tier: str
    recommended_action: str
    coverage: float
    claim_value_inr: float | None
    potential_exposure_inr: float | None
    signals: list[NormalizedSignalRead]
    key_factors: list[KeyFactorRead]
    explanation: str
    insufficient_evidence_note: str | None
    aggregation_version: str
    analysis_timestamp: str
    economics: EconomicsRead

    @classmethod
    def from_assessment(
        cls, assessment: EvidenceIntegrityAssessment, economics: Economics
    ) -> "RiskAssessmentRead":
        return cls(
            claim_id=assessment.claim_id,
            evidence_id=assessment.evidence_id,
            evidence_integrity_score=assessment.evidence_integrity_score,
            risk_tier=assessment.risk_tier.value,
            recommended_action=assessment.recommended_action.value,
            coverage=assessment.coverage,
            claim_value_inr=assessment.claim_value_inr,
            potential_exposure_inr=assessment.potential_exposure_inr,
            economics=EconomicsRead.from_economics(economics),
            signals=[
                NormalizedSignalRead(
                    signal_name=s.signal_name,
                    availability=s.availability.value,
                    normalized_risk=round(s.normalized_risk, 4),
                    confidence=round(s.confidence, 4),
                    raw_status=s.raw_status,
                    raw_value=s.raw_value,
                )
                for s in assessment.signals
            ],
            key_factors=[
                KeyFactorRead(signal_name=f.signal_name, direction=f.direction, text=f.text)
                for f in assessment.key_factors
            ],
            explanation=assessment.explanation,
            insufficient_evidence_note=assessment.insufficient_evidence_note,
            aggregation_version=assessment.aggregation_version,
            analysis_timestamp=assessment.analysis_timestamp,
        )
