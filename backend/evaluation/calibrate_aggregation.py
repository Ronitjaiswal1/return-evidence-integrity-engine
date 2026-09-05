"""
Development-only aggregation calibration -- Phase 2E-B.

*** THIS SCRIPT MUST NEVER BE RUN AGAINST `evaluation.dataset.FROZEN_HOLDOUT_CASES`. ***
It loads `DEVELOPMENT_CASES` only, runs the real signal pipeline once (via
`evaluation.harness`), then re-scores those SAME cached signal results under
one or more candidate `AggregationConfig`s -- this second step is cheap and
side-effect-free (`compute_risk_assessment` is a pure function), which is
what makes trying a few candidate weight/threshold sets here a documented,
transparent process rather than an opaque search: every candidate tried is
printed below, and the final choice in `app.aggregation.config.AGGREGATION_V1`
is a human decision made by reading this script's output, never an
automatically-optimized fit.

Each `EvaluationCase.expected_risk_tier` label was pre-registered in
`evaluation/dataset.py` BEFORE this script was ever run (see that module's
own comment above `_DEFAULT_EXPECTED_TIER_BY_LABEL`) -- running this script
and looking at a mismatch is allowed to change WEIGHTS or THRESHOLDS
(engineering judgment, applied here), but must never change an expected
-tier LABEL to make a mismatch disappear. See RISK_REGISTER.md's "Risk
Aggregation" section for why that boundary matters.

This is the actual, historical record of the one calibration decision made
this phase, reproducible on demand:

    Candidate A (initial guess): baseline=0.10, evidence_reuse=0.25,
    sku_consistency=0.25, claim_evidence_consistency=0.20,
    digital_evidence_integrity=0.20 -- scored 13/14 labeled development
    cases within their expected tier. The one miss: a CLEAN_LEGITIMATE case
    (correct SKU, no reuse, legible evidence) landed MEDIUM instead of LOW,
    because its evidence was a demo-catalog reference image, which
    digital_evidence_integrity is confirmed (RISK_REGISTER.md DEI-2) to
    falsely flag as MANIPULATION_INDICATORS -- at a 0.20 weight, enough to
    pull an otherwise-clean case out of LOW.

    Candidate B (locked as aggregation-v1, see app/aggregation/config.py):
    digital_evidence_integrity lowered to 0.10; the freed 0.10 moved to
    evidence_reuse and sku_consistency (0.25 -> 0.30 each), the two most
    information-dense, best-defined signals. Scored 14/14.

Usage:
    cd backend && source .venv/bin/activate
    python -m evaluation.calibrate_aggregation
"""
from __future__ import annotations

import dataclasses
import tempfile

from app.aggregation.aggregator import compute_risk_assessment
from app.aggregation.config import AGGREGATION_V1, AggregationConfig
from app.aggregation.normalization import SignalOutput
from evaluation.dataset import DEVELOPMENT_CASES, cases_by_id
from evaluation.harness import CaseRunResult, run_cases
from evaluation.schema import expectation_set


def _initial_guess_config() -> AggregationConfig:
    """Reconstructs Candidate A (the pre-calibration weight guess) from the
    now-locked AGGREGATION_V1, purely so this script remains a runnable,
    self-contained record of the comparison that was actually made -- not a
    live "try more candidates" search tool."""
    weight_map = {w.signal_name: w for w in AGGREGATION_V1.signal_weights}
    return dataclasses.replace(
        AGGREGATION_V1,
        signal_weights=(
            dataclasses.replace(weight_map["baseline_evidence_quality"], base_weight=0.10),
            dataclasses.replace(weight_map["evidence_reuse"], base_weight=0.25),
            dataclasses.replace(weight_map["sku_consistency"], base_weight=0.25),
            dataclasses.replace(weight_map["claim_evidence_consistency"], base_weight=0.20),
            dataclasses.replace(weight_map["digital_evidence_integrity"], base_weight=0.20),
        ),
    )


def _rescore_all(results: list[CaseRunResult], config: AggregationConfig) -> list[tuple[CaseRunResult, object]]:
    rescored = []
    for result in results:
        if result.error or not result.signals:
            rescored.append((result, None))
            continue
        signal_outputs = [
            SignalOutput(signal_name=name, signal_status=v["signal_status"], signal_value=v["signal_value"])
            for name, v in result.signals.items()
        ]
        assessment = compute_risk_assessment(
            claim_id=result.case.case_id,
            evidence_id=result.case.case_id,
            signal_outputs=signal_outputs,
            claim_value_inr=result.case.claim_value_inr,
            analysis_timestamp="1970-01-01T00:00:00+00:00",
            config=config,
        )
        rescored.append((result, assessment))
    return rescored


def evaluate_config(results: list[CaseRunResult], config: AggregationConfig, label: str) -> dict:
    rescored = _rescore_all(results, config)
    total_labeled = 0
    matches = 0
    mismatches: list[str] = []
    for result, assessment in rescored:
        expected = result.case.expected_risk_tier
        if expected is None or assessment is None:
            continue
        total_labeled += 1
        if assessment.risk_tier.value in expectation_set(expected):
            matches += 1
        else:
            mismatches.append(
                f"{result.case.case_id} ({result.case.scenario_label.value}): "
                f"score={assessment.evidence_integrity_score} tier={assessment.risk_tier.value} "
                f"expected={expected}"
            )
    match_rate = matches / total_labeled if total_labeled else None
    return {
        "label": label,
        "matches": matches,
        "total_labeled": total_labeled,
        "match_rate": match_rate,
        "mismatches": mismatches,
    }


def print_report(report: dict) -> None:
    print(f"\n=== {report['label']} ===")
    print(f"Scenario-tier match rate: {report['matches']}/{report['total_labeled']} ({report['match_rate']})")
    if report["mismatches"]:
        print("Mismatches:")
        for line in report["mismatches"]:
            print(f"  - {line}")


def main() -> None:
    by_id = cases_by_id()
    with tempfile.TemporaryDirectory() as evidence_dir, tempfile.TemporaryDirectory() as catalog_dir:
        results = run_cases(DEVELOPMENT_CASES, by_id, evidence_dir, catalog_dir)

    for result in results:
        if result.error:
            print(f"HARNESS ERROR on {result.case.case_id}: {result.error}")

    print_report(evaluate_config(results, _initial_guess_config(), "Candidate A: initial weight guess"))
    print_report(evaluate_config(results, AGGREGATION_V1, "Candidate B: locked as aggregation-v1"))

    print(
        "\nDecision: Candidate B (== the current app/aggregation/config.AGGREGATION_V1) is locked. "
        "Rationale recorded there and in PROJECT_STATE.md's Phase 2E-B section. This script was not "
        "run against the frozen holdout at any point during this decision."
    )


if __name__ == "__main__":
    main()
