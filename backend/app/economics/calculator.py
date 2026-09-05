"""
Merchant economics calculator -- Phase 2F.

`compute_economics` is a pure function: (claim value, potential exposure,
risk tier, recommended action) -> `Economics`. Like `app.aggregation.aggregator`,
it never touches a database, a file, or the network, and never raises on
well-formed input.

Formula (deterministic, documented, no learned/opaque model):

    estimated_avoidable_loss_inr = potential_exposure_inr * avoidable_loss_rate[tier]

`estimated_avoidable_loss_inr` is reported for every tier as an
INFORMATIONAL figure -- "how much of this tier's exposure the loss-rate
assumption implies is at stake" -- regardless of what action is
recommended. Review cost, false-positive cost, net savings, and ROI, by
contrast, are only ever nonzero when the recommended action actually
performs a review step (MANUAL_REVIEW or HOLD_REQUEST_ADDITIONAL_EVIDENCE):
AUTO_APPROVE performs no verification step, so attributing "savings" or a
"review cost" to it would fabricate a cost/benefit that did not occur. This
is a documented design choice, not an oversight -- see
`tests/economics/test_calculator.py::test_auto_approve_has_zero_review_cost_and_savings`.

    estimated_review_cost_inr = manual_review_cost_inr if action requires review else 0
    estimated_false_positive_cost_inr =
        (1 - avoidable_loss_rate[tier]) * false_positive_cost_inr if action requires review else 0
    expected_net_savings_inr =
        (estimated_avoidable_loss_inr - estimated_review_cost_inr - estimated_false_positive_cost_inr)
        if action requires review else 0
    roi = expected_net_savings_inr / estimated_review_cost_inr, or NOT_AVAILABLE if review cost is 0

`estimated_false_positive_cost_inr` treats `(1 - avoidable_loss_rate[tier])`
as the modeled share of this tier's claims that are legitimate -- a direct,
documented derivation of the SAME declared economic assumption used for
avoidable loss, not a newly invented figure. See `config.py` for every
constant's value and rationale.

Every money figure is clamped to be non-negative before use -- claim value
is already validated non-negative at API intake (see
`app.schemas.claim.ClaimCreate`), but this module defends independently
against a negative value reaching it by any other path (e.g. the evaluation
dataset, which is plain Python data with no Pydantic validation).
"""
from __future__ import annotations

from dataclasses import dataclass

from app.aggregation.schema import RecommendedAction, RiskTier
from app.economics.config import ECONOMICS_V1, EconomicsConfig

NOT_AVAILABLE = "NOT_AVAILABLE"


@dataclass(frozen=True)
class Economics:
    claim_value_inr: float | None
    potential_exposure_inr: float | None
    estimated_avoidable_loss_inr: float | None
    estimated_review_cost_inr: float | None
    estimated_false_positive_cost_inr: float | None
    expected_net_savings_inr: float | None
    roi: float | str | None
    assumptions_version: str


def compute_economics(
    claim_value_inr: float | None,
    potential_exposure_inr: float | None,
    risk_tier: RiskTier,
    recommended_action: RecommendedAction,
    config: EconomicsConfig = ECONOMICS_V1,
) -> Economics:
    """Nullable fields are used, never a fabricated number, when the claim
    value (and therefore exposure) is unavailable -- see
    `test_missing_claim_value_yields_all_null_money_fields`."""
    if potential_exposure_inr is None:
        return Economics(
            claim_value_inr=claim_value_inr,
            potential_exposure_inr=None,
            estimated_avoidable_loss_inr=None,
            estimated_review_cost_inr=None,
            estimated_false_positive_cost_inr=None,
            expected_net_savings_inr=None,
            roi=None,
            assumptions_version=config.version,
        )

    # Defense in depth: never let a negative exposure figure reach the
    # formula below, regardless of how it got here (see module docstring).
    exposure = max(0.0, potential_exposure_inr)

    loss_rate = config.loss_rate_for_tier(risk_tier).value
    avoidable_loss = round(exposure * loss_rate, 2)

    requires_review = recommended_action != RecommendedAction.AUTO_APPROVE

    if requires_review:
        review_cost = round(config.manual_review_cost_inr.value, 2)
        false_positive_cost = round((1.0 - loss_rate) * config.false_positive_cost_inr.value, 2)
        net_savings = round(avoidable_loss - review_cost - false_positive_cost, 2)
        roi: float | str = round(net_savings / review_cost, 4) if review_cost > 0 else NOT_AVAILABLE
    else:
        review_cost = 0.0
        false_positive_cost = 0.0
        net_savings = 0.0
        # No review was performed for an AUTO_APPROVE recommendation, so
        # "return on review cost" is undefined -- NOT_AVAILABLE, never a
        # fabricated 0.0 or infinite value.
        roi = NOT_AVAILABLE

    return Economics(
        claim_value_inr=claim_value_inr,
        potential_exposure_inr=exposure,
        estimated_avoidable_loss_inr=avoidable_loss,
        estimated_review_cost_inr=review_cost,
        estimated_false_positive_cost_inr=false_positive_cost,
        expected_net_savings_inr=net_savings,
        roi=roi,
        assumptions_version=config.version,
    )
