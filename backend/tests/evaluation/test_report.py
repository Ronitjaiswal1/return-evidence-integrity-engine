from __future__ import annotations

import tempfile

from evaluation.dataset import DEVELOPMENT_CASES, FROZEN_HOLDOUT_CASES, cases_by_id
from evaluation.harness import run_cases
from evaluation.report import build_report, render_markdown


def _build() -> dict:
    by_id = cases_by_id()
    with tempfile.TemporaryDirectory() as evidence_dir, tempfile.TemporaryDirectory() as catalog_dir:
        dev_results = run_cases(DEVELOPMENT_CASES, by_id, evidence_dir, catalog_dir)
        holdout_results = run_cases(FROZEN_HOLDOUT_CASES, by_id, evidence_dir, catalog_dir)
    return build_report(dev_results, holdout_results)


def test_report_includes_dataset_provenance_and_freeze_status():
    report = _build()
    assert report["dataset"]["dataset_version"] == "eval-v2"
    assert report["dataset"]["development_case_count"] == len(DEVELOPMENT_CASES)
    assert report["dataset"]["frozen_holdout_case_count"] == len(FROZEN_HOLDOUT_CASES)
    assert report["dataset"]["frozen_holdout_integrity_intact"] is True


def test_report_methodology_states_synthetic_not_real_fraud():
    report = _build()
    lowered = report["methodology"].lower()
    assert "synthetic" in lowered
    assert "not real" in lowered or "no such dataset" in lowered
    assert "return fraud" in lowered or "return-fraud" in lowered


def test_report_never_claims_a_customer_committed_fraud():
    report = _build()
    import json

    full_text = json.dumps(report).lower()
    for phrase in ("customer committed fraud", "customer is fraudulent", "fraudulent customer"):
        assert phrase not in full_text


def test_markdown_renders_without_error_and_contains_key_sections():
    report = _build()
    markdown = render_markdown(report)
    assert "# Return Evidence Integrity Engine -- Evaluation Report" in markdown
    assert "## Methodology" in markdown
    assert "## Limitations" in markdown
    assert "Frozen holdout integrity" in markdown
    for signal_name in report["signals_evaluated"]:
        assert f"`{signal_name}`" in markdown


def test_all_signal_metrics_present_for_both_splits():
    report = _build()
    expected_signals = {
        "baseline_evidence_quality",
        "evidence_reuse",
        "sku_consistency",
        "claim_evidence_consistency",
        "digital_evidence_integrity",
    }
    assert set(report["development"]["metrics"].keys()) == expected_signals
    assert set(report["frozen_holdout"]["metrics"].keys()) == expected_signals


def test_low_coverage_signal_reports_not_available_where_appropriate():
    """claim_evidence_consistency's holdout binary metrics have very few
    unambiguously-labeled cases -- confirm at least one NOT_AVAILABLE
    genuinely appears somewhere in the holdout report rather than every
    ratio being silently computed from an empty denominator."""
    report = _build()
    import json

    holdout_text = json.dumps(report["frozen_holdout"])
    assert "NOT_AVAILABLE" in holdout_text
