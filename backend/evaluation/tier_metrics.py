"""
Final-decision ("scenario decision performance") metrics -- Phase 2E-B.

Measures the AGGREGATOR's tier/action decision against each case's
pre-registered `expected_risk_tier` label -- never called "fraud detection
accuracy" anywhere in this module or the report it feeds, per the task
brief's explicit instruction: this dataset has no real, validated
fraud-outcome ground truth, so no metric computed from it may claim to
measure fraud-detection performance. Every number here answers only "did
the aggregator's tier decision match what this project's own scenario
design expected," on a small, synthetic, hand-curated dataset.

`false_auto_approval_case_ids`: cases where the aggregator recommended
AUTO_APPROVE (LOW tier) but the scenario was designed to need at least
manual review -- the costlier-to-the-merchant failure direction.
`false_high_risk_case_ids`: cases where the aggregator recommended HOLD
(HIGH tier) but the scenario was designed to be legitimate/low-concern --
the costlier-to-the-customer failure direction (see task brief Section 4's
hard-negative framing). Both lists are always reported, even when empty,
and both are computed identically for development and frozen-holdout
results -- the frozen-holdout numbers are the ones that matter for judging
the LOCKED configuration; development numbers are what calibration looked
at while choosing weights (see calibrate_aggregation.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from evaluation.harness import CaseRunResult
from evaluation.schema import expectation_label, expectation_set

NOT_AVAILABLE = "NOT_AVAILABLE"

_TIERS = ("LOW", "MEDIUM", "HIGH")


@dataclass(frozen=True)
class TierMetrics:
    total_cases: int
    labeled_cases: int
    tier_match_rate: float | str
    tier_matches: int
    tier_mismatches: int
    mismatched_case_ids: list[str] = field(default_factory=list)
    confusion_matrix: dict[str, dict[str, int]] = field(default_factory=dict)
    tier_distribution: dict[str, int] = field(default_factory=dict)
    auto_approve_rate: float | str = NOT_AVAILABLE
    manual_review_or_hold_rate: float | str = NOT_AVAILABLE
    false_auto_approval_case_ids: list[str] = field(default_factory=list)
    false_high_risk_case_ids: list[str] = field(default_factory=list)
    average_potential_exposure_inr_by_tier: dict[str, float | str] = field(default_factory=dict)
    harness_error_case_ids: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "total_cases": self.total_cases,
            "labeled_cases": self.labeled_cases,
            "tier_match_rate": self.tier_match_rate,
            "tier_matches": self.tier_matches,
            "tier_mismatches": self.tier_mismatches,
            "mismatched_case_ids": self.mismatched_case_ids,
            "confusion_matrix": self.confusion_matrix,
            "tier_distribution": self.tier_distribution,
            "auto_approve_rate": self.auto_approve_rate,
            "manual_review_or_hold_rate": self.manual_review_or_hold_rate,
            "false_auto_approval_case_ids": self.false_auto_approval_case_ids,
            "false_high_risk_case_ids": self.false_high_risk_case_ids,
            "average_potential_exposure_inr_by_tier": self.average_potential_exposure_inr_by_tier,
            "harness_error_case_ids": self.harness_error_case_ids,
        }


def compute_tier_metrics(results: list[CaseRunResult]) -> TierMetrics:
    harness_errors = [r.case.case_id for r in results if r.error]
    scored = [r for r in results if not r.error and r.assessment is not None]
    total = len(results)

    tier_distribution = {t: 0 for t in _TIERS}
    exposure_by_tier: dict[str, list[float]] = {t: [] for t in _TIERS}
    confusion: dict[str, dict[str, int]] = {}
    matches = 0
    mismatched_ids: list[str] = []
    false_auto: list[str] = []
    false_high: list[str] = []
    labeled = 0

    for result in scored:
        tier = result.assessment.risk_tier.value
        tier_distribution[tier] = tier_distribution.get(tier, 0) + 1
        if result.assessment.potential_exposure_inr is not None:
            exposure_by_tier[tier].append(result.assessment.potential_exposure_inr)

        expected = result.case.expected_risk_tier
        if expected is None:
            continue
        labeled += 1
        label = expectation_label(expected)
        row = confusion.setdefault(label, {})
        row[tier] = row.get(tier, 0) + 1

        if tier in expectation_set(expected):
            matches += 1
        else:
            mismatched_ids.append(result.case.case_id)
            if tier == "LOW":
                false_auto.append(result.case.case_id)
            elif tier == "HIGH":
                false_high.append(result.case.case_id)

    tier_match_rate = round(matches / labeled, 4) if labeled else NOT_AVAILABLE
    auto_approve_rate = round(tier_distribution["LOW"] / total, 4) if total else NOT_AVAILABLE
    manual_or_hold_rate = (
        round((tier_distribution["MEDIUM"] + tier_distribution["HIGH"]) / total, 4) if total else NOT_AVAILABLE
    )
    avg_exposure = {
        tier: (round(sum(values) / len(values), 2) if values else NOT_AVAILABLE)
        for tier, values in exposure_by_tier.items()
    }

    return TierMetrics(
        total_cases=total,
        labeled_cases=labeled,
        tier_match_rate=tier_match_rate,
        tier_matches=matches,
        tier_mismatches=labeled - matches,
        mismatched_case_ids=mismatched_ids,
        confusion_matrix=confusion,
        tier_distribution=tier_distribution,
        auto_approve_rate=auto_approve_rate,
        manual_review_or_hold_rate=manual_or_hold_rate,
        false_auto_approval_case_ids=false_auto,
        false_high_risk_case_ids=false_high,
        average_potential_exposure_inr_by_tier=avg_exposure,
        harness_error_case_ids=harness_errors,
    )
