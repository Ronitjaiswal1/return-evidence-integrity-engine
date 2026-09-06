"""
Phase 2G red-team: the five named aggregator combination cases from the task
brief, run against the real, locked `aggregation-v1` config (no thresholds
or weights changed to make these pass -- see app/aggregation/config.py).
Each assertion checks the qualitative property the task brief asks for, the
same style already used in test_aggregator.py's conflicting-signal tests,
rather than pinning an exact score (the exact score is already covered by
test_aggregator.py and is not this file's job to re-assert).
"""
from __future__ import annotations

from app.aggregation.aggregator import compute_risk_assessment
from app.aggregation.normalization import SignalOutput
from app.aggregation.schema import RecommendedAction, RiskTier

_TS = "2026-01-01T00:00:00+00:00"


def _assess(outputs, claim_value=3000.0):
    return compute_risk_assessment("claim-1", "evidence-1", outputs, claim_value, _TS)


# --- Case A: one isolated strong-weight concern amid otherwise-clean signals


CASE_A = [
    SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.9),
    SignalOutput("evidence_reuse", "HIGH_SIMILARITY_REUSE", 1.0),
    SignalOutput("sku_consistency", "SKU_MATCH", 0.97),
    SignalOutput("claim_evidence_consistency", "CLAIM_CONSISTENT", 0.97),
    SignalOutput("digital_evidence_integrity", "NO_INTEGRITY_CONCERN", 0.0),
]


def test_case_a_isolated_reuse_concern_does_not_force_high_tier():
    """Reuse HIGH + everything else clean must not overreact into HIGH --
    one signal, even a heavily-weighted one, is not the whole picture."""
    result = _assess(CASE_A)
    assert result.risk_tier != RiskTier.HIGH


# --- Case B: multiple independently-concerning signals ----------------------


CASE_B = [
    SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.9),
    SignalOutput("evidence_reuse", "HIGH_SIMILARITY_REUSE", 1.0),
    SignalOutput("sku_consistency", "SKU_MISMATCH", 0.2),
    SignalOutput("claim_evidence_consistency", "CLAIM_EVIDENCE_MISMATCH", 0.2),
    SignalOutput("digital_evidence_integrity", "INTEGRITY_REVIEW", 0.4),
]


def test_case_b_multiple_concerns_yield_strong_verification_recommendation():
    """Reuse HIGH + SKU mismatch + claim mismatch + integrity review must
    receive an appropriately strong recommendation -- never AUTO_APPROVE."""
    result = _assess(CASE_B)
    assert result.recommended_action != RecommendedAction.AUTO_APPROVE
    assert result.risk_tier == RiskTier.HIGH


# --- Case C: most signals insufficient ---------------------------------------


CASE_C_MOSTLY_INSUFFICIENT = [
    SignalOutput("baseline_evidence_quality", "INSUFFICIENT_EVIDENCE", None),
    SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None),
    SignalOutput("sku_consistency", "INSUFFICIENT_EVIDENCE", None),
    SignalOutput("claim_evidence_consistency", "INSUFFICIENT_EVIDENCE", None),
    SignalOutput("digital_evidence_integrity", "INSUFFICIENT_EVIDENCE", None),
]


def test_case_c_mostly_insufficient_evidence_does_not_become_automatic_high():
    """Missing information must never be silently converted into HIGH risk
    -- the system's honest response to 'we don't know' is caution (at most
    MEDIUM via the coverage floor), never a fabricated HIGH."""
    result = _assess(CASE_C_MOSTLY_INSUFFICIENT)
    assert result.risk_tier != RiskTier.HIGH
    assert result.recommended_action != RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE


