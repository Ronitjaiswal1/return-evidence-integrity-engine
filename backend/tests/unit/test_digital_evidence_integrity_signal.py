from __future__ import annotations

from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from app.config import Settings
from app.imaging.preprocessing import preprocess_image
from app.imaging.validation import validate_upload
from app.signals.base import EvidenceContext
from app.signals.digital_evidence_integrity import (
    DigitalEvidenceIntegritySignal,
    DigitalIntegrityModelAnalyzer,
    ModelObservation,
    NullModelAnalyzer,
)


def _natural_photo_bytes(width=400, height=300, seed=1, quality=85) -> bytes:
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width]
    base = xx / width * 120 + yy / height * 80 + 40
    noise = rng.normal(0, 8, size=(height, width))
    channel_noise = rng.normal(0, 6, size=(height, width, 3))
    arr = np.clip(base[..., None] + noise[..., None] + channel_noise, 0, 255).astype(np.uint8)
    buf = BytesIO()
    Image.fromarray(arr, "RGB").save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _recompress(original_bytes: bytes, quality: int) -> bytes:
    image = Image.open(BytesIO(original_bytes)).convert("RGB")
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _spliced_photo_bytes(width=400, height=300, final_quality=85) -> bytes:
    rng = np.random.default_rng(1)
    yy, xx = np.mgrid[0:height, 0:width]
    base = xx / width * 120 + yy / height * 80 + 40
    noise = rng.normal(0, 8, size=(height, width))
    bg_arr = np.clip(base[..., None] + noise[..., None] + rng.normal(0, 6, size=(height, width, 3)), 0, 255).astype(
        np.uint8
    )
    background = Image.fromarray(bg_arr, "RGB")

    rng2 = np.random.default_rng(2)
    noise2 = rng2.normal(0, 8, size=(height, width))
    patch_arr = np.clip(base[..., None] + noise2[..., None] + rng2.normal(0, 6, size=(height, width, 3)), 0, 255).astype(
        np.uint8
    )
    patch_source = Image.fromarray(patch_arr, "RGB")
    buf = BytesIO()
    patch_source.save(buf, format="JPEG", quality=15)
    buf.seek(0)
    precompressed_patch = Image.open(buf).convert("RGB")

    composite = background.copy()
    composite.paste(precompressed_patch.crop((50, 50, 150, 150)), (200, 150))
    out = BytesIO()
    composite.save(out, format="JPEG", quality=final_quality)
    return out.getvalue()


def _tiny_image_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (20, 20), (100, 100, 100)).save(buf, format="JPEG")
    return buf.getvalue()


def _make_context(image_bytes: bytes, settings: Settings) -> EvidenceContext:
    validated = validate_upload(image_bytes, "image/jpeg", settings)
    preprocessed = preprocess_image(validated.pil_image, settings)
    return EvidenceContext(
        validated_image=validated,
        preprocessed=preprocessed,
        claim_reason_category="DAMAGED",
        claim_reason_text=None,
        evidence_id="evidence-1",
        claim_id="claim-1",
    )


@pytest.fixture()
def settings() -> Settings:
    return Settings()


# --- Fixture A: normal photograph -----------------------------------------


def test_normal_photograph_is_no_integrity_concern(settings):
    context = _make_context(_natural_photo_bytes(), settings)
    result = DigitalEvidenceIntegritySignal(settings).analyze(context)

    assert result.signal_status == "NO_INTEGRITY_CONCERN"
    assert result.signal_value is not None
    assert result.signal_value < settings.digital_integrity_review_threshold


# --- Fixture B: recompressed image -----------------------------------------


def test_uniformly_recompressed_image_is_reproducible_and_not_flagged_as_manipulation(settings):
    """Do not automatically call recompression malicious: a single, global
    recompression with no local editing must not reach MANIPULATION_INDICATORS,
    and the result must be deterministic for the same input."""
    original = _natural_photo_bytes()
    recompressed = _recompress(original, quality=50)

    context = _make_context(recompressed, settings)
    first = DigitalEvidenceIntegritySignal(settings).analyze(context)
    second = DigitalEvidenceIntegritySignal(settings).analyze(_make_context(recompressed, settings))

    assert first.signal_status != "MANIPULATION_INDICATORS"
    assert first.signal_status == second.signal_status
    assert first.signal_value == second.signal_value


# --- Fixture C: controlled digitally-modified image -------------------------


def test_spliced_region_produces_measurable_change_in_forensic_indicators(settings):
    normal_context = _make_context(_natural_photo_bytes(), settings)
    spliced_context = _make_context(_spliced_photo_bytes(), settings)

    normal_result = DigitalEvidenceIntegritySignal(settings).analyze(normal_context)
    spliced_result = DigitalEvidenceIntegritySignal(settings).analyze(spliced_context)

    normal_ela = normal_result.raw_signals["forensic_indicators"]["error_level_analysis"]
    spliced_ela = spliced_result.raw_signals["forensic_indicators"]["error_level_analysis"]
    assert spliced_ela["max_deviation_ratio"] > normal_ela["max_deviation_ratio"]
    assert spliced_result.signal_value > normal_result.signal_value


