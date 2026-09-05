from __future__ import annotations

from pydantic import BaseModel

from app.economics.calculator import Economics


class EconomicsRead(BaseModel):
    """Merchant economic impact estimate for one risk assessment -- see
    `app.economics` for the full formula and its documented assumptions.
    This is a DECISION-SUPPORT estimate, not a guarantee of savings; every
    money figure here is null when `claim_value_inr` was never recorded,
    never a fabricated placeholder. `roi` is the literal string
    "NOT_AVAILABLE" (not a fabricated number) whenever no review cost was
    incurred to compute a return against."""

    claim_value_inr: float | None
    potential_exposure_inr: float | None
    estimated_avoidable_loss_inr: float | None
    estimated_review_cost_inr: float | None
    estimated_false_positive_cost_inr: float | None
    expected_net_savings_inr: float | None
    roi: float | str | None
    assumptions_version: str

    @classmethod
    def from_economics(cls, economics: Economics) -> "EconomicsRead":
        return cls(
            claim_value_inr=economics.claim_value_inr,
            potential_exposure_inr=economics.potential_exposure_inr,
            estimated_avoidable_loss_inr=economics.estimated_avoidable_loss_inr,
            estimated_review_cost_inr=economics.estimated_review_cost_inr,
            estimated_false_positive_cost_inr=economics.estimated_false_positive_cost_inr,
            expected_net_savings_inr=economics.expected_net_savings_inr,
            roi=economics.roi,
            assumptions_version=economics.assumptions_version,
        )
