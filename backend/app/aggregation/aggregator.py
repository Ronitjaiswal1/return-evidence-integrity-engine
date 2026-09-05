"""
The risk aggregator -- Phase 2E-B.

`compute_risk_assessment` is a pure function: (per-signal outputs, claim
value) -> EvidenceIntegrityAssessment. It never touches a database, a file,
or the network, and it never raises for well-formed input -- a genuinely
unexpected internal failure is caught and converted into a conservative
MEDIUM/MANUAL_REVIEW result (see `_fallback_assessment`), following the same
"never silently default to safe/clean" principle every individual signal in
this project already applies to itself (see ARCHITECTURE.md Section 5.5:
"if aggregation itself errors, the claim is hard-routed to MEDIUM -- never
silently scored LOW").

Formula (deterministic, documented, no learned/opaque model):

    for each of the 5 signals:
        normalize its status/value into risk in [0,1], confidence in [0,1]
        effective_weight = base_weight(signal) * confidence
    coverage = sum(effective_weight) / sum(base_weight)          # 0..1
    if sum(effective_weight) == 0:
        score = config.zero_coverage_score                        # neutral
    else:
        weighted_risk = sum(risk * effective_weight) / sum(effective_weight)
        score = round(100 * (1 - weighted_risk))                  # 0..100
    tier = LOW if score >= low_min else MEDIUM if score >= medium_min else HIGH
    if coverage < min_coverage_for_low_tier and tier == LOW:
        tier = MEDIUM   # never auto-approve on incomplete information
    action = ACTION_BY_TIER[tier]

See `config.AGGREGATION_V1` for every constant's value and rationale.
"""
from __future__ import annotations

from app.aggregation.config import AGGREGATION_V1, AggregationConfig
from app.aggregation.normalization import SignalOutput, missing_signal, normalize_signal
from app.aggregation.schema import (
    ACTION_BY_TIER,
    EvidenceIntegrityAssessment,
    KeyFactor,
    NormalizedSignal,
    RecommendedAction,
    RiskTier,
    SignalAvailability,
)

_CONCERN_THRESHOLD = 0.15  # a documented, small cutoff for "material enough to name as a concern"
_MAX_KEY_FACTORS = 3

_DISCLAIMER = (
    "This assessment identifies evidence that may require verification. It does not establish "
    "that the customer committed fraud or that the claim is fraudulent."
)


def compute_risk_assessment(
    claim_id: str,
    evidence_id: str,
    signal_outputs: list[SignalOutput],
    claim_value_inr: float | None,
    analysis_timestamp: str,
    config: AggregationConfig = AGGREGATION_V1,
) -> EvidenceIntegrityAssessment:
    try:
        return _compute(claim_id, evidence_id, signal_outputs, claim_value_inr, analysis_timestamp, config)
    except Exception as exc:  # noqa: BLE001 -- aggregation must never crash the API; fail conservative, not silent-clean
        return _fallback_assessment(claim_id, evidence_id, claim_value_inr, analysis_timestamp, config, exc)


def _compute(
    claim_id: str,
    evidence_id: str,
    signal_outputs: list[SignalOutput],
    claim_value_inr: float | None,
    analysis_timestamp: str,
    config: AggregationConfig,
) -> EvidenceIntegrityAssessment:
    weight_map = config.weight_by_signal()
    by_name = {o.signal_name: o for o in signal_outputs}

    normalized: list[NormalizedSignal] = []
    for signal_name in weight_map:
        output = by_name.get(signal_name)
        normalized.append(normalize_signal(output) if output is not None else missing_signal(signal_name))

    total_possible_weight = sum(w.base_weight for w in weight_map.values())
    effective_weights = {n.signal_name: weight_map[n.signal_name].base_weight * n.confidence for n in normalized}
    total_effective_weight = sum(effective_weights.values())
    coverage = total_effective_weight / total_possible_weight if total_possible_weight > 0 else 0.0

    if total_effective_weight <= 0:
        score = config.zero_coverage_score
    else:
        weighted_risk = sum(n.normalized_risk * effective_weights[n.signal_name] for n in normalized) / total_effective_weight
        score = round(100 * (1.0 - weighted_risk))
    score = max(0, min(100, score))

    tier = _tier_for_score(score, config)
    if coverage < config.min_coverage_for_low_tier and tier == RiskTier.LOW:
        tier = RiskTier.MEDIUM
    action = ACTION_BY_TIER[tier]

    key_factors = _select_key_factors(normalized, weight_map)
    unavailable = [n for n in normalized if n.availability != SignalAvailability.AVAILABLE]
    insufficient_note = _insufficient_evidence_note(unavailable, len(weight_map))

    explanation = _build_explanation(score, tier, action, key_factors, insufficient_note)

    potential_exposure_inr = claim_value_inr if claim_value_inr is not None else None

    return EvidenceIntegrityAssessment(
        claim_id=claim_id,
        evidence_id=evidence_id,
        evidence_integrity_score=score,
        risk_tier=tier,
        recommended_action=action,
        coverage=round(coverage, 4),
        signals=tuple(normalized),
        key_factors=tuple(key_factors),
        explanation=explanation,
        claim_value_inr=claim_value_inr,
        potential_exposure_inr=potential_exposure_inr,
        aggregation_version=config.version,
        analysis_timestamp=analysis_timestamp,
        insufficient_evidence_note=insufficient_note,
    )


