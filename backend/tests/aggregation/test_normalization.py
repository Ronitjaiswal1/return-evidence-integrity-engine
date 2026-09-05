from __future__ import annotations

from app.aggregation.normalization import SignalOutput, missing_signal, normalize_signal
from app.aggregation.schema import SignalAvailability


def test_baseline_quality_available_uses_inverted_value():
    result = normalize_signal(SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.9))
    assert result.availability == SignalAvailability.AVAILABLE
    assert abs(result.normalized_risk - 0.1) < 1e-9
    assert result.confidence == 1.0


def test_baseline_quality_insufficient_is_not_treated_as_risky():
    result = normalize_signal(SignalOutput("baseline_evidence_quality", "INSUFFICIENT_EVIDENCE", None))
    assert result.availability == SignalAvailability.INSUFFICIENT_EVIDENCE
    assert result.normalized_risk == 0.0
    assert result.confidence == 0.0


def test_baseline_quality_error_is_unavailable():
    result = normalize_signal(SignalOutput("baseline_evidence_quality", "ERROR", None))
    assert result.availability == SignalAvailability.ERROR
    assert result.confidence == 0.0


def test_reuse_no_prior_match_is_zero_risk_regardless_of_residual_similarity():
    """A NO_PRIOR_MATCH result can still carry a non-None signal_value (the
    closest candidate's similarity, even though it wasn't close enough to
    flag) -- that residual number must never leak into the risk score."""
    result = normalize_signal(SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", 0.53))
    assert result.normalized_risk == 0.0
    assert result.confidence == 1.0


def test_reuse_no_prior_match_with_none_value():
    result = normalize_signal(SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None))
    assert result.normalized_risk == 0.0
    assert result.confidence == 1.0


def test_reuse_high_similarity_uses_real_similarity_value():
    result = normalize_signal(SignalOutput("evidence_reuse", "HIGH_SIMILARITY_REUSE", 0.97))
    assert result.normalized_risk == 0.97
    assert result.confidence == 1.0


def test_reuse_possible_reuse_has_reduced_confidence():
    result = normalize_signal(SignalOutput("evidence_reuse", "POSSIBLE_REUSE", 0.85))
    assert result.normalized_risk == 0.85
    assert 0.0 < result.confidence < 1.0


def test_reuse_error_is_unavailable():
    result = normalize_signal(SignalOutput("evidence_reuse", "ERROR", None))
    assert result.availability == SignalAvailability.ERROR


def test_sku_match_low_risk():
    result = normalize_signal(SignalOutput("sku_consistency", "SKU_MATCH", 0.95))
    assert abs(result.normalized_risk - 0.05) < 1e-9
    assert result.confidence == 1.0


def test_sku_mismatch_high_risk():
    result = normalize_signal(SignalOutput("sku_consistency", "SKU_MISMATCH", 0.2))
    assert abs(result.normalized_risk - 0.8) < 1e-9
    assert result.confidence == 1.0


def test_sku_review_has_reduced_confidence():
    result = normalize_signal(SignalOutput("sku_consistency", "SKU_REVIEW", 0.8))
    assert 0.0 < result.confidence < 1.0


def test_sku_insufficient_evidence_is_not_risky():
    result = normalize_signal(SignalOutput("sku_consistency", "INSUFFICIENT_EVIDENCE", None))
    assert result.availability == SignalAvailability.INSUFFICIENT_EVIDENCE
    assert result.normalized_risk == 0.0
    assert result.confidence == 0.0


def test_claim_consistency_consistent_is_zero_risk():
    result = normalize_signal(SignalOutput("claim_evidence_consistency", "CLAIM_CONSISTENT", None))
    assert result.normalized_risk == 0.0
    assert result.confidence == 1.0


def test_claim_consistency_review_is_ambiguous():
    result = normalize_signal(SignalOutput("claim_evidence_consistency", "CLAIM_REVIEW", None))
    assert 0.0 < result.normalized_risk < 1.0
    assert 0.0 < result.confidence < 1.0


def test_claim_consistency_mismatch_is_high_risk():
    result = normalize_signal(SignalOutput("claim_evidence_consistency", "CLAIM_EVIDENCE_MISMATCH", None))
    assert result.normalized_risk >= 0.8
    assert result.confidence == 1.0


def test_claim_consistency_insufficient_is_not_risky():
    result = normalize_signal(SignalOutput("claim_evidence_consistency", "INSUFFICIENT_EVIDENCE", None))
    assert result.availability == SignalAvailability.INSUFFICIENT_EVIDENCE
    assert result.normalized_risk == 0.0
    assert result.confidence == 0.0


def test_digital_integrity_uses_real_concern_score():
    result = normalize_signal(SignalOutput("digital_evidence_integrity", "MANIPULATION_INDICATORS", 0.72))
    assert result.normalized_risk == 0.72
    assert result.confidence == 1.0


def test_digital_integrity_no_concern_is_zero_ish_risk():
    result = normalize_signal(SignalOutput("digital_evidence_integrity", "NO_INTEGRITY_CONCERN", 0.05))
    assert result.normalized_risk == 0.05
    assert result.confidence == 1.0


def test_digital_integrity_review_has_reduced_confidence():
    result = normalize_signal(SignalOutput("digital_evidence_integrity", "INTEGRITY_REVIEW", 0.35))
    assert 0.0 < result.confidence < 1.0


def test_digital_integrity_insufficient_is_not_risky():
    result = normalize_signal(SignalOutput("digital_evidence_integrity", "INSUFFICIENT_EVIDENCE", None))
    assert result.availability == SignalAvailability.INSUFFICIENT_EVIDENCE
    assert result.normalized_risk == 0.0
    assert result.confidence == 0.0


def test_unrecognized_signal_name_is_missing_not_guessed():
    result = normalize_signal(SignalOutput("some_future_signal", "WHATEVER", 0.9))
    assert result.availability == SignalAvailability.MISSING
    assert result.confidence == 0.0


def test_missing_signal_helper():
    result = missing_signal("sku_consistency")
    assert result.availability == SignalAvailability.MISSING
    assert result.confidence == 0.0
    assert result.raw_status is None


def test_every_normalized_signal_risk_and_confidence_are_bounded():
    statuses = [
        ("baseline_evidence_quality", "BASELINE_ONLY", 0.0),
        ("baseline_evidence_quality", "BASELINE_ONLY", 1.0),
        ("evidence_reuse", "HIGH_SIMILARITY_REUSE", 1.0),
        ("sku_consistency", "SKU_MISMATCH", 0.0),
        ("claim_evidence_consistency", "CLAIM_EVIDENCE_MISMATCH", None),
        ("digital_evidence_integrity", "MANIPULATION_INDICATORS", 1.0),
    ]
    for name, status, value in statuses:
        result = normalize_signal(SignalOutput(name, status, value))
        assert 0.0 <= result.normalized_risk <= 1.0
        assert 0.0 <= result.confidence <= 1.0
