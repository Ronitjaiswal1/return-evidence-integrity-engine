"""
Digital Evidence Integrity signal -- Phase 2D, "Signal 1" from ARCHITECTURE.md.

Purpose: report measurable indicators of digital manipulation, synthetic
generation, or metadata/image-integrity anomalies in submitted evidence.

THIS IS NOT A GENERIC "AI IMAGE DETECTOR" AND NOT A FRAUD DETECTOR. It never
states or implies that a customer is fraudulent, that a return is
fraudulent, or that a claim was fabricated. Every status this signal can
report is phrased as a measurable, hedged observation about the IMAGE FILE
-- never a conclusion about the CUSTOMER or the CLAIM:

- `NO_INTEGRITY_CONCERN` -- no material forensic/metadata indicators found.
- `INTEGRITY_REVIEW` -- one or more weak/moderate indicators are present;
  additional (human) verification is recommended. This is the expected,
  common, "honest uncertainty" outcome -- not a downgraded accusation.
- `MANIPULATION_INDICATORS` -- multiple corroborating indicators together
  cross a documented threshold. This means "the image contains measurable
  characteristics associated with possible digital editing or image
  -integrity anomalies" -- it does NOT mean "the customer fabricated the
  evidence." A single weak indicator can never reach this status alone (see
  Settings.digital_integrity_*_weight / *_threshold) -- only a combination
  of corroborating signals can.
- `INSUFFICIENT_EVIDENCE` -- the image is too small for the grid-based
  forensic indicators to compute a reliable per-region comparison.
- `ERROR` -- the signal failed unexpectedly.

Design: multiple defensible, genuinely-computed low-level indicators, never
one mysterious binary classifier and never a fabricated proxy like
"if entropy > X: AI_GENERATED" or "if EXIF missing: manipulated". See
app.imaging.forensic_features and app.imaging.metadata_forensics for what is
actually computed and why each indicator is a WEAK, corroborating signal
rather than a standalone verdict.

Indicator groups combined into one concern score in [0, 1] (see
Settings.digital_integrity_*_weight for the documented, non-validated
blend):
- `forensic_indicators` -- Error-Level-Analysis local-anomaly ratio (the
  strongest, most discriminative indicator on this project's own fixtures)
  and per-cell noise/texture consistency.
- `compression_indicators` -- JPEG quantization-table descriptive data
  (purely diagnostic; contributes only if data is genuinely unusual).
- `metadata_indicators` -- EXIF editing-software marker / timestamp
  inconsistency. Missing EXIF alone NEVER contributes -- most legitimate
  upload pipelines strip it (see app.imaging.metadata_forensics).
- `model_indicators` -- an optional pluggable local-model analyzer
  (`DigitalIntegrityModelAnalyzer`), following the exact two-layer pattern
  app.signals.claim_evidence_consistency established for Layer 2 assistance.
  No real analyzer ships in this phase (see NullModelAnalyzer below and
  Settings.digital_integrity_model_analysis_enabled) -- this project has no
  ML framework or pretrained model dependency (Pillow + numpy only), and
  adding one was judged not practical within this phase's scope. Disabling
  it changes nothing about Layer 1's behavior.
"""
from __future__ import annotations

import enum
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.config import Settings
from app.imaging.forensic_features import (
    compute_ela_indicators,
    compute_noise_consistency_indicators,
    compute_quantization_indicators,
)
from app.imaging.metadata_forensics import extract_metadata_indicators
from app.signals.base import BaseSignal, EvidenceContext, SignalResult

SIGNAL_NAME = "digital_evidence_integrity"


class DigitalIntegrityStatus(str, enum.Enum):
    """Status vocabulary specific to the digital-evidence-integrity signal
    (see the docstring on app.models.analysis.SignalStatus for why each
    signal now owns its own status enum rather than sharing one)."""

    NO_INTEGRITY_CONCERN = "NO_INTEGRITY_CONCERN"
    INTEGRITY_REVIEW = "INTEGRITY_REVIEW"
    MANIPULATION_INDICATORS = "MANIPULATION_INDICATORS"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    ERROR = "ERROR"


@dataclass(frozen=True)
class ModelObservation:
    """The structured output of an optional Layer 2 model-based analyzer --
    see DigitalIntegrityModelAnalyzer. Deliberately a small, fixed set of
    fields (never free text presented as fact) so a future real
    implementation cannot smuggle an unhedged claim into the pipeline."""

    manipulation_likelihood: float | None = None
    notes: str | None = None