def test_spliced_region_reaches_manipulation_indicators_status(settings):
    """The one status this signal reserves for multiple corroborating
    indicators together -- verified as an actual outcome on a controlled
    fixture, not just a possibility described in prose."""
    context = _make_context(_spliced_photo_bytes(), settings)
    result = DigitalEvidenceIntegritySignal(settings).analyze(context)

    assert result.signal_status == "MANIPULATION_INDICATORS"


def test_manipulation_indicators_explanation_never_states_fraud_outright(settings):
    context = _make_context(_spliced_photo_bytes(), settings)
    result = DigitalEvidenceIntegritySignal(settings).analyze(context)

    lowered = result.explanation.lower()
    for phrase in (
        "fraud detected",
        "fraud probability",
        "% fraud",
        "customer = fraudster",
        "customer is fraudulent",
        "this is a fraudulent return",
        "confirmed fraud",
        "customer fabricated",
        "malicious customer",
    ):
        assert phrase not in lowered
    assert "does not by itself establish" in lowered or "does not establish" in lowered


# --- Fixture D: low-quality / insufficient evidence -------------------------


def test_undersized_image_is_insufficient_evidence(settings):
    context = _make_context(_tiny_image_bytes(), settings)
    result = DigitalEvidenceIntegritySignal(settings).analyze(context)

    assert result.signal_status == "INSUFFICIENT_EVIDENCE"
    assert result.signal_value is None


# --- Status classification / thresholds -------------------------------------


def test_single_weak_indicator_alone_cannot_reach_manipulation_indicators(settings):
    """Regression guard for the "no fake single-heuristic detector" rule:
    an image with only a metadata anomaly and nothing else must not, on its
    own, reach the strongest status."""
    image_bytes = _natural_photo_bytes()
    image = Image.open(BytesIO(image_bytes))
    exif = image.getexif()
    exif[0x0131] = "Adobe Photoshop 24.0"
    buf = BytesIO()
    image.convert("RGB").save(buf, format="JPEG", exif=exif)

    context = _make_context(buf.getvalue(), settings)
    result = DigitalEvidenceIntegritySignal(settings).analyze(context)

    assert result.signal_status != "MANIPULATION_INDICATORS"


def test_missing_exif_alone_never_elevates_status(settings):
    context = _make_context(_natural_photo_bytes(), settings)
    result = DigitalEvidenceIntegritySignal(settings).analyze(context)

    assert result.raw_signals["metadata_indicators"]["exif_present"] is False
    assert result.signal_status == "NO_INTEGRITY_CONCERN"


def test_deterministic_for_fixed_input(settings):
    image_bytes = _natural_photo_bytes()
    first = DigitalEvidenceIntegritySignal(settings).analyze(_make_context(image_bytes, settings))
    second = DigitalEvidenceIntegritySignal(settings).analyze(_make_context(image_bytes, settings))

    assert first.signal_status == second.signal_status
    assert first.signal_value == second.signal_value


# --- Error handling ----------------------------------------------------------


def test_unexpected_exception_returns_error_status(settings, monkeypatch):
    import app.signals.digital_evidence_integrity as module

    def _boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(module, "compute_ela_indicators", _boom)

    context = _make_context(_natural_photo_bytes(), settings)
    result = DigitalEvidenceIntegritySignal(settings).analyze(context)

    assert result.signal_status == "ERROR"
    assert result.signal_value is None


# --- Optional Layer 2 model interface (no real model ships) -----------------


def test_null_model_analyzer_is_always_unavailable():
    analyzer = NullModelAnalyzer()
    assert analyzer.is_available() is False
    assert analyzer.analyze(None) is None  # type: ignore[arg-type]


class _StubModelAnalyzer(DigitalIntegrityModelAnalyzer):
    def __init__(self, likelihood: float):
        self._likelihood = likelihood

    def is_available(self) -> bool:
        return True

    def analyze(self, context) -> ModelObservation | None:
        return ModelObservation(manipulation_likelihood=self._likelihood, notes="stub analyzer for testing")


def test_available_model_analyzer_contributes_to_concern_score(settings):
    context = _make_context(_natural_photo_bytes(), settings)

    without_model = DigitalEvidenceIntegritySignal(settings).analyze(context)
    with_model = DigitalEvidenceIntegritySignal(settings, model_analyzer=_StubModelAnalyzer(1.0)).analyze(
        _make_context(_natural_photo_bytes(), settings)
    )

    assert with_model.signal_value > without_model.signal_value
    assert with_model.raw_signals["model_indicators"]["available"] is True
    assert with_model.raw_signals["model_indicators"]["manipulation_likelihood"] == 1.0


def test_unavailable_model_analyzer_is_never_called(settings):
    class _ExplodingAnalyzer(DigitalIntegrityModelAnalyzer):
        def is_available(self) -> bool:
            return False

        def analyze(self, context):
            raise AssertionError("should never be called when unavailable")

    context = _make_context(_natural_photo_bytes(), settings)
    result = DigitalEvidenceIntegritySignal(settings, model_analyzer=_ExplodingAnalyzer()).analyze(context)

    assert result.signal_status in ("NO_INTEGRITY_CONCERN", "INTEGRITY_REVIEW", "MANIPULATION_INDICATORS")
    assert result.raw_signals["model_indicators"]["available"] is False
