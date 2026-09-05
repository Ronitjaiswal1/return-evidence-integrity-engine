"""
Merchant-economics rollup -- Phase 2F.

Aggregates each case's `CaseRunResult.economics` (see `evaluation/harness.py`
and `app.economics.calculator`) into split-level totals for reporting only.

*** NEVER USED TO TUNE RISK THRESHOLDS OR AGGREGATION WEIGHTS. *** Risk
calibration (`evaluation/calibrate_aggregation.py`) reads only each case's
tier-match outcome; it does not import this module, and this module does
not import anything from `calibrate_aggregation.py` -- see
`tests/evaluation/test_economics_metrics.py::test_calibration_module_never_imports_economics`
for the same style of import-boundary check `test_calibration_process.py`
already applies to the frozen holdout.

Every total here is built from `app.economics`'s own DEMO ASSUMPTION
parameters (see that package's docstring) -- these are illustrative rollups
of an unvalidated economic model over a synthetic dataset, never a claim
about real merchant savings.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from evaluation.harness import CaseRunResult

NOT_AVAILABLE = "NOT_AVAILABLE"


@dataclass(frozen=True)
class EconomicsRollup:
    total_cases: int
    cases_with_claim_value: int
    total_claim_value_inr: float | str
    total_potential_exposure_inr: float | str
    total_estimated_avoidable_loss_inr: float | str
    total_estimated_review_cost_inr: float | str
    total_estimated_false_positive_cost_inr: float | str
    total_expected_net_savings_inr: float | str
    assumptions_version: str | None

    def as_dict(self) -> dict:
        return {
            "total_cases": self.total_cases,
            "cases_with_claim_value": self.cases_with_claim_value,
            "total_claim_value_inr": self.total_claim_value_inr,
            "total_potential_exposure_inr": self.total_potential_exposure_inr,
            "total_estimated_avoidable_loss_inr": self.total_estimated_avoidable_loss_inr,
            "total_estimated_review_cost_inr": self.total_estimated_review_cost_inr,
            "total_estimated_false_positive_cost_inr": self.total_estimated_false_positive_cost_inr,
            "total_expected_net_savings_inr": self.total_expected_net_savings_inr,
            "assumptions_version": self.assumptions_version,
        }


def compute_economics_rollup(results: list[CaseRunResult]) -> EconomicsRollup:
    scored = [r for r in results if not r.error and r.economics is not None]
    with_value = [r for r in scored if r.economics.claim_value_inr is not None]

    assumptions_version = with_value[0].economics.assumptions_version if with_value else None

    def _total(field_name: str) -> float | str:
        values = [getattr(r.economics, field_name) for r in with_value]
        values = [v for v in values if v is not None]
        return round(sum(values), 2) if values else NOT_AVAILABLE

    return EconomicsRollup(
        total_cases=len(results),
        cases_with_claim_value=len(with_value),
        total_claim_value_inr=_total("claim_value_inr"),
        total_potential_exposure_inr=_total("potential_exposure_inr"),
        total_estimated_avoidable_loss_inr=_total("estimated_avoidable_loss_inr"),
        total_estimated_review_cost_inr=_total("estimated_review_cost_inr"),
        total_estimated_false_positive_cost_inr=_total("estimated_false_positive_cost_inr"),
        total_expected_net_savings_inr=_total("expected_net_savings_inr"),
        assumptions_version=assumptions_version,
    )
