"""
Product/SKU Consistency signal -- Phase 2B, "Signal 3" from ARCHITECTURE.md.

Purpose: estimate whether the submitted evidence is visually consistent with
the product the claim says it's about (`claim.product_sku`, resolved against
the DEMO/DEVELOPMENT catalog in app/catalog/fixtures.py -- see that module's
docstring; this is never real merchant catalog data).

What this signal answers: "does the submitted evidence appear visually
consistent with the claimed product reference?" What it does NOT answer,
and never claims to: "is the customer fraudulent?" A mismatch means the
evidence doesn't visually resemble the claimed product closely enough by
this baseline's measure -- it does not by itself prove the wrong item was
photographed, let alone that anyone did anything wrong. Plenty of
non-fraudulent reasons can produce a low similarity score: an unusual photo
angle, heavy background clutter, poor lighting, or simply a limitation of
this baseline's coarse color/shape comparison (see
app.imaging.product_features's module docstring for the documented list).

Method: app.imaging.product_features' background-subtracted color/shape
descriptor, compared by cosine similarity against the claimed SKU's
reference image feature vector. Thresholds (Settings.sku_match_min_similarity
/ sku_review_min_similarity) are a documented ENGINEERING BASELINE derived
only from this project's own demo catalog fixtures -- see config.py for the
full rationale. Not validated against real product photography or any
fraud-labeled dataset.
"""
from __future__ import annotations

import enum

from app.config import Settings
from app.imaging.product_features import compute_product_features, cosine_similarity
from app.signals.base import BaseSignal, EvidenceContext, SignalResult

SIGNAL_NAME = "sku_consistency"


class SKUStatus(str, enum.Enum):
    """Status vocabulary specific to the SKU-consistency signal (see the
    docstring on app.models.analysis.SignalStatus for why each signal now
    owns its own status enum rather than sharing one)."""

    # The evidence is visually consistent with the claimed product.
    SKU_MATCH = "SKU_MATCH"
    # Ambiguous -- similar enough to warrant a human look, not similar
    # enough (or dissimilar enough) to call confidently either way.
    SKU_REVIEW = "SKU_REVIEW"
    # The evidence does not appear visually consistent with the claimed product.
    SKU_MISMATCH = "SKU_MISMATCH"
    # No comparison could be made at all: no SKU was claimed, the claimed
    # SKU isn't in the catalog, or the catalog has no reference image for it.
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    # The signal failed unexpectedly.
    ERROR = "ERROR"


class SKUConsistencySignal(BaseSignal):
    name = SIGNAL_NAME

    def __init__(self, settings: Settings):
        self.settings = settings
        self.version = settings.sku_consistency_model_version

    def analyze(self, context: EvidenceContext) -> SignalResult:
        try:
            return self._analyze(context)
        except Exception as exc:  # noqa: BLE001 -- a broken signal must report ERROR, not crash
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=SKUStatus.ERROR,
                explanation=(
                    "SKU-consistency analysis failed unexpectedly while comparing this "
                    f"image against the claimed product's reference image "
                    f"({exc.__class__.__name__}). No result is available for this evidence."
                ),
                raw_signals={"error_type": exc.__class__.__name__},
                model_version=self.version,
            )

    def _analyze(self, context: EvidenceContext) -> SignalResult:
        lookup = context.catalog_lookup

        if lookup.claimed_sku is None:
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=SKUStatus.INSUFFICIENT_EVIDENCE,
                explanation=(
                    "No product SKU is associated with this claim, so no SKU-consistency "
                    "comparison could be performed."
                ),
                raw_signals={"claimed_sku": None},
                model_version=self.version,
            )

        if not lookup.product_found:
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=SKUStatus.INSUFFICIENT_EVIDENCE,
                explanation=(
                    f"Claimed SKU '{lookup.claimed_sku}' was not found in the product "
                    "catalog, so no SKU-consistency comparison could be performed. This "
                    "may mean the SKU was mistyped or the catalog is incomplete -- it is "
                    "not, by itself, evidence of anything about this claim."
                ),
                raw_signals={"claimed_sku": lookup.claimed_sku},
                model_version=self.version,
            )

        if lookup.reference_feature_vector is None:
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=SKUStatus.INSUFFICIENT_EVIDENCE,
                explanation=(
                    f"Claimed SKU '{lookup.claimed_sku}' ({lookup.product_name}) exists in "
                    "the catalog, but has no reference image available for comparison."
                ),
                raw_signals={"claimed_sku": lookup.claimed_sku, "product_name": lookup.product_name},
                model_version=self.version,
            )

        evidence_features = compute_product_features(context.validated_image.pil_image)
        similarity = round(
            cosine_similarity(evidence_features, list(lookup.reference_feature_vector)), 4
        )

        raw_signals = {
            "claimed_sku": lookup.claimed_sku,
            "matched_sku": lookup.claimed_sku,
            "product_name": lookup.product_name,
            "category": lookup.category,
            "similarity": similarity,
            "reference_image_id": lookup.reference_image_id,
        }

        disclaimer = (
            "This is a visual SKU-consistency signal intended to assist merchant "
            "verification, computed with a classical color/shape descriptor "
            f"(model_version={self.version}) against a demo/development catalog -- "
            "it is not independently validated as a fraud classifier, and its "
            "thresholds are an engineering baseline, not validated against real "
            "product photography or fraud outcome data."
        )

        if similarity >= self.settings.sku_match_min_similarity:
            status = SKUStatus.SKU_MATCH
            explanation = (
                f"The submitted evidence is visually consistent with the reference image "
                f"for the claimed product '{lookup.product_name}' ({lookup.claimed_sku}) "
                f"(similarity {similarity * 100:.1f}%). {disclaimer}"
            )
        elif similarity >= self.settings.sku_review_min_similarity:
            status = SKUStatus.SKU_REVIEW
            explanation = (
                f"The submitted evidence is only partially consistent with the reference "
                f"image for the claimed product '{lookup.product_name}' ({lookup.claimed_sku}) "
                f"(similarity {similarity * 100:.1f}%). This may be due to lighting, "
                "background, angle, or framing differences rather than a genuine mismatch -- "
                f"manual verification is recommended. {disclaimer}"
            )
        else:
            status = SKUStatus.SKU_MISMATCH
            explanation = (
                f"The submitted evidence does not appear visually consistent with the "
                f"product associated with this claim ('{lookup.product_name}', "
                f"{lookup.claimed_sku}; similarity {similarity * 100:.1f}%). Manual "
                "verification is recommended. This does not by itself establish that the "
                f"wrong item was submitted or that anything improper occurred. {disclaimer}"
            )

        return SignalResult(
            signal_name=self.name,
            signal_value=similarity,
            signal_status=status,
            explanation=explanation,
            raw_signals=raw_signals,
            model_version=self.version,
        )
