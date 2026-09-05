from __future__ import annotations

from app.config import Settings
from app.imaging.preprocessing import preprocess_image
from app.imaging.validation import validate_upload
from app.models.analysis import SignalStatus
from app.signals.base import EvidenceContext
from app.signals.baseline_quality import BaselineEvidenceQualitySignal
from tests.conftest import make_image_bytes


def _context(settings: Settings, data: bytes) -> EvidenceContext:
    validated = validate_upload(data, "image/jpeg", settings)
    preprocessed = preprocess_image(validated.pil_image, settings)
    return EvidenceContext(
        validated_image=validated,
        preprocessed=preprocessed,
        claim_reason_category="DAMAGED",
        claim_reason_text="test",
        evidence_id="test-evidence-id",
        claim_id="test-claim-id",
    )


def test_sharp_high_res_image_scores_higher_than_flat_low_res(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = BaselineEvidenceQualitySignal(settings)

    sharp_data = make_image_bytes(width=800, height=600, fmt="PNG", checker=True)
    flat_data = make_image_bytes(width=800, height=600, fmt="PNG", color=(128, 128, 128))

    sharp_result = signal.analyze(_context(settings, sharp_data))
    flat_result = signal.analyze(_context(settings, flat_data))

    assert sharp_result.signal_status == SignalStatus.BASELINE_ONLY
    assert flat_result.signal_status == SignalStatus.BASELINE_ONLY
    assert sharp_result.signal_value > flat_result.signal_value


def test_low_resolution_image_returns_insufficient_evidence(tmp_path):
    settings = Settings(
        evidence_storage_dir=str(tmp_path),
        min_image_dimension_px=8,
        signal_min_useful_dimension_px=128,
    )
    signal = BaselineEvidenceQualitySignal(settings)
    data = make_image_bytes(width=50, height=50, fmt="PNG")

    result = signal.analyze(_context(settings, data))

    assert result.signal_status == SignalStatus.INSUFFICIENT_EVIDENCE
    assert result.signal_value is None


def test_signal_value_never_fabricated_when_status_is_not_baseline(tmp_path):
    """The core scientific-integrity rule: no numeric score is ever returned
    unless the status says a real analysis was actually completed."""
    settings = Settings(evidence_storage_dir=str(tmp_path), signal_min_useful_dimension_px=999999)
    signal = BaselineEvidenceQualitySignal(settings)
    data = make_image_bytes(width=800, height=600, fmt="PNG")

    result = signal.analyze(_context(settings, data))

    assert result.signal_status == SignalStatus.INSUFFICIENT_EVIDENCE
    assert result.signal_value is None


def test_explanation_never_claims_fraud_detection(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = BaselineEvidenceQualitySignal(settings)
    data = make_image_bytes(width=800, height=600, fmt="PNG", checker=True)

    result = signal.analyze(_context(settings, data))

    lowered = result.explanation.lower()
    assert "fraud" not in lowered or "not" in lowered  # only allowed in a negation
    assert "baseline" in lowered
    assert result.model_version == settings.baseline_model_version
