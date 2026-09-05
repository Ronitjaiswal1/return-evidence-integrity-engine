from __future__ import annotations

from app.aggregation.aggregator import compute_risk_assessment
from app.aggregation.normalization import SignalOutput
from app.economics.calculator import compute_economics
from evaluation.economics_metrics import NOT_AVAILABLE, compute_economics_rollup
from evaluation.harness import CaseRunResult
from evaluation.schema import DataSource, EvaluationCase, EvidenceFixtureSpec, FixtureKind, ScenarioLabel, SplitName

_TS = "2026-01-01T00:00:00+00:00"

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
    SignalOutput("sku_consistency", "SKU_MISMATCH", 0.2),
    SignalOutput("claim_evidence_consistency", "CLAIM_EVIDENCE_MISMATCH", 0.2),
    SignalOutput("digital_evidence_integrity", "NO_INTEGRITY_CONCERN", 0.0),
]


def _case(case_id: str, claim_value: float | None) -> EvaluationCase:
    return EvaluationCase(
        case_id=case_id,
        split=SplitName.DEVELOPMENT,
        data_source=DataSource.DEMO_SYNTHETIC,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="OTHER",
        evidence=EvidenceFixtureSpec(kind=FixtureKind.TINY),
        claim_value_inr=claim_value,
    )


def _result(case_id: str, outputs, claim_value: float | None) -> CaseRunResult:
    case = _case(case_id, claim_value)
    assessment = compute_risk_assessment(case.case_id, case.case_id, outputs, claim_value, _TS)
    economics = compute_economics(
        claim_value_inr=assessment.claim_value_inr,
        potential_exposure_inr=assessment.potential_exposure_inr,
        risk_tier=assessment.risk_tier,
        recommended_action=assessment.recommended_action,
    )
    return CaseRunResult(case=case, signals={}, assessment=assessment, economics=economics)


def test_rollup_sums_across_cases_with_claim_value():
    results = [
        _result("A", _CLEAN, 1000.0),
        _result("B", _HIGH_RISK, 5000.0),
    ]
    rollup = compute_economics_rollup(results)
    assert rollup.total_cases == 2
    assert rollup.cases_with_claim_value == 2
    assert rollup.total_claim_value_inr == 6000.0
    assert rollup.total_potential_exposure_inr == 6000.0
    assert rollup.assumptions_version == "economics-v1"


def test_rollup_excludes_cases_with_no_claim_value_from_sums_but_counts_them():
    results = [
        _result("A", _CLEAN, None),
        _result("B", _HIGH_RISK, 5000.0),
    ]
    rollup = compute_economics_rollup(results)
    assert rollup.total_cases == 2
    assert rollup.cases_with_claim_value == 1
    assert rollup.total_claim_value_inr == 5000.0


def test_rollup_reports_not_available_when_no_case_has_a_claim_value():
    results = [_result("A", _CLEAN, None)]
    rollup = compute_economics_rollup(results)
    assert rollup.cases_with_claim_value == 0
    assert rollup.total_claim_value_inr == NOT_AVAILABLE
    assert rollup.total_expected_net_savings_inr == NOT_AVAILABLE
    assert rollup.assumptions_version is None


def test_rollup_excludes_harness_error_cases():
    ok = _result("A", _CLEAN, 1000.0)
    errored = CaseRunResult(case=_case("B", 5000.0), signals={}, assessment=None, economics=None, error="boom")
    rollup = compute_economics_rollup([ok, errored])
    assert rollup.total_cases == 2
    assert rollup.cases_with_claim_value == 1


def test_rollup_as_dict_round_trips_all_fields():
    rollup = compute_economics_rollup([_result("A", _CLEAN, 1000.0)])
    d = rollup.as_dict()
    assert set(d.keys()) == {
        "total_cases",
        "cases_with_claim_value",
        "total_claim_value_inr",
        "total_potential_exposure_inr",
        "total_estimated_avoidable_loss_inr",
        "total_estimated_review_cost_inr",
        "total_estimated_false_positive_cost_inr",
        "total_expected_net_savings_inr",
        "assumptions_version",
    }


def test_calibration_module_never_imports_economics():
    """Risk calibration (evaluation/calibrate_aggregation.py) must never
    read economics figures -- risk calibration and economic assumptions are
    two independent concerns (see app.economics's package docstring and
    RISK_REGISTER.md's economics entries)."""
    import evaluation.calibrate_aggregation as calibration_module

    source = open(calibration_module.__file__, encoding="utf-8").read()
    import_lines = [line for line in source.splitlines() if line.strip().startswith(("import ", "from "))]
    assert not any("economics" in line for line in import_lines)