def _tier_for_score(score: int, config: AggregationConfig) -> RiskTier:
    if score >= config.low_tier_min_score:
        return RiskTier.LOW
    if score >= config.medium_tier_min_score:
        return RiskTier.MEDIUM
    return RiskTier.HIGH


def _select_key_factors(normalized: list[NormalizedSignal], weight_map) -> list[KeyFactor]:
    concerns: list[KeyFactor] = []
    reassuring: list[KeyFactor] = []
    for n in normalized:
        if n.confidence <= 0:
            continue
        base_weight = weight_map[n.signal_name].base_weight
        if n.normalized_risk >= _CONCERN_THRESHOLD:
            impact = base_weight * n.confidence * n.normalized_risk
            concerns.append(KeyFactor(n.signal_name, "CONCERN", n.factor_summary, impact))
        else:
            impact = base_weight * n.confidence * (1.0 - n.normalized_risk)
            reassuring.append(KeyFactor(n.signal_name, "REASSURING", n.factor_summary, impact))

    concerns.sort(key=lambda f: f.impact, reverse=True)
    reassuring.sort(key=lambda f: f.impact, reverse=True)

    factors = concerns[:_MAX_KEY_FACTORS]
    if len(factors) < _MAX_KEY_FACTORS:
        factors = factors + reassuring[: _MAX_KEY_FACTORS - len(factors)]
    return factors


def _insufficient_evidence_note(unavailable: list[NormalizedSignal], total_signals: int) -> str | None:
    if not unavailable:
        return None
    names = ", ".join(n.signal_name for n in unavailable)
    return (
        f"{len(unavailable)} of {total_signals} checks could not be fully completed ({names}). "
        "This assessment is based on the remaining available signals; incomplete evidence is not, "
        "by itself, treated as a concern."
    )


def _build_explanation(
    score: int, tier: RiskTier, action: RecommendedAction, key_factors: list[KeyFactor], insufficient_note: str | None
) -> str:
    lines = [f"Evidence Integrity Score: {score}/100", f"Risk Tier: {tier.value}", f"Recommended Action: {_action_text(action)}"]
    if key_factors:
        lines.append("Key factors:")
        for factor in key_factors:
            lines.append(f"- {factor.text}")
    if insufficient_note:
        lines.append(f"Note: {insufficient_note}")
    lines.append(_DISCLAIMER)
    return "\n".join(lines)


def _action_text(action: RecommendedAction) -> str:
    return {
        RecommendedAction.AUTO_APPROVE: "AUTO APPROVE",
        RecommendedAction.MANUAL_REVIEW: "MANUAL REVIEW",
        RecommendedAction.HOLD_REQUEST_ADDITIONAL_EVIDENCE: "HOLD / REQUEST ADDITIONAL EVIDENCE",
    }[action]


def _fallback_assessment(
    claim_id: str,
    evidence_id: str,
    claim_value_inr: float | None,
    analysis_timestamp: str,
    config: AggregationConfig,
    exc: Exception,
) -> EvidenceIntegrityAssessment:
    explanation = (
        "Evidence Integrity Score: unavailable\n"
        "Risk Tier: MEDIUM\n"
        "Recommended Action: MANUAL REVIEW\n"
        f"Note: Risk aggregation failed unexpectedly ({exc.__class__.__name__}); this claim has been "
        "conservatively routed to manual review rather than left unassessed or auto-approved.\n"
        f"{_DISCLAIMER}"
    )
    return EvidenceIntegrityAssessment(
        claim_id=claim_id,
        evidence_id=evidence_id,
        evidence_integrity_score=None,
        risk_tier=RiskTier.MEDIUM,
        recommended_action=RecommendedAction.MANUAL_REVIEW,
        coverage=0.0,
        signals=(),
        key_factors=(),
        explanation=explanation,
        claim_value_inr=claim_value_inr,
        potential_exposure_inr=claim_value_inr,
        aggregation_version=config.version,
        analysis_timestamp=analysis_timestamp,
        insufficient_evidence_note=f"Aggregation error: {exc.__class__.__name__}",
    )
