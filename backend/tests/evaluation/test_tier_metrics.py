from __future__ import annotations

from app.aggregation.aggregator import compute_risk_assessment
from app.aggregation.normalization import SignalOutput
from evaluation.harness import CaseRunResult
from evaluation.schema import DataSource, EvaluationCase, EvidenceFixtureSpec, FixtureKind, ScenarioLabel, SplitName
from evaluation.tier_metrics import NOT_AVAILABLE, compute_tier_metrics

_TS = "2026-01-01T00:00:00+00:00"


def _case(case_id: str, expected_tier=None, claim_value=1000.0) -> EvaluationCase:
    return EvaluationCase(
        case_id=case_id,
        split=SplitName.DEVELOPMENT,
        data_source=DataSource.DEMO_SYNTHETIC,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="OTHER",
        evidence=EvidenceFixtureSpec(kind=FixtureKind.TINY),
        expected_risk_tier=expected_tier,
        claim_value_inr=claim_value,
    )


def _result_with_tier(case: EvaluationCase, outputs) -> CaseRunResult:
    assessment = compute_risk_assessment(case.case_id, case.case_id, outputs, case.claim_value_inr, _TS)
    return CaseRunResult(case=case, signals={}, assessment=assessment)


_CLEAN = [
    SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.9),
    SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None),
    SignalOutput("sku_consistency", "SKU_MATCH", 0.97),
    SignalOutput("claim_evidence_consistency", "CLAIM_CONSISTENT", 0.97),
    SignalOutput("digital_evidence_integrity", "NO_INTEGRITY_CONCERN", 0.02),
]

_HIGH_RISK = [
    SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.9),
    SignalOutput("evidence_reuse", "HIGH_SIMILARITY_REUSE", 1.0),
    SignalOutput("sku_consistency", "SKU_MISMATCH", 0.1),
    SignalOutput("claim_evidence_consistency", "CLAIM_EVIDENCE_MISMATCH", 0.1),
    SignalOutput("digital_evidence_integrity", "NO_INTEGRITY_CONCERN", 0.0),
]


def test_tier_match_rate_perfect_agreement():
    results = [
        _result_with_tier(_case("A", expected_tier="LOW"), _CLEAN),
        _result_with_tier(_case("B", expected_tier="HIGH"), _HIGH_RISK),
    ]
    metrics = compute_tier_metrics(results)
    assert metrics.tier_match_rate == 1.0
    assert metrics.tier_matches == 2
    assert metrics.mismatched_case_ids == []


def test_false_auto_approval_detected():
    """A case expected to need review/hold that the aggregator scored LOW."""
    results = [_result_with_tier(_case("A", expected_tier="HIGH"), _CLEAN)]
    metrics = compute_tier_metrics(results)
    assert metrics.mismatched_case_ids == ["A"]
    assert metrics.false_auto_approval_case_ids == ["A"]
    assert metrics.false_high_risk_case_ids == []


def test_false_high_risk_detected():
    """A case expected to stay clear of HIGH that the aggregator flagged HIGH."""
    results = [_result_with_tier(_case("A", expected_tier="LOW"), _HIGH_RISK)]
    metrics = compute_tier_metrics(results)
    assert metrics.mismatched_case_ids == ["A"]
    assert metrics.false_high_risk_case_ids == ["A"]
    assert metrics.false_auto_approval_case_ids == []


def test_tuple_expectation_accepts_either_tier():
    results = [_result_with_tier(_case("A", expected_tier=("MEDIUM", "HIGH")), _HIGH_RISK)]
    metrics = compute_tier_metrics(results)
    assert metrics.tier_match_rate == 1.0


def test_unlabeled_case_excluded_from_match_rate_but_counted_in_distribution():
    results = [
        _result_with_tier(_case("A", expected_tier=None), _CLEAN),
        _result_with_tier(_case("B", expected_tier="LOW"), _CLEAN),
    ]
    metrics = compute_tier_metrics(results)
    assert metrics.labeled_cases == 1
    assert metrics.total_cases == 2
    assert sum(metrics.tier_distribution.values()) == 2


def test_no_labeled_cases_reports_not_available():
    results = [_result_with_tier(_case("A", expected_tier=None), _CLEAN)]
    metrics = compute_tier_metrics(results)
    assert metrics.tier_match_rate == NOT_AVAILABLE


def test_harness_error_cases_excluded_from_distribution_but_listed():
    case = _case("A", expected_tier="LOW")
    error_result = CaseRunResult(case=case, signals={}, assessment=None, error="boom")
    metrics = compute_tier_metrics([error_result])
    assert metrics.harness_error_case_ids == ["A"]
    assert sum(metrics.tier_distribution.values()) == 0


def test_average_exposure_by_tier_computed_only_when_present():
    results = [
        _result_with_tier(_case("A", expected_tier="LOW", claim_value=1000.0), _CLEAN),
        _result_with_tier(_case("B", expected_tier="LOW", claim_value=3000.0), _CLEAN),
    ]
    metrics = compute_tier_metrics(results)
    assert metrics.average_potential_exposure_inr_by_tier["LOW"] == 2000.0
    assert metrics.average_potential_exposure_inr_by_tier["HIGH"] == NOT_AVAILABLE


def test_auto_approve_and_manual_review_rates_sum_to_one():
    results = [
        _result_with_tier(_case("A", expected_tier="LOW"), _CLEAN),
        _result_with_tier(_case("B", expected_tier="HIGH"), _HIGH_RISK),
    ]
    metrics = compute_tier_metrics(results)
    assert abs(metrics.auto_approve_rate + metrics.manual_review_or_hold_rate - 1.0) < 1e-9
