from __future__ import annotations

from app.aggregation.schema import EvidenceIntegrityAssessment
from app.economics.calculator import Economics, compute_economics


def get_economics_for_assessment(assessment: EvidenceIntegrityAssessment) -> Economics:
    """Derive the merchant economics estimate from an already-computed risk
    assessment. Deliberately a thin, separate call (not folded into
    `app.aggregation.aggregator`) -- risk calibration and economic
    assumptions are two independent concerns with two independently
    documented sets of constants (see `app.economics`'s package docstring)."""
    return compute_economics(
        claim_value_inr=assessment.claim_value_inr,
        potential_exposure_inr=assessment.potential_exposure_inr,
        risk_tier=assessment.risk_tier,
        recommended_action=assessment.recommended_action,
    )
