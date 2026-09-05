"""
Evaluation report builder -- Phase 2E-A, extended in Phase 2E-B.

Produces one machine-readable (`dict`, dumped as JSON) and one
human-readable (Markdown) report from a harness run over the development
and frozen-holdout splits. Every section is explicit about data provenance
(see `evaluation.schema.DataSource`) and every metric that cannot be
meaningfully computed is reported as the literal string "NOT_AVAILABLE" --
see `metrics.py`'s module docstring for why.

Phase 2E-B adds a "scenario decision performance" section per split (see
`tier_metrics.py`) measuring the AGGREGATOR's final tier/action decision --
deliberately never called "fraud detection accuracy" anywhere in this
module, per the task brief's explicit instruction, since no real
fraud-outcome ground truth exists for this project.

Phase 2F adds an illustrative "merchant economics" rollup per split (see
`economics_metrics.py`) -- total potential exposure, estimated avoidable
loss, review cost, and expected net savings across each split's scored
cases. Built entirely from `app.economics`'s own DEMO ASSUMPTION parameters
over a synthetic dataset; never a claim about real merchant savings, and
never used to tune any risk threshold (see `economics_metrics.py`'s own
docstring for the enforced import boundary).
"""
from __future__ import annotations

from datetime import datetime, timezone

from evaluation.dataset import DATASET_VERSION, DEVELOPMENT_CASES, FROZEN_HOLDOUT_CASES
from evaluation.economics_metrics import EconomicsRollup, compute_economics_rollup
from evaluation.harness import CaseRunResult
from evaluation.manifest import FREEZE_DATE, FROZEN_HOLDOUT_MANIFEST_SHA256, compute_manifest_hash, frozen_holdout_manifest
from evaluation.metrics import ALL_SIGNALS, SCORED_SIGNALS, NOT_AVAILABLE, SignalMetrics, compute_all_signal_metrics
from evaluation.schema import ScenarioLabel
from evaluation.tier_metrics import TierMetrics, compute_tier_metrics

METHODOLOGY_STATEMENT = (
    "All data in this report is DEMO/SYNTHETIC (see evaluation/schema.py's DataSource enum) -- "
    "deterministically generated, hand-curated evidence-integrity scenarios, not real merchant "
    "data and not real-world labeled return-fraud ground truth. No such dataset exists for this "
    "project (see ARCHITECTURE.md Section 11). Every metric below measures whether a SIGNAL's "
    "output matches this project's own documented, narrow claim for that signal on a CONTROLLED "
    "scenario -- e.g. whether the digital-evidence-integrity signal reports "
    "MANIPULATION_INDICATORS on a controlled splice fixture. No metric here measures, or may be "
    "cited as measuring, whether a customer committed return fraud. The frozen-holdout split "
    "(see evaluation/manifest.py) was never touched while any signal's thresholds were being "
    "chosen -- those thresholds were fixed in Phases 1 through 2D, before this evaluation "
    "protocol existed, using only hand-inspection of a handful of ad hoc fixtures documented in "
    "each phase's own PROJECT_STATE.md section; this phase's frozen holdout was authored "
    "afterward specifically so no future threshold change can be tuned against it."
)

