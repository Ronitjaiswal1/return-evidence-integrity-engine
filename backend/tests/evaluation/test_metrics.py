from __future__ import annotations

from evaluation.harness import CaseRunResult
from evaluation.metrics import NOT_AVAILABLE, compute_signal_metrics
from evaluation.schema import DataSource, EvaluationCase, EvidenceFixtureSpec, FixtureKind, ScenarioLabel, SplitName


def _case(case_id: str, expected_sku=None, expected_reuse=None, claim_value_inr=None) -> EvaluationCase:
    return EvaluationCase(
        case_id=case_id,
        split=SplitName.DEVELOPMENT,
        data_source=DataSource.DEMO_SYNTHETIC,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="OTHER",
        evidence=EvidenceFixtureSpec(kind=FixtureKind.TINY),
        expected_sku_condition=expected_sku,
        expected_reuse_condition=expected_reuse,
        claim_value_inr=claim_value_inr,
    )


def _result(case: EvaluationCase, sku_status: str | None = None, reuse_status: str | None = None) -> CaseRunResult:
    signals = {}
    if sku_status is not None:
        signals["sku_consistency"] = {"signal_status": sku_status, "signal_value": None, "raw_signals": {}}
    if reuse_status is not None:
        signals["evidence_reuse"] = {"signal_status": reuse_status, "signal_value": None, "raw_signals": {}}
    return CaseRunResult(case=case, signals=signals)


def test_scenario_match_rate_perfect_agreement():
    results = [
        _result(_case("A", expected_sku="SKU_MATCH"), sku_status="SKU_MATCH"),
        _result(_case("B", expected_sku="SKU_MISMATCH"), sku_status="SKU_MISMATCH"),
    ]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.scenario_match_rate == 1.0
    assert metrics.scenario_matches == 2
    assert metrics.scenario_mismatches == 0
    assert metrics.mismatched_case_ids == []


def test_scenario_mismatch_is_recorded():
    results = [_result(_case("A", expected_sku="SKU_MATCH"), sku_status="SKU_MISMATCH")]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.scenario_match_rate == 0.0
    assert metrics.mismatched_case_ids == ["A"]


def test_tuple_expectation_accepts_either_status():
    results = [
        _result(_case("A", expected_sku=("SKU_MATCH", "SKU_REVIEW")), sku_status="SKU_REVIEW"),
    ]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.scenario_match_rate == 1.0


def test_unlabeled_case_is_excluded_from_scenario_match_rate_but_counted_in_total():
    results = [
        _result(_case("A", expected_sku="SKU_MATCH"), sku_status="SKU_MATCH"),
        _result(_case("B", expected_sku=None), sku_status="SKU_MATCH"),
    ]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.total_cases == 2
    assert metrics.labeled_cases == 1
    assert metrics.coverage == 0.5


def test_binary_precision_recall_confusion_counts():
    results = [
        _result(_case("TP", expected_sku="SKU_MISMATCH"), sku_status="SKU_MISMATCH"),
        _result(_case("FN", expected_sku="SKU_MISMATCH"), sku_status="SKU_MATCH"),
        _result(_case("FP", expected_sku="SKU_MATCH"), sku_status="SKU_MISMATCH"),
        _result(_case("TN", expected_sku="SKU_MATCH"), sku_status="SKU_MATCH"),
    ]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.true_positives == 1
    assert metrics.false_negatives == 1
    assert metrics.false_positives == 1
    assert metrics.true_negatives == 1
    assert metrics.precision == 0.5
    assert metrics.recall == 0.5
    assert metrics.false_positive_rate == 0.5
    assert metrics.specificity == 0.5


