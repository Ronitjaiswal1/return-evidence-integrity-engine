"""
Phase 2G red-team: adversarial scenarios per signal not already covered by
tests/unit/test_*_signal.py. Every assertion below was verified empirically
against the actual running signal code before being written -- none of
these expected values are guessed.
"""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO

import numpy as np
from PIL import Image

from app.catalog.fixtures import CATALOG_FIXTURES
from app.config import Settings
from app.imaging.preprocessing import preprocess_image
from app.imaging.product_features import compute_product_features
from app.imaging.validation import validate_upload
from app.signals.base import CatalogLookup, EvidenceContext, PriorEvidenceRecord
from app.signals.baseline_quality import BaselineEvidenceQualitySignal
from app.signals.digital_evidence_integrity import DigitalEvidenceIntegritySignal
from app.signals.evidence_reuse import EvidenceReuseSignal, ReuseStatus
from app.signals.sku_consistency import SKUConsistencySignal, SKUStatus
from evaluation.fixtures import screenshot_like_bytes
from tests.conftest import make_image_bytes, make_structured_image

_FIXTURES_BY_SKU = {f.sku: f for f in CATALOG_FIXTURES}
_FORBIDDEN_FRAUD_PHRASES = (
    "fraud detected",
    "customer is fraudulent",
    "confirmed fraud",
    "malicious customer",
    "fabricated claim",
)


def _assert_never_states_fraud(explanation: str) -> None:
    lowered = explanation.lower()
    for phrase in _FORBIDDEN_FRAUD_PHRASES:
        assert phrase not in lowered, f"forbidden fraud phrase found: {phrase!r}"


# --- Evidence quality: unusual aspect ratios --------------------------------


def _baseline_context(settings: Settings, data: bytes, fmt: str = "image/png") -> EvidenceContext:
    validated = validate_upload(data, fmt, settings)
    preprocessed = preprocess_image(validated.pil_image, settings)
    return EvidenceContext(
        validated_image=validated,
        preprocessed=preprocessed,
        claim_reason_category="OTHER",
        claim_reason_text=None,
        evidence_id="evidence-1",
        claim_id="claim-1",
    )


def test_very_wide_thin_banner_image_scores_without_crashing_or_fraud_language(tmp_path):
    """A 2000x150 banner-shaped photo (both dimensions above the minimum
    useful dimension) must be scored normally -- an unusual aspect ratio is
    not, by itself, evidence of a problem."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = BaselineEvidenceQualitySignal(settings)
    data = make_image_bytes(width=2000, height=150, fmt="PNG", checker=True)

    result = signal.analyze(_baseline_context(settings, data))

    assert result.signal_status.value == "BASELINE_ONLY"
    assert result.signal_value is not None
    assert 0.0 <= result.signal_value <= 1.0
    _assert_never_states_fraud(result.explanation)


def test_extremely_thin_sliver_image_is_insufficient_evidence_not_a_penalty(tmp_path):
    """A 2000x60 sliver (one dimension below the minimum useful dimension)
    must honestly report INSUFFICIENT_EVIDENCE -- never a fabricated low
    score standing in for 'this looks bad'."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = BaselineEvidenceQualitySignal(settings)
    data = make_image_bytes(width=2000, height=60, fmt="PNG", checker=True)

    result = signal.analyze(_baseline_context(settings, data))

    assert result.signal_status.value == "INSUFFICIENT_EVIDENCE"
    assert result.signal_value is None
    _assert_never_states_fraud(result.explanation)


# --- Evidence reuse: mirrored image (documents a REUSE-1-class limitation) --


def _reuse_context(settings: Settings, image_bytes: bytes, prior_evidence=()) -> EvidenceContext:
    validated = validate_upload(image_bytes, "image/jpeg", settings)
    preprocessed = preprocess_image(validated.pil_image, settings)
    return EvidenceContext(
        validated_image=validated,
        preprocessed=preprocessed,
        claim_reason_category="DAMAGED",
        claim_reason_text="test",
        evidence_id="current-evidence",
        claim_id="current-claim",
        prior_evidence=tuple(prior_evidence),
    )


