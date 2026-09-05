from __future__ import annotations

import dataclasses

import pytest

from app.aggregation.schema import RecommendedAction, RiskTier
from app.economics.calculator import NOT_AVAILABLE, compute_economics
from app.economics.config import ECONOMICS_V1


def test_exposure_is_passed_through_unchanged_when_non_negative():
    result = compute_economics(2000.0, 2000.0, RiskTier.LOW, RecommendedAction.AUTO_APPROVE)
    assert result.potential_exposure_inr == 2000.0
    assert result.claim_value_inr == 2000.0


def test_expected_avoidable_loss_matches_exposure_times_tier_rate():
    result = compute_economics(5000.0, 5000.0, RiskTier.HIGH, RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE)
    high_rate = ECONOMICS_V1.loss_rate_for_tier(RiskTier.HIGH).value
    assert result.estimated_avoidable_loss_inr == round(5000.0 * high_rate, 2)
    assert result.estimated_avoidable_loss_inr == 2500.0  # matches this phase's own worked example


def test_review_cost_is_charged_for_manual_review_and_hold_not_auto_approve():
    low = compute_economics(1000.0, 1000.0, RiskTier.LOW, RecommendedAction.AUTO_APPROVE)
    medium = compute_economics(1000.0, 1000.0, RiskTier.MEDIUM, RecommendedAction.MANUAL_REVIEW)
    high = compute_economics(1000.0, 1000.0, RiskTier.HIGH, RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE)

    assert low.estimated_review_cost_inr == 0.0
    assert medium.estimated_review_cost_inr == ECONOMICS_V1.manual_review_cost_inr.value
    assert high.estimated_review_cost_inr == ECONOMICS_V1.manual_review_cost_inr.value


def test_false_positive_cost_uses_one_minus_loss_rate_and_only_applies_under_review():
    medium = compute_economics(1000.0, 1000.0, RiskTier.MEDIUM, RecommendedAction.MANUAL_REVIEW)
    medium_rate = ECONOMICS_V1.loss_rate_for_tier(RiskTier.MEDIUM).value
    expected_fp_cost = round((1.0 - medium_rate) * ECONOMICS_V1.false_positive_cost_inr.value, 2)
    assert medium.estimated_false_positive_cost_inr == expected_fp_cost

    low = compute_economics(1000.0, 1000.0, RiskTier.LOW, RecommendedAction.AUTO_APPROVE)
    assert low.estimated_false_positive_cost_inr == 0.0


def test_expected_net_savings_is_loss_minus_review_minus_false_positive_cost():
    result = compute_economics(5000.0, 5000.0, RiskTier.HIGH, RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE)
    expected = round(
        result.estimated_avoidable_loss_inr
        - result.estimated_review_cost_inr
        - result.estimated_false_positive_cost_inr,
        2,
    )
    assert result.expected_net_savings_inr == expected


def test_auto_approve_has_zero_review_cost_false_positive_cost_and_savings():
    result = compute_economics(10_000.0, 10_000.0, RiskTier.LOW, RecommendedAction.AUTO_APPROVE)
    assert result.estimated_review_cost_inr == 0.0
    assert result.estimated_false_positive_cost_inr == 0.0
    assert result.expected_net_savings_inr == 0.0
    # An informational figure is still reported even though no action catches it.
    assert result.estimated_avoidable_loss_inr is not None


def test_roi_is_net_savings_over_review_cost_when_review_occurred():
    result = compute_economics(5000.0, 5000.0, RiskTier.HIGH, RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE)
    expected_roi = round(result.expected_net_savings_inr / result.estimated_review_cost_inr, 4)
    assert result.roi == expected_roi


def test_roi_is_not_available_when_no_review_cost_was_incurred():
    result = compute_economics(5000.0, 5000.0, RiskTier.LOW, RecommendedAction.AUTO_APPROVE)
    assert result.roi == NOT_AVAILABLE


def test_missing_claim_value_yields_all_null_money_fields():
    result = compute_economics(None, None, RiskTier.HIGH, RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE)
    assert result.claim_value_inr is None
    assert result.potential_exposure_inr is None
    assert result.estimated_avoidable_loss_inr is None
    assert result.estimated_review_cost_inr is None
    assert result.estimated_false_positive_cost_inr is None
    assert result.expected_net_savings_inr is None
    assert result.roi is None
    assert result.assumptions_version == ECONOMICS_V1.version