def test_case_c_true_zero_coverage_never_becomes_auto_approve():
    """RED-TEAM FINDING (see RISK_REGISTER.md AGG-5, documented rather than
    hidden or 'fixed' by changing thresholds): when literally EVERY signal
    is unavailable (true zero coverage, not just 'mostly'), the aggregator
    resolves to HIGH / HOLD_REQUEST_ADDITIONAL_EVIDENCE, not MEDIUM -- the
    coverage floor only promotes a raw LOW tier to MEDIUM, and it never
    computes LOW here (zero_coverage_score=50 already falls below
    medium_tier_min_score=55). This is arguably the correct conservative
    behavior for 'we could verify nothing at all' (the action itself means
    'ask for more evidence', not 'deny'), but the load-bearing guarantee
    this test actually verifies -- and the only one this scenario needs --
    is that it can NEVER become AUTO_APPROVE."""
    all_insufficient = [
        SignalOutput("baseline_evidence_quality", "INSUFFICIENT_EVIDENCE", None),
        SignalOutput("evidence_reuse", "ERROR", None),
        SignalOutput("sku_consistency", "INSUFFICIENT_EVIDENCE", None),
        SignalOutput("claim_evidence_consistency", "INSUFFICIENT_EVIDENCE", None),
        SignalOutput("digital_evidence_integrity", "INSUFFICIENT_EVIDENCE", None),
    ]
    result = _assess(all_insufficient)
    assert result.coverage == 0.0
    assert result.evidence_integrity_score == 50  # AGGREGATION_V1.zero_coverage_score
    assert result.risk_tier == RiskTier.HIGH  # documented, verified actual behavior -- see AGG-5
    assert result.recommended_action != RecommendedAction.AUTO_APPROVE


# --- Case D: strong evidence + one weak metadata-only anomaly ---------------


CASE_D_STRONG_PLUS_WEAK_METADATA = [
    SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.95),
    SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None),
    SignalOutput("sku_consistency", "SKU_MATCH", 0.98),
    SignalOutput("claim_evidence_consistency", "CLAIM_CONSISTENT", 0.98),
    # A weak INTEGRITY_REVIEW (just above the review threshold, nowhere near
    # MANIPULATION_INDICATORS) -- representing a single weak metadata-style
    # anomaly, not a strong manipulation finding.
    SignalOutput("digital_evidence_integrity", "INTEGRITY_REVIEW", 0.31),
]


def test_case_d_weak_metadata_anomaly_does_not_dominate_strong_evidence():
    """Four strong, clean signals plus one weak digital-integrity review
    must not be dragged down to HIGH by that one weak, low-weight signal."""
    result = _assess(CASE_D_STRONG_PLUS_WEAK_METADATA)
    assert result.risk_tier != RiskTier.HIGH
    baseline = _assess(
        [
            SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.95),
            SignalOutput("evidence_reuse", "NO_PRIOR_MATCH", None),
            SignalOutput("sku_consistency", "SKU_MATCH", 0.98),
            SignalOutput("claim_evidence_consistency", "CLAIM_CONSISTENT", 0.98),
            SignalOutput("digital_evidence_integrity", "NO_INTEGRITY_CONCERN", 0.0),
        ]
    )
    # The weak anomaly may still lower the score somewhat (it is real
    # information), but must not swing the outcome as far as a genuine
    # multi-signal concern would.
    assert result.evidence_integrity_score <= baseline.evidence_integrity_score
    assert result.evidence_integrity_score >= baseline.evidence_integrity_score - 15


# --- Case E: multiple simultaneous legitimate hard negatives ----------------


CASE_E_MULTIPLE_HARD_NEGATIVES = [
    SignalOutput("baseline_evidence_quality", "BASELINE_ONLY", 0.85),
    SignalOutput("evidence_reuse", "POSSIBLE_REUSE", 0.7),
    SignalOutput("sku_consistency", "SKU_REVIEW", 0.8),
    SignalOutput("claim_evidence_consistency", "CLAIM_REVIEW", None),
    SignalOutput("digital_evidence_integrity", "INTEGRITY_REVIEW", 0.31),
]


def test_case_e_multiple_ambiguous_hard_negatives_do_not_force_hold():
    """Several simultaneously-ambiguous ('*_REVIEW'/'POSSIBLE_*') statuses,
    none of which is an outright mismatch, describe evidence that a human
    reviewer would likely judge as legitimate-but-unclear -- the system must
    not escalate this combination all the way to HOLD."""
    result = _assess(CASE_E_MULTIPLE_HARD_NEGATIVES)
    assert result.recommended_action != RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE
    assert result.risk_tier != RiskTier.HIGH