class DigitalIntegrityModelAnalyzer(ABC):
    """Optional Layer 2: a local, pretrained manipulation/synthetic-image
    detection model, if one is ever added. No implementation of this
    interface ships in this phase -- see NullModelAnalyzer and
    Settings.digital_integrity_model_analysis_enabled."""

    @abstractmethod
    def is_available(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def analyze(self, context: EvidenceContext) -> ModelObservation | None:
        raise NotImplementedError


class NullModelAnalyzer(DigitalIntegrityModelAnalyzer):
    """The only analyzer registered by default. Always unavailable, so the
    Layer 1 forensic/metadata baseline below is exactly what every result in
    this build reflects -- there is no hidden model behavior."""

    def is_available(self) -> bool:
        return False

    def analyze(self, context: EvidenceContext) -> ModelObservation | None:
        return None


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _normalize(value: float, low: float, high: float) -> float:
    if high <= low:
        return 0.0
    return _clamp01((value - low) / (high - low))


class DigitalEvidenceIntegritySignal(BaseSignal):
    name = SIGNAL_NAME

    def __init__(self, settings: Settings, model_analyzer: DigitalIntegrityModelAnalyzer | None = None):
        self.settings = settings
        self.version = settings.digital_integrity_model_version
        self.model_analyzer = model_analyzer or NullModelAnalyzer()

    def analyze(self, context: EvidenceContext) -> SignalResult:
        try:
            return self._analyze(context)
        except Exception as exc:  # noqa: BLE001 -- a broken signal must report ERROR, not crash
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=DigitalIntegrityStatus.ERROR,
                explanation=(
                    "Digital-evidence-integrity analysis failed unexpectedly while "
                    f"processing this image ({exc.__class__.__name__}). No integrity "
                    "result is available for this evidence."
                ),
                raw_signals={"error_type": exc.__class__.__name__},
                model_version=self.version,
            )

    def _analyze(self, context: EvidenceContext) -> SignalResult:
        settings = self.settings
        validated = context.validated_image
        width, height = validated.width, validated.height

        if min(width, height) < settings.digital_integrity_min_dimension_px:
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=DigitalIntegrityStatus.INSUFFICIENT_EVIDENCE,
                explanation=(
                    f"Image is {width}x{height}px, below the "
                    f"{settings.digital_integrity_min_dimension_px}px minimum this "
                    "signal's grid-based forensic indicators need to compute a "
                    "reliable per-region comparison. No integrity result is produced "
                    "rather than guessing. This is not, by itself, evidence of "
                    "anything about the claim."
                ),
                raw_signals={"width": width, "height": height},
                model_version=self.version,
            )

        rgb_image = context.preprocessed.rgb_image
        grid_size = settings.digital_integrity_grid_size

        ela = compute_ela_indicators(
            rgb_image, quality=settings.digital_integrity_ela_quality, grid_size=grid_size
        )
        noise = compute_noise_consistency_indicators(
            context.preprocessed.grayscale_array, grid_size=grid_size
        )
        quantization = compute_quantization_indicators(validated.pil_image)
        metadata = extract_metadata_indicators(validated.pil_image)

        ela_score = (
            _normalize(
                ela.max_deviation_ratio,
                settings.digital_integrity_ela_ratio_low,
                settings.digital_integrity_ela_ratio_high,
            )
            if ela.available and ela.max_deviation_ratio is not None
            else 0.0
        )
        noise_score = (
            _normalize(
                noise.coefficient_of_variation,
                settings.digital_integrity_noise_cv_low,
                settings.digital_integrity_noise_cv_high,
            )
            if noise.available and noise.coefficient_of_variation is not None
            else 0.0
        )
        # Quantization is purely descriptive (see forensic_features.py's
        # module docstring) -- the only thing it can genuinely contribute is
        # flagging that a JPEG-format image has NO quantization table at all,
        # which is unusual for a normally-encoded photo.
        quantization_score = 1.0 if (validated.image_format == "JPEG" and not quantization.available) else 0.0
        metadata_score = (
            1.0 if (metadata.editing_software_detected or metadata.timestamp_inconsistent) else 0.0
        )

        model_observation: ModelObservation | None = None
        model_score = 0.0
        if self.model_analyzer.is_available():
            model_observation = self.model_analyzer.analyze(context)
            if model_observation is not None and model_observation.manipulation_likelihood is not None:
                model_score = _clamp01(model_observation.manipulation_likelihood)

        concern_score = round(
            settings.digital_integrity_ela_weight * ela_score
            + settings.digital_integrity_noise_weight * noise_score
            + settings.digital_integrity_quantization_weight * quantization_score
            + settings.digital_integrity_metadata_weight * metadata_score
            + settings.digital_integrity_model_weight * model_score,
            4,
        )
        concern_score = _clamp01(concern_score)

        raw_signals: dict = {
            "forensic_indicators": {
                "error_level_analysis": ela.as_dict(),
                "noise_consistency": noise.as_dict(),
            },
            "compression_indicators": quantization.as_dict(),
            "metadata_indicators": metadata.as_dict(),
            "model_indicators": (
                {"available": True, "manipulation_likelihood": model_observation.manipulation_likelihood}
                if model_observation is not None
                else {"available": False, "reason": "no_local_model_wired_into_this_build"}
            ),
        }

        disclaimer = (
            "These are classical, genuinely-computed forensic and metadata indicators "
            f"(model_version={self.version}), not a generic AI-image classifier and not "
            "a fraud determination. Thresholds are an engineering baseline derived only "
            "from this project's own controlled test fixtures, not validated against any "
            "real manipulated-evidence dataset. This signal does not establish that the "
            "customer has done anything wrong."
        )

        if concern_score >= settings.digital_integrity_manipulation_threshold:
            status = DigitalIntegrityStatus.MANIPULATION_INDICATORS
            explanation = (
                "The image contains multiple measurable characteristics associated with "
                "possible digital editing or image-integrity anomalies (combined concern "
                f"score {concern_score:.2f}). This warrants additional verification -- it "
                f"does not by itself establish that anything improper occurred. {disclaimer}"
            )
        elif concern_score >= settings.digital_integrity_review_threshold:
            status = DigitalIntegrityStatus.INTEGRITY_REVIEW
            explanation = (
                "The image contains one or more measurable image-integrity indicators "
                f"that warrant additional verification (combined concern score "
                f"{concern_score:.2f}). This signal does not establish customer fraud. "
                f"{disclaimer}"
            )
        else:
            status = DigitalIntegrityStatus.NO_INTEGRITY_CONCERN
            explanation = (
                "No material digital-manipulation or metadata-anomaly indicators were "
                f"found in this image (combined concern score {concern_score:.2f}). This "
                "does not certify the image is authentic or unedited -- it means this "
                f"baseline's specific indicators found nothing notable. {disclaimer}"
            )

        return SignalResult(
            signal_name=self.name,
            signal_value=concern_score,
            signal_status=status,
            explanation=explanation,
            raw_signals=raw_signals,
            model_version=self.version,
        )