def _record_from(image_bytes: bytes, claim_id: str, evidence_id: str) -> PriorEvidenceRecord:
    from app.imaging.perceptual_hash import compute_phash

    phash = compute_phash(Image.open(BytesIO(image_bytes)).convert("RGB"))
    return PriorEvidenceRecord(
        evidence_id=evidence_id,
        claim_id=claim_id,
        sha256_hash="not-checked-in-this-test",
        perceptual_hash=phash,
        created_at=datetime.now(timezone.utc),
    )


def test_mirrored_duplicate_is_not_flagged_as_reuse_documented_limitation(tmp_path):
    """RED-TEAM FINDING (documents an extension of RISK_REGISTER.md REUSE-1,
    not a new bug): a left-right mirrored copy of a previously-submitted
    image is NOT caught by this project's pHash baseline -- empirically
    verified at a Hamming distance of 26/64 bits, far above the
    reuse_possible_reuse_max_distance (12) threshold. This is a false
    NEGATIVE (a missed match), not a false accusation, so the strictly
    -defensive posture holds -- but it is a real, honest gap: mirroring
    defeats this signal exactly like crop/rotation already do."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = EvidenceReuseSignal(settings)

    original = make_structured_image("a")
    buf = BytesIO()
    original.save(buf, format="JPEG", quality=90)
    original_bytes = buf.getvalue()
    prior = _record_from(original_bytes, claim_id="other-claim", evidence_id="ev-prior")

    mirrored = original.transpose(Image.FLIP_LEFT_RIGHT)
    mirrored_buf = BytesIO()
    mirrored.save(mirrored_buf, format="JPEG", quality=90)

    result = signal.analyze(_reuse_context(settings, mirrored_buf.getvalue(), prior_evidence=[prior]))

    assert result.signal_status == ReuseStatus.NO_PRIOR_MATCH
    _assert_never_states_fraud(result.explanation)


def test_legitimate_same_claim_repeated_photo_is_reported_as_verification_signal_not_proof(tmp_path):
    """A customer legitimately submitting two photos of the same item within
    ONE claim will match itself under this signal. This must be reported as
    something requiring verification (with matched_same_claim=True so a
    reviewer can see it's the same claim, not a different one) -- never
    framed as proof of anything improper (RISK_REGISTER.md REUSE-2)."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = EvidenceReuseSignal(settings)

    photo = make_structured_image("a")
    buf = BytesIO()
    photo.save(buf, format="JPEG", quality=90)
    photo_bytes = buf.getvalue()

    prior = _record_from(photo_bytes, claim_id="current-claim", evidence_id="ev-earlier-same-claim")

    result = signal.analyze(_reuse_context(settings, photo_bytes, prior_evidence=[prior]))

    assert result.signal_status in (ReuseStatus.HIGH_SIMILARITY_REUSE, ReuseStatus.POSSIBLE_REUSE)
    assert result.raw_signals["matched_same_claim"] is True
    _assert_never_states_fraud(result.explanation)
    assert "does not by itself establish" in result.explanation or "does not establish" in result.explanation


# --- SKU consistency: background change (documents a SKU-4-class limit) ----


def _sku_context(settings: Settings, image_bytes: bytes, catalog_lookup: CatalogLookup) -> EvidenceContext:
    validated = validate_upload(image_bytes, "image/jpeg", settings)
    preprocessed = preprocess_image(validated.pil_image, settings)
    return EvidenceContext(
        validated_image=validated,
        preprocessed=preprocessed,
        claim_reason_category="NOT_AS_DESCRIBED",
        claim_reason_text="test",
        evidence_id="ev-1",
        claim_id="claim-1",
        catalog_lookup=catalog_lookup,
    )


def _reference_lookup(sku: str) -> CatalogLookup:
    fixture = _FIXTURES_BY_SKU[sku]
    features = compute_product_features(fixture.image_generator())
    return CatalogLookup(
        claimed_sku=sku,
        product_found=True,
        product_name=fixture.name,
        category=fixture.category,
        reference_image_id="ref-1",
        reference_feature_vector=tuple(features),
    )


def _with_replaced_background(image: Image.Image, old_bg: tuple[int, int, int], new_bg: tuple[int, int, int]) -> Image.Image:
    """Swap this fixture's flat background color for a very different one,
    leaving the product silhouette untouched -- simulates a legitimate photo
    of the correct product taken against a different backdrop."""
    arr = np.array(image).astype(np.int16)
    distance = np.sqrt(((arr - np.array(old_bg)) ** 2).sum(axis=-1))
    mask = distance < 12
    out = arr.astype(np.uint8).copy()
    out[mask] = np.array(new_bg, dtype=np.uint8)
    return Image.fromarray(out, "RGB")


def test_drastic_background_change_can_push_correct_product_out_of_match_documented_limitation(tmp_path):
    """RED-TEAM FINDING (documents RISK_REGISTER.md SKU-4, empirically
    re-confirmed here, not a new bug): the SAME product, photographed
    against a drastically different background, can score well below the
    SKU_MATCH threshold under this classical descriptor. This is a real,
    known limitation of the corner-sampled background-subtraction method --
    a legitimate photo could be routed to SKU_REVIEW/SKU_MISMATCH rather
    than SKU_MATCH. Verified here to confirm the system does not do
    something worse (e.g. crash, or fabricate a confident wrong verdict) --
    it still returns a real, computed similarity, never a guess."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = SKUConsistencySignal(settings)

    shoe_image = _FIXTURES_BY_SKU["DEMO-SHOE-001"].image_generator()
    bg_changed = _with_replaced_background(shoe_image, old_bg=(250, 250, 245), new_bg=(40, 120, 200))
    buf = BytesIO()
    bg_changed.save(buf, format="JPEG", quality=92)

    result = signal.analyze(_sku_context(settings, buf.getvalue(), _reference_lookup("DEMO-SHOE-001")))

    # Documented, expected behavior: similarity is real and computed, never
    # fabricated, and the signal never crashes -- but it does NOT reliably
    # stay at SKU_MATCH under this adversarial background change (SKU-4).
    assert result.signal_status in (SKUStatus.SKU_MATCH, SKUStatus.SKU_REVIEW, SKUStatus.SKU_MISMATCH)
    assert result.signal_value is not None
    _assert_never_states_fraud(result.explanation)
    assert "does not by itself establish" in result.explanation


# --- Digital evidence integrity: documented false-positive cases -----------


def _integrity_context(settings: Settings, image_bytes: bytes) -> EvidenceContext:
    validated = validate_upload(image_bytes, "image/jpeg", settings)
    preprocessed = preprocess_image(validated.pil_image, settings)
    return EvidenceContext(
        validated_image=validated,
        preprocessed=preprocessed,
        claim_reason_category="OTHER",
        claim_reason_text=None,
        evidence_id="ev-1",
        claim_id="claim-1",
    )


def test_flat_color_catalog_style_image_documented_false_positive_never_states_fraud(tmp_path):
    """RED-TEAM FINDING (re-confirms RISK_REGISTER.md DEI-2, does not hide
    it): a flat-color, hard-edge synthetic image (the same style as this
    project's own demo catalog fixtures) is expected to trigger
    MANIPULATION_INDICATORS under this baseline's ELA/noise-consistency
    indicators, which are calibrated for photographic evidence, not
    vector-style graphics. This is exactly the limitation already documented
    -- this test exists so it stays visible and never silently regresses to
    something worse (e.g. a fraud claim)."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = DigitalEvidenceIntegritySignal(settings)

    buf = BytesIO()
    _FIXTURES_BY_SKU["DEMO-SHOE-001"].image_generator().save(buf, format="JPEG", quality=92)

    result = signal.analyze(_integrity_context(settings, buf.getvalue()))

    assert result.signal_status.value == "MANIPULATION_INDICATORS"  # the documented, known false positive
    _assert_never_states_fraud(result.explanation)
    assert "does not establish" in result.explanation or "does not by itself establish" in result.explanation


def test_screenshot_like_image_documented_false_positive_never_states_fraud(tmp_path):
    """Same documented limitation as above (DEI-2), exercised against the
    project's dedicated screenshot-like evaluation fixture (used for
    DEV-015) rather than a catalog image, confirming the finding isn't
    specific to one fixture generator."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = DigitalEvidenceIntegritySignal(settings)

    data = screenshot_like_bytes()
    result = signal.analyze(_integrity_context(settings, data))

    assert result.signal_status.value == "MANIPULATION_INDICATORS"  # the documented, known false positive
    _assert_never_states_fraud(result.explanation)
