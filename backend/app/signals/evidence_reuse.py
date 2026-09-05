"""
Evidence Reuse (Recycling) signal -- Phase 2A, "Signal 2" from ARCHITECTURE.md.

Purpose: detect whether the evidence submitted now is substantially similar
to evidence previously submitted -- on this claim or any other claim. This is
the documented pHash-only baseline: no embeddings, no vector database yet
(see IMPLEMENTATION_PLAN.md / RISK_REGISTER.md for the Phase 2B+ upgrade
path).

What a match means, and what it explicitly does NOT mean:
- It means: this image (or a resized/recompressed/lightly-edited copy of it)
  already exists in the evidence store.
- It does NOT mean the customer committed fraud, and this module never says
  otherwise. Legitimate reasons a match can occur include: the customer
  re-uploading the same photo after a failed submission, multiple photos of
  the same item within one claim, common manufacturer/stock product
  photography shared across unrelated claims, or a coincidental visual
  similarity. This signal flags evidence that REQUIRES HUMAN VERIFICATION --
  nothing more, nothing stronger.

Method: perceptual hash (pHash) via app.imaging.perceptual_hash, compared by
Hamming distance. A byte-identical (SHA-256 equal) file is treated as the
strongest possible case, since two files cannot be more "similar" than
identical; short of that, Hamming distance on the 64-bit pHash is the
similarity metric.

Thresholds (see Settings.reuse_high_similarity_max_distance /
reuse_possible_reuse_max_distance) are a documented ENGINEERING BASELINE, not
a value calibrated against any labeled fraud dataset. See config.py for the
full rationale. Do not treat them as scientifically validated.
"""
from __future__ import annotations

import enum

from app.config import Settings
from app.imaging.perceptual_hash import compute_phash, hamming_distance
from app.signals.base import BaseSignal, EvidenceContext, SignalResult

SIGNAL_NAME = "evidence_reuse"


class ReuseStatus(str, enum.Enum):
    """Status vocabulary specific to the evidence-reuse signal (see the
    docstring on app.models.analysis.SignalStatus for why each signal now
    owns its own status enum rather than sharing one)."""

    # No comparable prior evidence existed, or none was similar enough to
    # flag -- either way, this signal found nothing requiring attention.
    NO_PRIOR_MATCH = "NO_PRIOR_MATCH"
    # A prior submission is similar enough to warrant a human look, but not
    # similar enough to call it (near-)identical.
    POSSIBLE_REUSE = "POSSIBLE_REUSE"
    # A prior submission is byte-identical or near-identical.
    HIGH_SIMILARITY_REUSE = "HIGH_SIMILARITY_REUSE"
    # The signal failed unexpectedly.
    ERROR = "ERROR"


class EvidenceReuseSignal(BaseSignal):
    name = SIGNAL_NAME

    def __init__(self, settings: Settings):
        self.settings = settings
        self.version = settings.reuse_model_version

    def analyze(self, context: EvidenceContext) -> SignalResult:
        try:
            return self._analyze(context)
        except Exception as exc:  # noqa: BLE001 -- a broken signal must report ERROR, not crash
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=ReuseStatus.ERROR,
                explanation=(
                    "Evidence-reuse analysis failed unexpectedly while comparing this "
                    f"image against prior submissions ({exc.__class__.__name__}). No "
                    "reuse result is available for this evidence."
                ),
                raw_signals={"error_type": exc.__class__.__name__},
                model_version=self.version,
            )

    def _analyze(self, context: EvidenceContext) -> SignalResult:
        settings = self.settings
        own_hash = context.own_perceptual_hash or compute_phash(
            context.validated_image.pil_image, hash_size=settings.reuse_hash_size
        )
        total_bits = settings.reuse_hash_size * settings.reuse_hash_size
        candidates = context.prior_evidence

        raw_signals: dict = {
            "own_perceptual_hash": own_hash,
            "candidates_compared": len(candidates),
            "hash_bits": total_bits,
        }

        if not candidates:
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=ReuseStatus.NO_PRIOR_MATCH,
                explanation=(
                    "No prior evidence exists yet to compare against, so no reuse "
                    "comparison could be performed. This is an evidence-similarity "
                    "check only, not a fraud determination."
                ),
                raw_signals=raw_signals,
                model_version=self.version,
            )

        best_distance: int | None = None
        best_match = None
        best_sha_match = False
        for candidate in candidates:
            sha_match = candidate.sha256_hash == context.validated_image.sha256_hash
            distance = 0 if sha_match else hamming_distance(own_hash, candidate.perceptual_hash)
            if best_distance is None or distance < best_distance:
                best_distance, best_match, best_sha_match = distance, candidate, sha_match

        assert best_match is not None  # candidates is non-empty here
        distance = best_distance if best_distance is not None else total_bits
        similarity = round(1.0 - (distance / total_bits), 4)

        same_claim = best_match.claim_id == context.claim_id
        scope_note = (
            "the same claim (likely another photo of the same item)"
            if same_claim
            else f"a different return claim ({best_match.claim_id})"
        )

        raw_signals.update(
            {
                "matched_evidence_id": best_match.evidence_id,
                "matched_claim_id": best_match.claim_id,
                "hamming_distance": distance,
                "similarity": similarity,
                "sha256_exact_match": best_sha_match,
                "matched_same_claim": same_claim,
            }
        )

        disclaimer = (
            "This is a perceptual-similarity signal (pHash baseline, "
            f"model_version={self.version}), not a fraud determination. Its "
            "thresholds are an engineering baseline and have not been validated "
            "against real fraud outcome data."
        )

        if best_sha_match or distance <= settings.reuse_high_similarity_max_distance:
            status = ReuseStatus.HIGH_SIMILARITY_REUSE
            strength = "an exact byte-for-byte duplicate of" if best_sha_match else "nearly identical to"
            explanation = (
                f"This evidence is {strength} evidence previously submitted on "
                f"{scope_note} (perceptual hash distance {distance}/{total_bits} bits, "
                f"similarity {similarity * 100:.1f}%). This REQUIRES VERIFICATION "
                "before any decision is made -- it does not by itself establish that "
                "the customer did anything wrong. Legitimate explanations include a "
                "resubmitted upload, multiple photos of the same item, or a "
                f"coincidental match. {disclaimer}"
            )
        elif distance <= settings.reuse_possible_reuse_max_distance:
            status = ReuseStatus.POSSIBLE_REUSE
            explanation = (
                f"This evidence is similar to evidence previously submitted on "
                f"{scope_note} (perceptual hash distance {distance}/{total_bits} bits, "
                f"similarity {similarity * 100:.1f}%). This MAY indicate reuse and "
                "requires verification, but similarity alone does not establish "
                "wrongdoing -- similar product photos, lighting, or backgrounds can "
                f"also produce this result. {disclaimer}"
            )
        else:
            status = ReuseStatus.NO_PRIOR_MATCH
            explanation = (
                f"Compared against {len(candidates)} previously submitted evidence "
                f"image(s); the closest match (perceptual hash distance {distance}/"
                f"{total_bits} bits, similarity {similarity * 100:.1f}%) is not close "
                f"enough to indicate reuse. {disclaimer}"
            )

        return SignalResult(
            signal_name=self.name,
            signal_value=similarity,
            signal_status=status,
            explanation=explanation,
            raw_signals=raw_signals,
            model_version=self.version,
        )
