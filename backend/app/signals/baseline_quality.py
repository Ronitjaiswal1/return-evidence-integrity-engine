"""
Baseline Evidence Quality signal -- the ONE real signal implemented in Phase 1.

What this is: a deterministic, classical-CV check of whether the uploaded
image is even usable as evidence (sharp enough, high enough resolution).
It is computed for real from the actual pixel data of the actual upload --
nothing here is a fabricated number, a canned "87/100", or a stand-in for a
trained model.

What this is explicitly NOT: an AI-manipulation detector, a reuse detector, a
SKU-consistency check, or a claim-consistency check. Those are the other
three signals in ARCHITECTURE.md and are not implemented yet. This signal's
explanation text says so on every result, so nobody mistakes "the image is
sharp and high-resolution" for "this claim is not fraudulent".

Method (both parts are documented heuristics, not values calibrated against
any labeled dataset -- see ARCHITECTURE.md Section 11 on data provenance):

- Sharpness: variance of a discrete 4-neighbor Laplacian over the grayscale
  image. Low variance means a flat/blurry image; this is a well-known,
  simple classical blur estimator. The raw variance is squashed into
  [0, 1] via a fixed reference constant.
- Resolution adequacy: total pixel count relative to a fixed "clearly
  adequate" reference (800x600), capped at 1.0.

signal_value = simple average of the two, in [0, 1]. This is a QUALITY /
USABILITY score, not a fraud probability.
"""
from __future__ import annotations

import numpy as np

from app.config import Settings
from app.models.analysis import SignalStatus
from app.signals.base import BaseSignal, EvidenceContext, SignalResult

SIGNAL_NAME = "baseline_evidence_quality"


def _laplacian_variance(gray: np.ndarray) -> float:
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    center = gray[1:-1, 1:-1]
    up = gray[:-2, 1:-1]
    down = gray[2:, 1:-1]
    left = gray[1:-1, :-2]
    right = gray[1:-1, 2:]
    laplacian = 4.0 * center - up - down - left - right
    return float(np.var(laplacian))


class BaselineEvidenceQualitySignal(BaseSignal):
    name = SIGNAL_NAME

    def __init__(self, settings: Settings):
        self.settings = settings
        self.version = settings.baseline_model_version

    def analyze(self, context: EvidenceContext) -> SignalResult:
        try:
            return self._analyze(context)
        except Exception as exc:  # noqa: BLE001 -- a broken signal must report ERROR, not crash
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=SignalStatus.ERROR,
                explanation=(
                    "Baseline evidence-quality analysis failed unexpectedly while "
                    f"processing this image ({exc.__class__.__name__}). No quality "
                    "score is available for this evidence."
                ),
                raw_signals={"error_type": exc.__class__.__name__},
                model_version=self.version,
            )

    def _analyze(self, context: EvidenceContext) -> SignalResult:
        settings = self.settings
        validated = context.validated_image
        width, height = validated.width, validated.height

        raw_signals: dict = {
            "width": width,
            "height": height,
            "sha256": validated.sha256_hash,
            "image_format": validated.image_format,
            "exif_present": validated.exif_present,
        }

        if min(width, height) < settings.signal_min_useful_dimension_px:
            raw_signals["reason"] = "below_min_useful_dimension"
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=SignalStatus.INSUFFICIENT_EVIDENCE,
                explanation=(
                    f"Image is {width}x{height}px, below the "
                    f"{settings.signal_min_useful_dimension_px}px minimum this baseline "
                    "check needs to estimate quality reliably. No score is produced "
                    "rather than guessing. This is a preliminary quality check only, "
                    "not a fraud determination."
                ),
                raw_signals=raw_signals,
                model_version=self.version,
            )

        variance = _laplacian_variance(context.preprocessed.grayscale_array)
        sharpness_score = min(variance / settings.signal_sharpness_reference_variance, 1.0)

        pixel_count = width * height
        resolution_score = min(pixel_count / settings.signal_full_quality_pixel_count, 1.0)

        signal_value = round(0.5 * sharpness_score + 0.5 * resolution_score, 4)

        raw_signals.update(
            {
                "laplacian_variance": round(variance, 2),
                "sharpness_score": round(sharpness_score, 4),
                "resolution_score": round(resolution_score, 4),
            }
        )

        sharpness_note = (
            "appears sharp" if sharpness_score >= 0.5 else "appears blurry or low-detail"
        )
        resolution_note = (
            "adequate resolution" if resolution_score >= 0.5 else "low resolution"
        )
        exif_note = (
            "EXIF metadata present"
            if validated.exif_present
            else "no EXIF metadata (common for screenshots, downloads, or re-saved "
            "images -- not by itself evidence of manipulation)"
        )

        explanation = (
            f"BASELINE evidence-quality check only. Resolution {width}x{height}px "
            f"({resolution_note}). Sharpness estimate via Laplacian variance "
            f"({variance:.1f}) suggests the image {sharpness_note}. {exif_note}. "
            "This measures whether the photo is usable evidence at all -- it does "
            "NOT by itself check for AI generation/manipulation, evidence reuse, "
            "product/SKU match, or consistency with the claimed damage. Those are "
            "separate signals (see the Evidence Integrity Score's per-signal "
            "breakdown for this evidence)."
        )

        return SignalResult(
            signal_name=self.name,
            signal_value=signal_value,
            signal_status=SignalStatus.BASELINE_ONLY,
            explanation=explanation,
            raw_signals=raw_signals,
            model_version=self.version,
        )
