"""
Aggregation configuration -- Phase 2E-B.

Every weight and threshold below is recorded with (a) its value, (b) a
plain-language rationale, and (c) whether it is an ENGINEERING_ASSUMPTION or
was DEVELOPMENT_CALIBRATED (sanity-checked -- never statistically fit --
against `evaluation.dataset.DEVELOPMENT_CASES` only; see
`backend/evaluation/calibrate_aggregation.py`). No value here has ever been
selected, adjusted, or even inspected against the frozen holdout split --
see RISK_REGISTER.md's "Risk Aggregation" section and
`backend/evaluation/calibrate_aggregation.py`'s own docstring for the
procedural guardrail this project uses to keep that true.

This is a plain, inspectable weighted-average formula, not a learned model
-- see the package `__init__.py` docstring for why.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass


class CalibrationBasis(str, enum.Enum):
    ENGINEERING_ASSUMPTION = "ENGINEERING_ASSUMPTION"
    DEVELOPMENT_CALIBRATED = "DEVELOPMENT_CALIBRATED"


@dataclass(frozen=True)
class SignalWeight:
    signal_name: str
    # This signal's relative importance in the aggregate, before any
    # per-case confidence adjustment. All five weights sum to 1.0 so the
    # score has a stable, documented full-information meaning; the actual
    # formula renormalizes over whatever subset of signals is available in
    # any given case (see aggregator.py), so a missing signal never
    # silently shrinks the achievable score range.
    base_weight: float
    rationale: str
    calibration_basis: CalibrationBasis


@dataclass(frozen=True)
class AggregationConfig:
    version: str

    signal_weights: tuple[SignalWeight, ...]

    # Two-threshold mapping of the 0-100 evidence_integrity_score to a tier.
    # Convention (fixed, used everywhere): 100 = strong evidence integrity,
    # 0 = serious integrity concerns.
    low_tier_min_score: float
    medium_tier_min_score: float
    low_medium_threshold_rationale: str
    medium_high_threshold_rationale: str
    threshold_calibration_basis: CalibrationBasis

    # Coverage floor (item 3/5 in the task brief): the fraction of total
    # possible signal weight that must have been usable (AVAILABLE, not
    # insufficient/error/missing) before the aggregator will trust the raw
    # score enough to award a LOW tier / AUTO_APPROVE. Below this floor, the
    # claim is conservatively routed to at least MEDIUM regardless of how
    # clean the few available signals looked -- "we don't know" must never
    # collapse into an implicit "it's fine" (see ARCHITECTURE.md Section 4's
    # design principle, carried into this phase unchanged).
    min_coverage_for_low_tier: float
    coverage_floor_rationale: str
    coverage_floor_calibration_basis: CalibrationBasis

    # The score reported when NO signal produced any usable information at
    # all (coverage == 0) -- a fixed midpoint, not a guess in either
    # direction. NOTE (found during Phase 2G red-teaming, deliberately left
    # as-is rather than adjusted to "improve" the outcome): the coverage
    # floor above only ever promotes a raw LOW tier up to MEDIUM: it does
    # NOT apply here, because 50 already falls below medium_tier_min_score
    # (55) under aggregation-v1's locked thresholds, so a true
    # zero-coverage case resolves to HIGH / HOLD_REQUEST_ADDITIONAL_EVIDENCE,
    # not MEDIUM. This is arguably the correct conservative outcome for
    # "we could verify literally nothing about this evidence" (the action's
    # own meaning -- ask for more/better evidence -- fits that case), but it
    # is documented here explicitly so it is never mistaken for the
    # "guaranteed at least MEDIUM" guarantee that DOES hold for every
    # partial-coverage case (see min_coverage_for_low_tier above). See
    # tests/redteam/test_aggregator_redteam.py's Case C tests for both the
    # partial-coverage (promoted from LOW) and true-zero-coverage (already
    # HIGH) behaviors, verified separately.
    zero_coverage_score: int

    def weight_by_signal(self) -> dict[str, SignalWeight]:
        return {w.signal_name: w for w in self.signal_weights}


# --- The locked, current configuration ------------------------------------
#
# Every weight below reflects this project's own documented understanding of
# each signal's reliability (see each signal's own module docstring and
# RISK_REGISTER.md), sanity-checked by running
# `python -m evaluation.calibrate_aggregation` against the 16 development
# scenarios. Two candidate weight sets were tried and printed by that
# script (see its own recorded output in PROJECT_STATE.md's Phase 2E-B
# section):
#   Candidate A (baseline=0.10, reuse=0.25, sku=0.25, claim_consistency=0.20,
#   digital_integrity=0.20) scored 13/14 labeled development cases within
#   their pre-registered expected tier -- the one miss was a CLEAN_LEGITIMATE
#   case (correct SKU, no reuse, legible evidence) landing MEDIUM instead of
#   LOW, because its evidence was a demo-catalog reference image, which
#   digital_evidence_integrity is confirmed (RISK_REGISTER.md DEI-2) to
#   falsely flag as MANIPULATION_INDICATORS at a 0.20 weight, enough to pull
#   an otherwise-clean case out of LOW.
#   Candidate B (below: digital_integrity lowered to 0.10, the freed weight
#   moved to evidence_reuse and sku_consistency at 0.30 each) scored 14/14.
# Candidate B is locked as aggregation-v1. This is qualitative, documented
# sanity-checking against a known, already-documented signal limitation --
# NOT a statistically fit model -- see CalibrationBasis.DEVELOPMENT_CALIBRATED's
# definition above.
AGGREGATION_V1 = AggregationConfig(
    version="aggregation-v1",
    signal_weights=(
        SignalWeight(
            signal_name="baseline_evidence_quality",
            base_weight=0.10,
            rationale=(
                "A usability/quality check, not a risk signal in itself -- poor sharpness or "
                "resolution does not indicate a problem with the claim, only that verification is "
                "harder. Kept as the smallest weight so it can never dominate the score; its main "
                "practical effect is contributing to the coverage floor when evidence is illegible."
            ),
            calibration_basis=CalibrationBasis.ENGINEERING_ASSUMPTION,
        ),
        SignalWeight(
            signal_name="evidence_reuse",
            base_weight=0.30,
            rationale=(
                "A concrete, well-defined comparison (perceptual-hash similarity against prior "
                "evidence) with a graded, real similarity value behind every status. Raised from an "
                "initial 0.25 to 0.30 during development calibration, absorbing weight moved away "
                "from digital_evidence_integrity (see that signal's entry below) -- evidence_reuse "
                "and sku_consistency are this phase's two most information-dense, best-defined "
                "signals, so the freed weight was moved to them rather than left unassigned."
            ),
            calibration_basis=CalibrationBasis.DEVELOPMENT_CALIBRATED,
        ),
        SignalWeight(
            signal_name="sku_consistency",
            base_weight=0.30,
            rationale=(
                "Also a concrete, graded comparison (visual similarity to the claimed product) -- "
                "weighted equally with evidence_reuse as the other primary, well-defined signal. "
                "Raised from an initial 0.25 to 0.30 for the same development-calibration reason as "
                "evidence_reuse above."
            ),
            calibration_basis=CalibrationBasis.DEVELOPMENT_CALIBRATED,
        ),
        SignalWeight(
            signal_name="claim_evidence_consistency",
            base_weight=0.20,
            rationale=(
                "Deliberately kept below evidence_reuse/sku_consistency: for WRONG_PRODUCT/"
                "INCORRECT_ITEM claims this signal's result is DERIVED from sku_consistency's own "
                "output (see app.signals.claim_evidence_consistency), so giving it full independent "
                "weight would double-count the same underlying comparison for those categories -- "
                "see RISK_REGISTER.md's signal-correlation entry. For every other category this "
                "signal's Layer-1 baseline mostly abstains (CLAIM_REVIEW/INSUFFICIENT_EVIDENCE) by "
                "honest design, so it rarely drives the score on its own regardless of weight."
            ),
            calibration_basis=CalibrationBasis.ENGINEERING_ASSUMPTION,
        ),
        SignalWeight(
            signal_name="digital_evidence_integrity",
            base_weight=0.10,
            rationale=(
                "Lowered from an initial 0.20 to 0.10 during development calibration after "
                "Candidate A's run showed this signal's documented false-positive mode on "
                "flat-color/hard-edge synthetic images (RISK_REGISTER.md DEI-2) was enough, at 0.20, "
                "to pull an otherwise-clean development scenario (correct SKU, no reuse, legible "
                "evidence) out of the LOW tier -- see the module-level comment above for the exact "
                "before/after scores. Kept as the smallest signal weight alongside "
                "baseline_evidence_quality specifically so this known failure mode cannot, by "
                "itself, push a claim to HIGH -- verified in test_aggregator.py's conflicting-signal "
                "tests."
            ),
            calibration_basis=CalibrationBasis.DEVELOPMENT_CALIBRATED,
        ),
    ),
    low_tier_min_score=80.0,
    medium_tier_min_score=55.0,
    low_medium_threshold_rationale=(
        "The task brief's own suggested starting point (80) was kept for the LOW boundary after "
        "confirming, under the final (Candidate B) weights, that every CLEAN_LEGITIMATE development "
        "case scores at or above it (82-89) and every HARD_NEGATIVE case expected to stay out of "
        "HIGH does too -- the single weakest such case (DEV-014, a visually-confusable-product "
        "SKU_REVIEW with no other concern) scored exactly 80, landing LOW right at the boundary "
        "rather than being pushed into MEDIUM by an overly strict cutoff."
    ),
    medium_high_threshold_rationale=(
        "Kept at the brief's suggested 55 rather than 50 after development calibration showed a "
        "genuine multi-signal-concern scenario (DEV-006: a WRONG_ITEM claim where BOTH "
        "sku_consistency and claim_evidence_consistency independently flagged a mismatch on the "
        "same evidence) scored 54 under the final weights -- just below 55, landing HIGH. A 50 "
        "boundary would have placed that same two-signal-concern case in MEDIUM instead, which "
        "under-weights a case with two independently-agreeing concerns relative to the brief's own "
        "Section 9 guidance that such cases 'may justify a substantially lower integrity score.' "
        "This is a development-set observation, not a statistically fit value -- see "
        "calibrate_aggregation.py's recorded run for the exact scores that motivated it."
    ),
    threshold_calibration_basis=CalibrationBasis.DEVELOPMENT_CALIBRATED,
    min_coverage_for_low_tier=0.5,
    coverage_floor_rationale=(
        "If less than half of the total possible signal weight produced usable information (e.g. "
        "most signals returned INSUFFICIENT_EVIDENCE), the few remaining clean signals cannot be "
        "trusted to represent the whole picture -- the claim is routed to at least MEDIUM "
        "(MANUAL_REVIEW) regardless of how high the raw weighted score computed. 0.5 is a round, "
        "conservative engineering choice: it requires at least half the total signal weight (in "
        "practice, at least two of the three highest-weighted signals, or a broader mix) to have "
        "produced a real reading before the system will recommend AUTO_APPROVE."
    ),
    coverage_floor_calibration_basis=CalibrationBasis.ENGINEERING_ASSUMPTION,
    zero_coverage_score=50,
)
