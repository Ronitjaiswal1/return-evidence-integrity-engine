from __future__ import annotations

import dataclasses

from app.aggregation.aggregator import compute_risk_assessment
from app.aggregation.config import AGGREGATION_V1
from app.aggregation.normalization import SignalOutput
from app.aggregation.schema import RecommendedAction, RiskTier

_TS = "2026-01-01T00:00:00+00:00"


def _assess(outputs, claim_value=2000.0):
    return compute_risk_assessment("claim-1", "evidence-1", outputs, claim_value, _TS)


ALL_CLEAN = [
    SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.9),
    SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None),
    SignalOutput("sku_consistency", "SKU_MATCH", 0.97),
    SignalOutput("claim_evidence_consistency", "CLAIM_CONSISTENT", 0.97),
    SignalOutput("digital_evidence_integrity", "NO_INTEGRITY_CONCERN", 0.02),
]

MULTI_CONCERN = [
    SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.9),
    SignalOutput("evidence_reuse", "HIGH_SIMILARITY_REUSE", 1.0),
    SignalOutput("sku_consistency", "SKU_MISMATCH", 0.2),
    SignalOutput("claim_evidence_consistency", "CLAIM_EVIDENCE_MISMATCH", 0.2),
    SignalOutput("digital_evidence_integrity", "NO_INTEGRITY_CONCERN", 0.0),
]


def test_all_clean_signals_yield_low_tier_and_auto_approve():
    result = _assess(ALL_CLEAN)
    assert result.risk_tier == RiskTier.LOW
    assert result.recommended_action == RecommendedAction.AUTO_APPROVE
    assert result.evidence_integrity_score >= 80


def test_multiple_concerning_signals_yield_high_tier_and_hold():
    result = _assess(MULTI_CONCERN)
    assert result.risk_tier == RiskTier.HIGH
    assert result.recommended_action == RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE


def test_score_is_always_within_0_to_100():
    for outputs in (ALL_CLEAN, MULTI_CONCERN, []):
        result = _assess(outputs)
        if result.evidence_integrity_score is not None:
            assert 0 <= result.evidence_integrity_score <= 100


def test_tier_action_mapping_is_fixed():
    from app.aggregation.schema import ACTION_BY_TIER

    assert ACTION_BY_TIER[RiskTier.LOW] == RecommendedAction.AUTO_APPROVE
    assert ACTION_BY_TIER[RiskTier.MEDIUM] == RecommendedAction.MANUAL_REVIEW
    assert ACTION_BY_TIER[RiskTier.HIGH] == RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE


def test_single_weak_concern_amid_clean_signals_does_not_reach_high():
    """Task brief Section 9: a strong SKU match + no reuse + good quality +
    one digital-integrity concern must not automatically become high risk."""
    outputs = [
        SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.95),
        SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None),
        SignalOutput("sku_consistency", "SKU_MATCH", 0.98),
        SignalOutput("claim_evidence_consistency", "CLAIM_CONSISTENT", 0.98),
        SignalOutput("digital_evidence_integrity", "MANIPULATION_INDICATORS", 0.65),
    ]
    result = _assess(outputs)
    assert result.risk_tier != RiskTier.HIGH


def test_multi_signal_concern_can_justify_low_score():
    """Task brief Section 9: SKU mismatch + reuse + claim mismatch may
    justify a substantially lower integrity score than any single signal
    alone would."""
    single_signal_outputs = [
        SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.9),
        SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None),
        SignalOutput("sku_consistency", "SKU_MISMATCH", 0.5),
        SignalOutput("claim_evidence_consistency", "CLAIM_CONSISTENT", 0.9),
        SignalOutput("digital_evidence_integrity", "NO_INTEGRITY_CONCERN", 0.0),
    ]
    multi_signal_result = _assess(MULTI_CONCERN)
    single_signal_result = _assess(single_signal_outputs)
    assert multi_signal_result.evidence_integrity_score < single_signal_result.evidence_integrity_score


def test_insufficient_evidence_everywhere_does_not_become_high():
    outputs = [
        SignalOutput("baseline_evidence_quality", "INSUFFICIENT_EVIDENCE", None),
        SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None),
        SignalOutput("sku_consistency", "INSUFFICIENT_EVIDENCE", None),
        SignalOutput("claim_evidence_consistency", "INSUFFICIENT_EVIDENCE", None),
        SignalOutput("digital_evidence_integrity", "INSUFFICIENT_EVIDENCE", None),
    ]
    result = _assess(outputs, claim_value=None)
    assert result.risk_tier != RiskTier.HIGH


def test_insufficient_evidence_everywhere_does_not_become_low_auto_approve():
    outputs = [
        SignalOutput("baseline_evidence_quality", "INSUFFICIENT_EVIDENCE", None),
        SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None),
        SignalOutput("sku_consistency", "INSUFFICIENT_EVIDENCE", None),
        SignalOutput("claim_evidence_consistency", "INSUFFICIENT_EVIDENCE", None),
        SignalOutput("digital_evidence_integrity", "INSUFFICIENT_EVIDENCE", None),
    ]
    result = _assess(outputs, claim_value=None)
    assert result.risk_tier != RiskTier.LOW
    assert result.recommended_action != RecommendedAction.AUTO_APPROVE
    assert result.insufficient_evidence_note is not None


