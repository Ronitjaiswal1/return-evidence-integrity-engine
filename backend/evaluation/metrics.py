"""
Per-signal metrics -- Phase 2E-A.

CRITICAL FRAMING, per the task brief: a metric computed here measures
whether a SIGNAL's output matches this project's own documented, narrow
claim for that signal on a CONTROLLED, SYNTHETIC scenario -- e.g. "did the
digital-evidence-integrity signal report MANIPULATION_INDICATORS on a
controlled splice fixture." It never measures, and must never be reported
as measuring, "did the system detect return fraud." No metric in this
module is computed against real-world fraud outcomes, because no such data
exists for this project (see ARCHITECTURE.md Section 11).

Two complementary kinds of metric, per signal:

1. Scenario match rate: does the signal's actual status fall within the
   case's documented `expected_*_condition` (a single status, or a tuple of
   statuses the design itself treats as equally correct)? This is the
   "hand-authored scenario test suite" concept from ARCHITECTURE.md Section
   11 -- "does the pipeline do what we built it to do," explicitly not "does
   it generalize to real-world fraud."
2. Binary flag precision/recall/false-positive-rate/specificity: computed
   ONLY from cases whose expected condition is a single, unambiguous status
   that this module's SIGNAL_FLAG_RULES classifies as either a "flag" or a
   "no-flag" outcome for that signal (see below). Cases whose signal output
   is itself an abstention (e.g. SKU_REVIEW, CLAIM_REVIEW,
   INTEGRITY_REVIEW) are excluded from the binary counts and reported
   separately as an "abstention rate" -- collapsing a deliberate,
   documented "ask a human" state into either bucket would misrepresent
   what that state means.

If a metric's denominator is zero (no labeled cases exist for it in a given
split), the result is the literal string "NOT_AVAILABLE" -- never a
fabricated 0.0 or 1.0. This is a hard requirement from the task brief, not
a style preference.
"""
from __future__ import annotations

from dataclasses import dataclass

from evaluation.harness import CaseRunResult
from evaluation.schema import expectation_label, expectation_set

NOT_AVAILABLE = "NOT_AVAILABLE"

# Which actual statuses count as a "flag" (a concern requiring review) vs a
# "no-flag" (clean) vs an "abstain" (deliberate ask-a-human state) vs
# "insufficient" (could not be evaluated at all), per signal. This is the
# ONE place that binary framing is defined, so it is documented once and
# consistently, not reinvented per metric.
SIGNAL_FLAG_RULES: dict[str, dict[str, frozenset[str]]] = {
    "evidence_reuse": {
        "flag": frozenset({"POSSIBLE_REUSE", "HIGH_SIMILARITY_REUSE"}),
        "no_flag": frozenset({"NO_PRIOR_MATCH"}),
        "abstain": frozenset(),
        "insufficient": frozenset(),
    },
    "sku_consistency": {
        "flag": frozenset({"SKU_MISMATCH"}),
        "no_flag": frozenset({"SKU_MATCH"}),
        "abstain": frozenset({"SKU_REVIEW"}),
        "insufficient": frozenset({"INSUFFICIENT_EVIDENCE"}),
    },
    "claim_evidence_consistency": {
        "flag": frozenset({"CLAIM_EVIDENCE_MISMATCH"}),
        "no_flag": frozenset({"CLAIM_CONSISTENT"}),
        "abstain": frozenset({"CLAIM_REVIEW"}),
        "insufficient": frozenset({"INSUFFICIENT_EVIDENCE"}),
    },
    "digital_evidence_integrity": {
        "flag": frozenset({"MANIPULATION_INDICATORS"}),
        "no_flag": frozenset({"NO_INTEGRITY_CONCERN"}),
        "abstain": frozenset({"INTEGRITY_REVIEW"}),
        "insufficient": frozenset({"INSUFFICIENT_EVIDENCE"}),
    },
    # baseline_evidence_quality has no "flag" semantic (it is a usability
    # score, not a risk signal) -- deliberately absent from this table.
    # metrics computed for it are limited to coverage/insufficient-rate.
}

SCORED_SIGNALS: tuple[str, ...] = (
    "evidence_reuse",
    "sku_consistency",
    "claim_evidence_consistency",
    "digital_evidence_integrity",
)

ALL_SIGNALS: tuple[str, ...] = ("baseline_evidence_quality", *SCORED_SIGNALS)

_EXPECTATION_FIELD_BY_SIGNAL = {
    "baseline_evidence_quality": "expected_baseline_condition",
    "evidence_reuse": "expected_reuse_condition",
    "sku_consistency": "expected_sku_condition",
    "claim_evidence_consistency": "expected_claim_consistency_condition",
    "digital_evidence_integrity": "expected_integrity_condition",
}


@dataclass(frozen=True)
class ScenarioOutcome:
    case_id: str
    scenario_label: str
    expected_label: str
    actual_status: str | None
    matched: bool | None  # None when unlabeled (no expectation set for this signal)


@dataclass(frozen=True)
class SignalMetrics:
    signal_name: str
    total_cases: int
    labeled_cases: int
    scenario_match_rate: float | str
    scenario_matches: int
    scenario_mismatches: int
    confusion_matrix: dict[str, dict[str, int]]
    coverage: float
    insufficient_evidence_rate: float
    abstention_rate: float
    error_rate: float
    precision: float | str
    recall: float | str
    false_positive_rate: float | str
    specificity: float | str
    true_positives: int
    false_positives: int
    true_negatives: int
    false_negatives: int
    binary_labeled_cases: int
    mismatched_case_ids: list[str]
    false_positive_case_ids: list[str]
    observed_false_positive_claim_value_inr: float | str