def test_zero_value_claim_produces_zero_exposure_and_zero_avoidable_loss():
    result = compute_economics(0.0, 0.0, RiskTier.HIGH, RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE)
    assert result.potential_exposure_inr == 0.0
    assert result.estimated_avoidable_loss_inr == 0.0
    # Review still costs something even for a zero-value claim -- reviewing
    # is not free just because the claim happens to be worth nothing.
    assert result.estimated_review_cost_inr == ECONOMICS_V1.manual_review_cost_inr.value
    # Net savings can legitimately be negative (review costs more than a
    # zero-value claim could ever lose) -- this is not "misleading negative
    # exposure," it is a correct, honest output of the model.
    assert result.expected_net_savings_inr < 0


def test_negative_exposure_is_clamped_to_zero_never_negative():
    """Defense in depth: even though intake validation already rejects a
    negative claim_value_inr (see app.schemas.claim.ClaimCreate's `ge=0`),
    this calculator must never itself produce a negative exposure/loss
    figure if a negative value reaches it by any other path (e.g. the
    evaluation dataset, which has no Pydantic validation)."""
    result = compute_economics(-500.0, -500.0, RiskTier.HIGH, RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE)
    assert result.potential_exposure_inr == 0.0
    assert result.estimated_avoidable_loss_inr == 0.0
    assert result.estimated_avoidable_loss_inr >= 0
    assert result.expected_net_savings_inr is not None  # never crashes or returns a fabricated negative exposure


def test_unusually_large_claim_scales_without_special_casing():
    result = compute_economics(50_000_000.0, 50_000_000.0, RiskTier.HIGH, RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE)
    high_rate = ECONOMICS_V1.loss_rate_for_tier(RiskTier.HIGH).value
    assert result.estimated_avoidable_loss_inr == round(50_000_000.0 * high_rate, 2)


@pytest.mark.parametrize("tier", list(RiskTier))
def test_every_tier_has_a_documented_avoidable_loss_rate(tier):
    param = ECONOMICS_V1.loss_rate_for_tier(tier)
    assert 0.0 <= param.value <= 1.0
    assert param.rationale  # every parameter must document why it has this value


def test_tier_specific_rates_are_monotonically_increasing_with_risk():
    low = ECONOMICS_V1.loss_rate_for_tier(RiskTier.LOW).value
    medium = ECONOMICS_V1.loss_rate_for_tier(RiskTier.MEDIUM).value
    high = ECONOMICS_V1.loss_rate_for_tier(RiskTier.HIGH).value
    assert low < medium < high


def test_assumptions_version_is_reported_on_every_computed_result():
    for tier, action in (
        (RiskTier.LOW, RecommendedAction.AUTO_APPROVE),
        (RiskTier.MEDIUM, RecommendedAction.MANUAL_REVIEW),
        (RiskTier.HIGH, RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE),
    ):
        result = compute_economics(1000.0, 1000.0, tier, action)
        assert result.assumptions_version == "economics-v1"


def test_every_economics_parameter_is_categorized_not_silently_observed():
    from app.economics.config import ParameterCategory

    assert ECONOMICS_V1.manual_review_cost_inr.category == ParameterCategory.ASSUMPTION
    assert ECONOMICS_V1.false_positive_cost_inr.category == ParameterCategory.ASSUMPTION
    for param in ECONOMICS_V1.avoidable_loss_rate_by_tier.values():
        assert param.category == ParameterCategory.ASSUMPTION


def test_potential_exposure_none_but_tier_still_available_does_not_crash():
    """A claim with no recorded value can still get a full risk assessment
    (see aggregation-v1) -- economics must degrade to nulls gracefully, not
    raise, in that case."""
    result = compute_economics(None, None, RiskTier.MEDIUM, RecommendedAction.MANUAL_REVIEW)
    assert result.estimated_avoidable_loss_inr is None
    assert result.roi is None


def test_config_is_immutable_dataclass_not_accidentally_mutated_between_calls():
    before = dataclasses.replace(ECONOMICS_V1)
    compute_economics(1000.0, 1000.0, RiskTier.HIGH, RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE)
    assert ECONOMICS_V1 == before