LIMITATIONS_STATEMENT = [
    "No real-world return-fraud ground truth exists for this project; every case here is "
    "synthetic and 'true by construction' (we know what we built it to look like), never "
    "'true because it reflects real customer behavior.'",
    "26 hand-authored scenarios (16 development + 10 frozen holdout) is enough to sanity-check "
    "each signal's designed behavior on the cases it was built for, not enough for a "
    "statistically powered precision/recall estimate -- every ratio below should be read "
    "alongside its N, not in isolation.",
    "A signal's 'scenario match rate' or binary precision/recall measures agreement with THIS "
    "PROJECT'S OWN documented expected behavior, not agreement with any external or real-world "
    "label.",
    "The demo product catalog's flat-color, hard-edge reference images are a documented "
    "false-positive trigger for the digital-evidence-integrity signal (see RISK_REGISTER.md "
    "DEI-2) -- cases whose evidence is catalog-derived leave that signal unscored (labeled "
    "UNLABELED / not counted toward its coverage) rather than being forced into a metric the "
    "fixture type cannot fairly support. One case (DEV-015) deliberately keeps a real expectation "
    "on a similarly-affected fixture specifically to surface this as an observed finding -- see "
    "that case's mismatch in the digital_evidence_integrity confusion matrix below.",
    "This phase does not implement risk aggregation, an Evidence Integrity Score, or "
    "LOW/MEDIUM/HIGH tiering -- there is no combined-system metric to report, by design (see "
    "TODO.md Phase 2E-B).",
    "The false-positive claim-value figures below are illustrative only, built from an assumed "
    "`claim_value_inr` per case, not an observed or validated financial figure.",
    "The 'scenario decision performance' figures (Phase 2E-B) measure the risk aggregator's tier "
    "decision against this project's own pre-registered expected tier per scenario -- NOT fraud "
    "-detection accuracy. No real fraud-outcome dataset exists to validate against.",
    "aggregation-v1's weights and thresholds were selected using development scenarios only (see "
    "evaluation/calibrate_aggregation.py); the frozen holdout's scenario decision performance "
    "below is a one-time, post-lock measurement, never fed back into weight/threshold selection.",
    "The 'merchant economics' rollup (Phase 2F, economics-v1) is built entirely from DEMO "
    "ASSUMPTION parameters (see app/economics/config.py) -- manual review cost, false-positive "
    "cost, and per-tier avoidable-loss rates -- none calibrated against real merchant operations "
    "or real fraud-outcome data, none of which exists for this project. These totals describe "
    "'what this economic model implies about this synthetic dataset,' never a measured or "
    "predicted real-world saving; they are also never used to tune any risk threshold or weight "
    "(risk calibration and economic assumptions are kept fully separate -- see "
    "economics_metrics.py's own docstring).",
]


def _signal_metrics_to_dict(metrics: SignalMetrics) -> dict:
    return {
        "signal_name": metrics.signal_name,
        "total_cases": metrics.total_cases,
        "labeled_cases": metrics.labeled_cases,
        "scenario_match_rate": metrics.scenario_match_rate,
        "scenario_matches": metrics.scenario_matches,
        "scenario_mismatches": metrics.scenario_mismatches,
        "mismatched_case_ids": metrics.mismatched_case_ids,
        "confusion_matrix": metrics.confusion_matrix,
        "coverage": metrics.coverage,
        "insufficient_evidence_rate": metrics.insufficient_evidence_rate,
        "abstention_rate": metrics.abstention_rate,
        "error_rate": metrics.error_rate,
        "binary_flag_metrics": {
            "binary_labeled_cases": metrics.binary_labeled_cases,
            "true_positives": metrics.true_positives,
            "false_positives": metrics.false_positives,
            "true_negatives": metrics.true_negatives,
            "false_negatives": metrics.false_negatives,
            "precision": metrics.precision,
            "recall": metrics.recall,
            "false_positive_rate": metrics.false_positive_rate,
            "specificity": metrics.specificity,
            "false_positive_case_ids": metrics.false_positive_case_ids,
            "observed_false_positive_claim_value_inr": metrics.observed_false_positive_claim_value_inr,
        },
    }


def _tier_metrics_to_dict(metrics: TierMetrics) -> dict:
    return metrics.as_dict()


def _economics_rollup_to_dict(rollup: EconomicsRollup) -> dict:
    return rollup.as_dict()