def test_actual_abstain_status_counts_as_no_flag_for_a_should_not_flag_case():
    """An unambiguous 'should not flag' expectation (SKU_MATCH) whose actual
    output happens to be the deliberate abstain status (SKU_REVIEW) still
    enters the binary calculation -- SKU_REVIEW is not itself a 'flag'
    outcome, so it correctly counts as a true negative here, even though
    the broader scenario-match-rate treats it as a mismatch (expected
    exactly SKU_MATCH, got SKU_REVIEW)."""
    results = [_result(_case("A", expected_sku="SKU_MATCH"), sku_status="SKU_REVIEW")]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.scenario_match_rate == 0.0
    assert metrics.binary_labeled_cases == 1
    assert metrics.true_negatives == 1
    assert metrics.false_positives == 0


def test_case_whose_own_expected_condition_is_itself_an_abstain_status_is_excluded_from_binary():
    """When the EXPECTED condition itself names an abstain-only status
    (e.g. a case designed to legitimately land in SKU_REVIEW), that case is
    excluded from the binary flag/no-flag calculation entirely -- it was
    never a 'should flag' or 'should not flag' case to begin with."""
    results = [_result(_case("A", expected_sku="SKU_REVIEW"), sku_status="SKU_REVIEW")]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.scenario_match_rate == 1.0
    assert metrics.binary_labeled_cases == 0
    assert metrics.precision == NOT_AVAILABLE
    assert metrics.recall == NOT_AVAILABLE
    assert "SKU_REVIEW" in metrics.confusion_matrix
    assert metrics.confusion_matrix["SKU_REVIEW"]["SKU_REVIEW"] == 1


def test_no_binary_labeled_cases_reports_not_available_not_zero():
    results = [_result(_case("A", expected_sku=("SKU_MATCH", "SKU_REVIEW")), sku_status="SKU_MATCH")]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.binary_labeled_cases == 0
    assert metrics.precision == NOT_AVAILABLE
    assert metrics.false_positive_rate == NOT_AVAILABLE


def test_baseline_signal_has_no_binary_metrics():
    case = EvaluationCase(
        case_id="A",
        split=SplitName.DEVELOPMENT,
        data_source=DataSource.DEMO_SYNTHETIC,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="OTHER",
        evidence=EvidenceFixtureSpec(kind=FixtureKind.TINY),
        expected_baseline_condition="BASELINE_ONLY",
    )
    result = CaseRunResult(
        case=case, signals={"baseline_evidence_quality": {"signal_status": "BASELINE_ONLY", "signal_value": 0.5, "raw_signals": {}}}
    )
    metrics = compute_signal_metrics([result], "baseline_evidence_quality")
    assert metrics.precision == NOT_AVAILABLE
    assert metrics.binary_labeled_cases == 0
    assert metrics.scenario_match_rate == 1.0


def test_observed_false_positive_claim_value_sums_only_fp_cases():
    results = [
        _result(_case("FP1", expected_sku="SKU_MATCH", claim_value_inr=1000.0), sku_status="SKU_MISMATCH"),
        _result(_case("FP2", expected_sku="SKU_MATCH", claim_value_inr=500.0), sku_status="SKU_MISMATCH"),
        _result(_case("TN", expected_sku="SKU_MATCH", claim_value_inr=2000.0), sku_status="SKU_MATCH"),
    ]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.false_positive_case_ids == ["FP1", "FP2"]
    assert metrics.observed_false_positive_claim_value_inr == 1500.0


def test_observed_false_positive_claim_value_is_zero_when_no_false_positives():
    results = [_result(_case("TN", expected_sku="SKU_MATCH", claim_value_inr=2000.0), sku_status="SKU_MATCH")]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.observed_false_positive_claim_value_inr == 0.0


def test_missing_signal_output_is_treated_as_no_match_not_a_crash():
    results = [_result(_case("A", expected_sku="SKU_MATCH"), sku_status=None)]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.scenario_matches == 0
    assert metrics.scenario_mismatches == 1


def test_error_status_counts_toward_error_rate():
    results = [_result(_case("A", expected_sku="SKU_MATCH"), sku_status="ERROR")]
    metrics = compute_signal_metrics(results, "sku_consistency")
    assert metrics.error_rate == 1.0