def test_zero_coverage_uses_neutral_score_not_a_guess():
    outputs = [
        SignalOutput("baseline_evidence_quality", "ERROR", None),
        SignalOutput("evidence_reuse", "ERROR", None),
        SignalOutput("sku_consistency", "ERROR", None),
        SignalOutput("claim_evidence_consistency", "ERROR", None),
        SignalOutput("digital_evidence_integrity", "ERROR", None),
    ]
    result = _assess(outputs, claim_value=None)
    assert result.evidence_integrity_score == AGGREGATION_V1.zero_coverage_score
    assert result.coverage == 0.0
    assert result.risk_tier != RiskTier.LOW


def test_missing_signal_entirely_is_treated_like_unavailable_not_guessed():
    outputs = [
        SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.9),
        SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None),
        SignalOutput("sku_consistency", "SKU_MATCH", 0.95),
        # claim_evidence_consistency and digital_evidence_integrity absent entirely
    ]
    result = _assess(outputs)
    names = {s.signal_name for s in result.signals}
    assert names == {
        "baseline_evidence_quality",
        "evidence_reuse",
        "sku_consistency",
        "claim_evidence_consistency",
        "digital_evidence_integrity",
    }
    missing = [s for s in result.signals if s.signal_name == "digital_evidence_integrity"][0]
    assert missing.availability.value == "MISSING"


def test_explanation_never_states_fraud_outright():
    for outputs in (ALL_CLEAN, MULTI_CONCERN):
        result = _assess(outputs)
        lowered = result.explanation.lower()
        for phrase in (
            "fraud detected",
            "customer is fraudulent",
            "confirmed fraud",
            "this is a fraudulent return",
            "malicious customer",
            "customer fabricated",
        ):
            assert phrase not in lowered
        assert "does not establish" in lowered


def test_explanation_includes_score_tier_action_and_key_factors():
    result = _assess(MULTI_CONCERN)
    assert f"Evidence Integrity Score: {result.evidence_integrity_score}/100" in result.explanation
    assert "Risk Tier: HIGH" in result.explanation
    assert "HOLD / REQUEST ADDITIONAL EVIDENCE" in result.explanation
    assert "Key factors:" in result.explanation


def test_key_factors_are_capped_and_ranked_by_impact():
    result = _assess(MULTI_CONCERN)
    assert 1 <= len(result.key_factors) <= 3
    # The three real concerns (reuse, sku, claim consistency) should all appear
    # ahead of any reassuring factor for this scenario.
    assert all(f.direction == "CONCERN" for f in result.key_factors)


def test_clean_scenario_shows_reassuring_factors_not_empty():
    result = _assess(ALL_CLEAN)
    assert len(result.key_factors) > 0


def test_exposure_equals_claim_value_when_present():
    result = _assess(ALL_CLEAN, claim_value=4999.0)
    assert result.potential_exposure_inr == 4999.0
    assert result.claim_value_inr == 4999.0


def test_exposure_is_none_when_claim_value_is_none():
    result = _assess(ALL_CLEAN, claim_value=None)
    assert result.potential_exposure_inr is None


def test_aggregation_version_matches_locked_config():
    result = _assess(ALL_CLEAN)
    assert result.aggregation_version == AGGREGATION_V1.version == "aggregation-v1"


def test_signal_weights_sum_to_approximately_one():
    total = sum(w.base_weight for w in AGGREGATION_V1.signal_weights)
    assert abs(total - 1.0) < 1e-6


def test_aggregator_never_raises_on_malformed_signal_status():
    """Even a completely unexpected status string must not crash
    aggregation -- it is treated as an unrecognized/MISSING contribution."""
    outputs = [SignalOutput("sku_consistency", "SOME_FUTURE_STATUS_NOT_YET_DEFINED", 0.5)]
    result = _assess(outputs)
    assert result.risk_tier in (RiskTier.LOW, RiskTier.MEDIUM, RiskTier.HIGH)


def test_fallback_used_when_aggregation_raises(monkeypatch):
    import app.aggregation.aggregator as aggregator_module

    def _boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(aggregator_module, "_compute", _boom)
    result = compute_risk_assessment("claim-1", "evidence-1", ALL_CLEAN, 1000.0, _TS)
    assert result.risk_tier == RiskTier.MEDIUM
    assert result.recommended_action == RecommendedAction.MANUAL_REVIEW
    assert result.evidence_integrity_score is None
    assert "does not establish" in result.explanation.lower()


def test_coverage_floor_forces_medium_even_with_perfect_partial_score():
    """A single confident clean signal (well above the coverage floor's
    requirement) with everything else missing must not be trusted enough
    for an auto-approve."""
    outputs = [SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 1.0)]
    result = _assess(outputs)
    assert result.coverage < AGGREGATION_V1.min_coverage_for_low_tier
    assert result.risk_tier != RiskTier.LOW


def test_custom_config_can_be_passed_explicitly():
    custom = dataclasses.replace(AGGREGATION_V1, low_tier_min_score=101.0)  # impossible to reach LOW
    result = compute_risk_assessment("c", "e", ALL_CLEAN, None, _TS, config=custom)
    assert result.risk_tier != RiskTier.LOW