def build_report(
    dev_results: list[CaseRunResult], holdout_results: list[CaseRunResult]
) -> dict:
    dev_metrics = compute_all_signal_metrics(dev_results)
    holdout_metrics = compute_all_signal_metrics(holdout_results)
    dev_tier_metrics = compute_tier_metrics(dev_results)
    holdout_tier_metrics = compute_tier_metrics(holdout_results)
    dev_economics_rollup = compute_economics_rollup(dev_results)
    holdout_economics_rollup = compute_economics_rollup(holdout_results)

    live_holdout_manifest = frozen_holdout_manifest()
    live_hash = compute_manifest_hash(live_holdout_manifest)
    freeze_intact = live_hash == FROZEN_HOLDOUT_MANIFEST_SHA256

    scenario_label_counts = {
        "development": _label_counts(DEVELOPMENT_CASES),
        "frozen_holdout": _label_counts(FROZEN_HOLDOUT_CASES),
    }

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "dataset_version": DATASET_VERSION,
            "development_case_count": len(DEVELOPMENT_CASES),
            "frozen_holdout_case_count": len(FROZEN_HOLDOUT_CASES),
            "scenario_label_counts": scenario_label_counts,
            "freeze_date": FREEZE_DATE,
            "frozen_holdout_manifest_sha256_recorded": FROZEN_HOLDOUT_MANIFEST_SHA256,
            "frozen_holdout_manifest_sha256_computed_now": live_hash,
            "frozen_holdout_integrity_intact": freeze_intact,
        },
        "methodology": METHODOLOGY_STATEMENT,
        "signals_evaluated": list(ALL_SIGNALS),
        "signals_with_binary_flag_metrics": list(SCORED_SIGNALS),
        "aggregation": _aggregation_config_summary(),
        "development": {
            "case_count": len(dev_results),
            "metrics": {name: _signal_metrics_to_dict(m) for name, m in dev_metrics.items()},
            "scenario_decision_performance": _tier_metrics_to_dict(dev_tier_metrics),
            "merchant_economics": _economics_rollup_to_dict(dev_economics_rollup),
            "harness_errors": [r.case.case_id for r in dev_results if r.error],
        },
        "frozen_holdout": {
            "case_count": len(holdout_results),
            "metrics": {name: _signal_metrics_to_dict(m) for name, m in holdout_metrics.items()},
            "scenario_decision_performance": _tier_metrics_to_dict(holdout_tier_metrics),
            "merchant_economics": _economics_rollup_to_dict(holdout_economics_rollup),
            "harness_errors": [r.case.case_id for r in holdout_results if r.error],
        },
        "limitations": LIMITATIONS_STATEMENT,
    }


def _aggregation_config_summary() -> dict:
    from app.aggregation.config import AGGREGATION_V1

    return {
        "version": AGGREGATION_V1.version,
        "low_tier_min_score": AGGREGATION_V1.low_tier_min_score,
        "medium_tier_min_score": AGGREGATION_V1.medium_tier_min_score,
        "min_coverage_for_low_tier": AGGREGATION_V1.min_coverage_for_low_tier,
        "signal_weights": {
            w.signal_name: {
                "base_weight": w.base_weight,
                "calibration_basis": w.calibration_basis.value,
            }
            for w in AGGREGATION_V1.signal_weights
        },
    }


def _label_counts(cases) -> dict[str, int]:
    counts: dict[str, int] = {label.value: 0 for label in ScenarioLabel}
    for case in cases:
        counts[case.scenario_label.value] += 1
    return counts


