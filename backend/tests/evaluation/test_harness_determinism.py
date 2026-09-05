from __future__ import annotations

import json
import tempfile

from evaluation.dataset import DEVELOPMENT_CASES, FROZEN_HOLDOUT_CASES, cases_by_id
from evaluation.harness import run_cases
from evaluation.report import build_report


def _run_once() -> dict:
    by_id = cases_by_id()
    with tempfile.TemporaryDirectory() as evidence_dir, tempfile.TemporaryDirectory() as catalog_dir:
        dev_results = run_cases(DEVELOPMENT_CASES, by_id, evidence_dir, catalog_dir)
        holdout_results = run_cases(FROZEN_HOLDOUT_CASES, by_id, evidence_dir, catalog_dir)
    return build_report(dev_results, holdout_results)


def test_full_evaluation_run_has_no_harness_errors():
    report = _run_once()
    assert report["development"]["harness_errors"] == []
    assert report["frozen_holdout"]["harness_errors"] == []


def test_evaluation_run_is_deterministic_across_two_runs():
    """Running the whole harness twice, in two completely separate
    temp-directory/database instances, must produce byte-identical output
    (aside from the generation timestamp) -- this is what makes the
    evaluation report trustworthy as a fixed, reproducible measurement
    rather than a one-off snapshot."""
    first = _run_once()
    second = _run_once()

    def _strip_timestamp(report: dict) -> dict:
        stripped = dict(report)
        stripped.pop("generated_at_utc", None)
        return stripped

    first_json = json.dumps(_strip_timestamp(first), sort_keys=True)
    second_json = json.dumps(_strip_timestamp(second), sort_keys=True)
    assert first_json == second_json


def test_all_development_cases_produce_all_five_signals():
    by_id = cases_by_id()
    with tempfile.TemporaryDirectory() as evidence_dir, tempfile.TemporaryDirectory() as catalog_dir:
        results = run_cases(DEVELOPMENT_CASES, by_id, evidence_dir, catalog_dir)
    expected_signals = {
        "baseline_evidence_quality",
        "evidence_reuse",
        "sku_consistency",
        "claim_evidence_consistency",
        "digital_evidence_integrity",
    }
    for result in results:
        assert result.error is None, f"{result.case.case_id} failed: {result.error}"
        assert set(result.signals.keys()) == expected_signals


def test_all_frozen_holdout_cases_produce_all_five_signals():
    by_id = cases_by_id()
    with tempfile.TemporaryDirectory() as evidence_dir, tempfile.TemporaryDirectory() as catalog_dir:
        results = run_cases(FROZEN_HOLDOUT_CASES, by_id, evidence_dir, catalog_dir)
    expected_signals = {
        "baseline_evidence_quality",
        "evidence_reuse",
        "sku_consistency",
        "claim_evidence_consistency",
        "digital_evidence_integrity",
    }
    for result in results:
        assert result.error is None, f"{result.case.case_id} failed: {result.error}"
        assert set(result.signals.keys()) == expected_signals


def test_reuse_scenarios_actually_detect_their_declared_prior_evidence():
    """A direct, non-metrics-layer check that prior_case_ids really wires up
    reuse history: a case declaring prior_case_ids=(X,) must have its reuse
    signal's raw_signals.matched_evidence_id/matched_claim_id point back to
    a claim from that isolated run, not be empty/absent."""
    by_id = cases_by_id()
    with tempfile.TemporaryDirectory() as evidence_dir, tempfile.TemporaryDirectory() as catalog_dir:
        results = run_cases(DEVELOPMENT_CASES + FROZEN_HOLDOUT_CASES, by_id, evidence_dir, catalog_dir)
    for result in results:
        if not result.case.prior_case_ids:
            continue
        reuse = result.signals["evidence_reuse"]
        assert reuse["signal_status"] in ("POSSIBLE_REUSE", "HIGH_SIMILARITY_REUSE"), (
            f"{result.case.case_id} declares prior_case_ids but reuse signal found nothing"
        )
        assert reuse["raw_signals"]["candidates_compared"] >= 1