def _expected_for(case, signal_name: str):
    return getattr(case, _EXPECTATION_FIELD_BY_SIGNAL[signal_name])


def _actual_status_for(result: CaseRunResult, signal_name: str) -> str | None:
    entry = result.signals.get(signal_name)
    if entry is None:
        return None
    return entry["signal_status"]


def scenario_outcomes(results: list[CaseRunResult], signal_name: str) -> list[ScenarioOutcome]:
    outcomes = []
    for result in results:
        expected = _expected_for(result.case, signal_name)
        actual = _actual_status_for(result, signal_name)
        expected_lbl = expectation_label(expected)
        if expected is None:
            outcomes.append(
                ScenarioOutcome(result.case.case_id, result.case.scenario_label.value, expected_lbl, actual, None)
            )
            continue
        matched = actual in expectation_set(expected) if actual is not None else False
        outcomes.append(
            ScenarioOutcome(result.case.case_id, result.case.scenario_label.value, expected_lbl, actual, matched)
        )
    return outcomes


def _ratio(numerator: int, denominator: int) -> float | str:
    if denominator == 0:
        return NOT_AVAILABLE
    return round(numerator / denominator, 4)


def compute_signal_metrics(results: list[CaseRunResult], signal_name: str) -> SignalMetrics:
    outcomes = scenario_outcomes(results, signal_name)
    total = len(outcomes)
    labeled = [o for o in outcomes if o.matched is not None]
    matches = sum(1 for o in labeled if o.matched)
    mismatches = len(labeled) - matches
    mismatched_ids = [o.case_id for o in labeled if not o.matched]

    confusion: dict[str, dict[str, int]] = {}
    for o in outcomes:
        if o.matched is None:
            continue
        row = confusion.setdefault(o.expected_label, {})
        actual_key = o.actual_status or "NONE"
        row[actual_key] = row.get(actual_key, 0) + 1

    rules = SIGNAL_FLAG_RULES.get(signal_name)
    insufficient_count = 0
    abstain_count = 0
    error_count = 0
    if rules is not None:
        for o in outcomes:
            if o.actual_status in rules["insufficient"]:
                insufficient_count += 1
            elif o.actual_status in rules["abstain"]:
                abstain_count += 1
            elif o.actual_status == "ERROR":
                error_count += 1
    else:
        insufficient_count = sum(1 for o in outcomes if o.actual_status == "INSUFFICIENT_EVIDENCE")
        error_count = sum(1 for o in outcomes if o.actual_status == "ERROR")

    tp = fp = tn = fn = 0
    binary_labeled = 0
    fp_case_ids: list[str] = []
    if rules is not None:
        for o, result in zip(outcomes, results):
            expected = _expected_for(result.case, signal_name)
            if not isinstance(expected, str):
                continue  # only single, unambiguous expectations enter the binary calc
            if expected in rules["flag"]:
                should_flag = True
            elif expected in rules["no_flag"]:
                should_flag = False
            else:
                continue  # expected condition itself names an abstain/insufficient status -- not a binary label
            binary_labeled += 1
            actual_is_flag = o.actual_status in rules["flag"]
            if should_flag and actual_is_flag:
                tp += 1
            elif should_flag and not actual_is_flag:
                fn += 1
            elif not should_flag and actual_is_flag:
                fp += 1
                fp_case_ids.append(o.case_id)
            else:
                tn += 1

    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    fpr = _ratio(fp, fp + tn)
    specificity = _ratio(tn, tn + fp)

    fp_claim_values = [
        result.case.claim_value_inr
        for result in results
        if result.case.case_id in fp_case_ids and result.case.claim_value_inr is not None
    ]
    observed_fp_value: float | str = round(sum(fp_claim_values), 2) if fp_claim_values else (
        0.0 if fp_case_ids == [] else NOT_AVAILABLE
    )

    return SignalMetrics(
        signal_name=signal_name,
        total_cases=total,
        labeled_cases=len(labeled),
        scenario_match_rate=_ratio(matches, len(labeled)),
        scenario_matches=matches,
        scenario_mismatches=mismatches,
        confusion_matrix=confusion,
        coverage=_ratio(len(labeled), total),
        insufficient_evidence_rate=_ratio(insufficient_count, total),
        abstention_rate=_ratio(abstain_count, total),
        error_rate=_ratio(error_count, total),
        precision=precision,
        recall=recall,
        false_positive_rate=fpr,
        specificity=specificity,
        true_positives=tp,
        false_positives=fp,
        true_negatives=tn,
        false_negatives=fn,
        binary_labeled_cases=binary_labeled,
        mismatched_case_ids=mismatched_ids,
        false_positive_case_ids=fp_case_ids,
        observed_false_positive_claim_value_inr=observed_fp_value,
    )


def compute_all_signal_metrics(results: list[CaseRunResult]) -> dict[str, SignalMetrics]:
    return {signal_name: compute_signal_metrics(results, signal_name) for signal_name in ALL_SIGNALS}