def _fmt(value) -> str:
    if value == NOT_AVAILABLE:
        return NOT_AVAILABLE
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def render_markdown(report: dict) -> str:
    lines: list[str] = []
    lines.append("# Return Evidence Integrity Engine -- Evaluation Report")
    lines.append("")
    lines.append(f"Generated: {report['generated_at_utc']}")
    lines.append(f"Dataset version: `{report['dataset']['dataset_version']}`")
    lines.append("")
    lines.append("## Methodology")
    lines.append("")
    lines.append(report["methodology"])
    lines.append("")
    lines.append("## Dataset")
    lines.append("")
    lines.append(f"- Development scenarios: {report['dataset']['development_case_count']}")
    lines.append(f"- Frozen holdout scenarios: {report['dataset']['frozen_holdout_case_count']}")
    lines.append(f"- Freeze date: {report['dataset']['freeze_date']}")
    lines.append(f"- Frozen holdout manifest SHA-256 (recorded): `{report['dataset']['frozen_holdout_manifest_sha256_recorded']}`")
    lines.append(f"- Frozen holdout manifest SHA-256 (computed now): `{report['dataset']['frozen_holdout_manifest_sha256_computed_now']}`")
    integrity = "INTACT" if report["dataset"]["frozen_holdout_integrity_intact"] else "*** MISMATCH -- HOLDOUT WAS MODIFIED ***"
    lines.append(f"- Frozen holdout integrity: **{integrity}**")
    lines.append("")
    lines.append("Scenario-label counts:")
    lines.append("")
    lines.append("| Scenario label | Development | Frozen holdout |")
    lines.append("|---|---|---|")
    for label, dev_count in report["dataset"]["scenario_label_counts"]["development"].items():
        hold_count = report["dataset"]["scenario_label_counts"]["frozen_holdout"][label]
        lines.append(f"| {label} | {dev_count} | {hold_count} |")
    lines.append("")

    agg = report["aggregation"]
    lines.append("## Risk aggregation configuration")
    lines.append("")
    lines.append(f"- Aggregation version: `{agg['version']}`")
    lines.append(
        f"- Tier thresholds: LOW >= {agg['low_tier_min_score']}, MEDIUM >= {agg['medium_tier_min_score']}, "
        f"else HIGH (score range 0-100, 100 = strongest evidence integrity)"
    )
    lines.append(f"- Minimum coverage for a LOW tier: {agg['min_coverage_for_low_tier']}")
    lines.append("- Signal weights:")
    for signal_name, w in agg["signal_weights"].items():
        lines.append(f"  - `{signal_name}`: {w['base_weight']} ({w['calibration_basis']})")
    lines.append("")

    for split_key, split_title in (("development", "Development split"), ("frozen_holdout", "Frozen holdout split")):
        split = report[split_key]
        lines.append(f"## {split_title} results ({split['case_count']} cases)")
        lines.append("")
        if split["harness_errors"]:
            lines.append(f"**Harness errors on:** {', '.join(split['harness_errors'])}")
            lines.append("")

        tm = split["scenario_decision_performance"]
        lines.append("### Scenario decision performance (aggregator tier, NOT fraud-detection accuracy)")
        lines.append("")
        lines.append(
            f"- Tier scenario match rate: {_fmt(tm['tier_match_rate'])} ({tm['tier_matches']}/{tm['labeled_cases']})"
        )
        if tm["mismatched_case_ids"]:
            lines.append(f"  - Mismatched cases: {', '.join(tm['mismatched_case_ids'])}")
        lines.append(f"- Tier distribution: {tm['tier_distribution']}")
        lines.append(f"- Auto-approve rate (LOW tier): {_fmt(tm['auto_approve_rate'])}")
        lines.append(f"- Manual-review-or-hold rate (MEDIUM+HIGH tier): {_fmt(tm['manual_review_or_hold_rate'])}")
        lines.append(
            f"- False-auto-approval cases (LOW tier assigned, scenario expected review/hold): "
            f"{', '.join(tm['false_auto_approval_case_ids']) or 'none'}"
        )
        lines.append(
            f"- False-high-risk cases (HIGH tier assigned, scenario expected to stay clear of HIGH): "
            f"{', '.join(tm['false_high_risk_case_ids']) or 'none'}"
        )
        lines.append("- Average potential exposure (INR) by tier (illustrative, assumption-based):")
        for tier, value in tm["average_potential_exposure_inr_by_tier"].items():
            lines.append(f"  - {tier}: {_fmt(value)}")
        lines.append("")
        lines.append("Tier confusion matrix (expected label -> actual tier counts):")
        lines.append("")
        if tm["confusion_matrix"]:
            for expected_label, row in sorted(tm["confusion_matrix"].items()):
                row_str = ", ".join(f"{tier}={count}" for tier, count in sorted(row.items()))
                lines.append(f"- `{expected_label}` -> {row_str}")
        else:
            lines.append("- (no labeled cases in this split)")
        lines.append("")

        econ = split["merchant_economics"]
        lines.append("### Merchant economics rollup (Phase 2F, DEMO ASSUMPTION parameters -- not validated)")
        lines.append("")
        lines.append(f"- Cases with a recorded claim value: {econ['cases_with_claim_value']}/{econ['total_cases']}")
        lines.append(f"- Total claim value (INR): {_fmt(econ['total_claim_value_inr'])}")
        lines.append(f"- Total potential exposure (INR): {_fmt(econ['total_potential_exposure_inr'])}")
        lines.append(f"- Total estimated avoidable loss (INR): {_fmt(econ['total_estimated_avoidable_loss_inr'])}")
        lines.append(f"- Total estimated review cost (INR): {_fmt(econ['total_estimated_review_cost_inr'])}")
        lines.append(
            f"- Total estimated false-positive cost (INR): {_fmt(econ['total_estimated_false_positive_cost_inr'])}"
        )
        lines.append(f"- Total expected net savings (INR): {_fmt(econ['total_expected_net_savings_inr'])}")
        lines.append(f"- Assumptions version: `{econ['assumptions_version']}`")
        lines.append("")

        for signal_name, m in split["metrics"].items():
            lines.append(f"### `{signal_name}`")
            lines.append("")
            lines.append(
                f"- Coverage (cases with a documented expectation for this signal): "
                f"{_fmt(m['coverage'])} ({m['labeled_cases']}/{m['total_cases']})"
            )
            lines.append(
                f"- Scenario match rate (actual status within documented expectation): "
                f"{_fmt(m['scenario_match_rate'])} ({m['scenario_matches']}/{m['labeled_cases']})"
            )
            if m["mismatched_case_ids"]:
                lines.append(f"  - Mismatched cases: {', '.join(m['mismatched_case_ids'])}")
            lines.append(f"- Insufficient-evidence rate: {_fmt(m['insufficient_evidence_rate'])}")
            lines.append(f"- Abstention rate (deliberate ask-a-human status): {_fmt(m['abstention_rate'])}")
            lines.append(f"- Error rate: {_fmt(m['error_rate'])}")
            bf = m["binary_flag_metrics"]
            if signal_name in report["signals_with_binary_flag_metrics"]:
                lines.append(
                    f"- Binary flag metrics (from {bf['binary_labeled_cases']} unambiguously-labeled cases): "
                    f"precision={_fmt(bf['precision'])}, recall={_fmt(bf['recall'])}, "
                    f"false_positive_rate={_fmt(bf['false_positive_rate'])}, specificity={_fmt(bf['specificity'])}"
                )
                lines.append(
                    f"  - Confusion counts: TP={bf['true_positives']}, FP={bf['false_positives']}, "
                    f"TN={bf['true_negatives']}, FN={bf['false_negatives']}"
                )
                if bf["false_positive_case_ids"]:
                    lines.append(f"  - False-positive cases: {', '.join(bf['false_positive_case_ids'])}")
                    lines.append(
                        f"  - Observed false-positive claim value at risk (illustrative, ASSUMPTION-based, "
                        f"not a validated cost model): INR {_fmt(bf['observed_false_positive_claim_value_inr'])}"
                    )
            lines.append("")
            lines.append("Confusion matrix (expected label -> actual status counts):")
            lines.append("")
            if m["confusion_matrix"]:
                for expected_label, row in sorted(m["confusion_matrix"].items()):
                    row_str = ", ".join(f"{status}={count}" for status, count in sorted(row.items()))
                    lines.append(f"- `{expected_label}` -> {row_str}")
            else:
                lines.append("- (no labeled cases for this signal in this split)")
            lines.append("")

    lines.append("## Limitations")
    lines.append("")
    for item in report["limitations"]:
        lines.append(f"- {item}")
    lines.append("")

    return "\n".join(lines)
