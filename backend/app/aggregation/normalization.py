"""
Per-signal normalization -- Phase 2E-B.

Converts each signal's own status vocabulary and (sometimes-present)
computed value into a common `NormalizedSignal` representation the
aggregator can combine: a `normalized_risk` in [0, 1] (0 = no concern, 1 =
maximum concern), a `confidence` in [0, 1] (how much this specific case's
reading should count), and an `availability` flag that keeps "could not be
verified" structurally separate from "verified and found risky" -- per the
task brief's explicit requirement.

Design choice, documented once here rather than per-function: wherever a
signal already computed a genuine graded value (evidence_reuse's
similarity, sku_consistency's similarity, digital_evidence_integrity's
concern score), normalization USES that real number rather than inventing a
new fixed constant per status -- this preserves the actual granularity each
signal already computed instead of throwing it away. Only
claim_evidence_consistency (whose `signal_value` is sometimes borrowed from
sku_consistency and sometimes absent, so it has no consistent standalone
scale) and baseline_evidence_quality (a usability score, not a risk score)
use a fixed per-status/inverted mapping instead.

Nothing here is "statistically learned." Every fixed constant is an
engineering assumption, documented at its point of use.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.aggregation.schema import NormalizedSignal, SignalAvailability

# Confidence assigned to a signal's own documented "ask a human" / ambiguous
# status (SKU_REVIEW, CLAIM_REVIEW, INTEGRITY_REVIEW, POSSIBLE_REUSE). These
# are real, meaningful readings -- not missing data -- but the signal itself
# is telling us it isn't confident, so the aggregator should weight it down
# rather than either ignore it or treat it as equally certain as a
# definitive match/mismatch.
_AMBIGUOUS_CONFIDENCE = 0.5


@dataclass(frozen=True)
class SignalOutput:
    """The minimal input normalization needs -- deliberately not coupled to
    the SQLAlchemy `AnalysisResult` model, so both the live API path and the
    evaluation harness (which never touches the ORM) can construct this the
    same way."""

    signal_name: str
    signal_status: str
    signal_value: float | None


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _normalize_baseline_quality(output: SignalOutput) -> NormalizedSignal:
    if output.signal_status == "INSUFFICIENT_EVIDENCE":
        return NormalizedSignal(
            signal_name=output.signal_name,
            availability=SignalAvailability.INSUFFICIENT_EVIDENCE,
            normalized_risk=0.0,
            confidence=0.0,
            raw_status=output.signal_status,
            raw_value=output.signal_value,
            factor_summary="Evidence quality could not be assessed (image too small/low-detail).",
        )
    if output.signal_status == "ERROR":
        return _error_signal(output)
    quality = output.signal_value if output.signal_value is not None else 1.0
    risk = _clamp01(1.0 - quality)
    return NormalizedSignal(
        signal_name=output.signal_name,
        availability=SignalAvailability.AVAILABLE,
        normalized_risk=risk,
        confidence=1.0,
        raw_status=output.signal_status,
        raw_value=output.signal_value,
        factor_summary=(
            "Evidence image quality is adequate for review."
            if risk < 0.5
            else "Evidence image is blurry or low-resolution, which may limit how well other checks can be verified."
        ),
    )


def _normalize_evidence_reuse(output: SignalOutput) -> NormalizedSignal:
    if output.signal_status == "ERROR":
        return _error_signal(output)
    # signal_value is the similarity to the closest prior match. In the
    # NO_PRIOR_MATCH branch it can still be a real, present number (the
    # closest candidate just wasn't similar enough to flag) -- but that
    # residual similarity is noise relative to the signal's own threshold,
    # not a meaningful graded risk (two genuinely unrelated 64-bit
    # perceptual hashes are already ~50% "similar" by chance). Only once the
    # signal itself has decided something is at least POSSIBLE_REUSE does
    # the similarity number become a meaningful graded quantity worth using
    # directly.
    if output.signal_status == "NO_PRIOR_MATCH":
        return NormalizedSignal(
            signal_name=output.signal_name,
            availability=SignalAvailability.AVAILABLE,
            normalized_risk=0.0,
            confidence=1.0,
            raw_status=output.signal_status,
            raw_value=output.signal_value,
            factor_summary="No similarity to previously submitted evidence was found.",
        )
    similarity = output.signal_value if output.signal_value is not None else 1.0
    risk = _clamp01(similarity)
    if output.signal_status == "HIGH_SIMILARITY_REUSE":
        confidence = 1.0
        factor = "Evidence was highly similar to evidence previously submitted on another claim."
    else:  # POSSIBLE_REUSE
        confidence = _AMBIGUOUS_CONFIDENCE
        factor = "Evidence showed some similarity to previously submitted evidence."
    return NormalizedSignal(
        signal_name=output.signal_name,
        availability=SignalAvailability.AVAILABLE,
        normalized_risk=risk,
        confidence=confidence,
        raw_status=output.signal_status,
        raw_value=output.signal_value,
        factor_summary=factor,
    )


def _normalize_sku_consistency(output: SignalOutput) -> NormalizedSignal:
    if output.signal_status == "INSUFFICIENT_EVIDENCE":
        return NormalizedSignal(
            signal_name=output.signal_name,
            availability=SignalAvailability.INSUFFICIENT_EVIDENCE,
            normalized_risk=0.0,
            confidence=0.0,
            raw_status=output.signal_status,
            raw_value=output.signal_value,
            factor_summary="Product/SKU consistency could not be checked (no SKU on file or no catalog reference).",
        )
    if output.signal_status == "ERROR":
        return _error_signal(output)
    similarity = output.signal_value if output.signal_value is not None else 0.5
    risk = _clamp01(1.0 - similarity)
    confidence = _AMBIGUOUS_CONFIDENCE if output.signal_status == "SKU_REVIEW" else 1.0
    if output.signal_status == "SKU_MISMATCH":
        factor = "Submitted evidence did not visually match the claimed product."
    elif output.signal_status == "SKU_REVIEW":
        factor = "Submitted evidence was only partially consistent with the claimed product."
    else:
        factor = "Submitted evidence matches the claimed product."
    return NormalizedSignal(
        signal_name=output.signal_name,
        availability=SignalAvailability.AVAILABLE,
        normalized_risk=risk,
        confidence=confidence,
        raw_status=output.signal_status,
        raw_value=output.signal_value,
        factor_summary=factor,
    )


_CLAIM_CONSISTENCY_RISK = {
    "CLAIM_CONSISTENT": 0.0,
    "CLAIM_REVIEW": 0.35,
    "CLAIM_EVIDENCE_MISMATCH": 0.85,
}
_CLAIM_CONSISTENCY_CONFIDENCE = {
    "CLAIM_CONSISTENT": 1.0,
    "CLAIM_REVIEW": _AMBIGUOUS_CONFIDENCE,
    "CLAIM_EVIDENCE_MISMATCH": 1.0,
}
_CLAIM_CONSISTENCY_FACTOR = {
    "CLAIM_CONSISTENT": "Submitted evidence is consistent with the stated return reason.",
    "CLAIM_REVIEW": "The stated return reason could not be fully verified from the evidence alone.",
    "CLAIM_EVIDENCE_MISMATCH": "Submitted evidence does not appear consistent with the stated return reason.",
}


def _normalize_claim_evidence_consistency(output: SignalOutput) -> NormalizedSignal:
    if output.signal_status == "INSUFFICIENT_EVIDENCE":
        return NormalizedSignal(
            signal_name=output.signal_name,
            availability=SignalAvailability.INSUFFICIENT_EVIDENCE,
            normalized_risk=0.0,
            confidence=0.0,
            raw_status=output.signal_status,
            raw_value=output.signal_value,
            factor_summary="Claim/evidence consistency could not be checked for this return reason.",
        )
    if output.signal_status == "ERROR":
        return _error_signal(output)
    risk = _CLAIM_CONSISTENCY_RISK.get(output.signal_status, 0.35)
    confidence = _CLAIM_CONSISTENCY_CONFIDENCE.get(output.signal_status, _AMBIGUOUS_CONFIDENCE)
    factor = _CLAIM_CONSISTENCY_FACTOR.get(output.signal_status, "Claim/evidence consistency was reviewed.")
    return NormalizedSignal(
        signal_name=output.signal_name,
        availability=SignalAvailability.AVAILABLE,
        normalized_risk=risk,
        confidence=confidence,
        raw_status=output.signal_status,
        raw_value=output.signal_value,
        factor_summary=factor,
    )


def _normalize_digital_evidence_integrity(output: SignalOutput) -> NormalizedSignal:
    if output.signal_status == "INSUFFICIENT_EVIDENCE":
        return NormalizedSignal(
            signal_name=output.signal_name,
            availability=SignalAvailability.INSUFFICIENT_EVIDENCE,
            normalized_risk=0.0,
            confidence=0.0,
            raw_status=output.signal_status,
            raw_value=output.signal_value,
            factor_summary="Digital-integrity indicators could not be computed (image too small).",
        )
    if output.signal_status == "ERROR":
        return _error_signal(output)
    concern = output.signal_value if output.signal_value is not None else 0.0
    risk = _clamp01(concern)
    confidence = _AMBIGUOUS_CONFIDENCE if output.signal_status == "INTEGRITY_REVIEW" else 1.0
    if output.signal_status == "MANIPULATION_INDICATORS":
        factor = "Digital-integrity review found multiple indicators associated with possible image editing."
    elif output.signal_status == "INTEGRITY_REVIEW":
        factor = "Digital-integrity review found a minor indicator that warrants a closer look."
    else:
        factor = "No digital-integrity concerns were found in the submitted image."
    return NormalizedSignal(
        signal_name=output.signal_name,
        availability=SignalAvailability.AVAILABLE,
        normalized_risk=risk,
        confidence=confidence,
        raw_status=output.signal_status,
        raw_value=output.signal_value,
        factor_summary=factor,
    )


def _error_signal(output: SignalOutput) -> NormalizedSignal:
    return NormalizedSignal(
        signal_name=output.signal_name,
        availability=SignalAvailability.ERROR,
        normalized_risk=0.0,
        confidence=0.0,
        raw_status=output.signal_status,
        raw_value=output.signal_value,
        factor_summary=f"{output.signal_name} could not be evaluated due to an internal error.",
    )


_NORMALIZERS = {
    "baseline_evidence_quality": _normalize_baseline_quality,
    "evidence_reuse": _normalize_evidence_reuse,
    "sku_consistency": _normalize_sku_consistency,
    "claim_evidence_consistency": _normalize_claim_evidence_consistency,
    "digital_evidence_integrity": _normalize_digital_evidence_integrity,
}


def normalize_signal(output: SignalOutput) -> NormalizedSignal:
    normalizer = _NORMALIZERS.get(output.signal_name)
    if normalizer is None:
        # An unrecognized signal name (e.g. a future signal not yet wired
        # into aggregation) is treated as unavailable, never guessed at --
        # see missing_signal() for the "not present at all" counterpart.
        return NormalizedSignal(
            signal_name=output.signal_name,
            availability=SignalAvailability.MISSING,
            normalized_risk=0.0,
            confidence=0.0,
            raw_status=output.signal_status,
            raw_value=output.signal_value,
            factor_summary=f"{output.signal_name} is not yet included in risk aggregation.",
        )
    return normalizer(output)


def missing_signal(signal_name: str) -> NormalizedSignal:
    """A signal that did not appear in the analysis report at all (e.g.
    analysis was run before this signal existed, or a future partial
    failure upstream of signal persistence)."""
    return NormalizedSignal(
        signal_name=signal_name,
        availability=SignalAvailability.MISSING,
        normalized_risk=0.0,
        confidence=0.0,
        raw_status=None,
        raw_value=None,
        factor_summary=f"{signal_name} has not been run for this evidence.",
    )
