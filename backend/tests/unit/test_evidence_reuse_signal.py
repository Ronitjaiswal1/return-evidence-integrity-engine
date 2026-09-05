from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO

from PIL import Image

from app.config import Settings
from app.imaging.perceptual_hash import compute_phash
from app.imaging.preprocessing import preprocess_image
from app.imaging.validation import validate_upload
from app.signals.base import EvidenceContext, PriorEvidenceRecord
from app.signals.evidence_reuse import EvidenceReuseSignal, ReuseStatus
from tests.conftest import make_structured_image


def _context(settings: Settings, image_bytes: bytes, prior_evidence=()) -> EvidenceContext:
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


def _record(evidence_id: str, claim_id: str, sha256_hash: str, perceptual_hash: str) -> PriorEvidenceRecord:
    return PriorEvidenceRecord(
        evidence_id=evidence_id,
        claim_id=claim_id,
        sha256_hash=sha256_hash,
        perceptual_hash=perceptual_hash,
        created_at=datetime.now(timezone.utc),
    )


def _jpeg_bytes(image: Image.Image, quality: int = 90) -> bytes:
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def test_no_candidates_means_no_prior_match(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = EvidenceReuseSignal(settings)
    data = _jpeg_bytes(make_structured_image("a"))

    result = signal.analyze(_context(settings, data, prior_evidence=()))

    assert result.signal_status == ReuseStatus.NO_PRIOR_MATCH
    assert result.signal_value is None
    assert "fraud detected" not in result.explanation.lower()


def test_exact_duplicate_bytes_is_high_similarity_reuse(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = EvidenceReuseSignal(settings)
    data = _jpeg_bytes(make_structured_image("a"))
    validated = validate_upload(data, "image/jpeg", settings)

    prior = [_record("ev-1", "claim-1", validated.sha256_hash, "0" * 16)]
    context = _context(settings, data, prior_evidence=prior)

    result = signal.analyze(context)

    assert result.signal_status == ReuseStatus.HIGH_SIMILARITY_REUSE
    assert result.signal_value == 1.0
    assert result.raw_signals["sha256_exact_match"] is True
    assert result.raw_signals["matched_evidence_id"] == "ev-1"
    assert result.raw_signals["matched_claim_id"] == "claim-1"
    lowered = result.explanation.lower()
    # Scientific-integrity rule (see task brief section 6): never assert
    # fraud outright. Every mention of "fraud" in the explanation must be
    # part of an explicit hedge/negation, never a bare claim.
    forbidden_phrases = ["fraud detected", "fraud probability", "% fraud", "customer = fraudster"]
    for phrase in forbidden_phrases:
        assert phrase not in lowered
    assert "not a fraud determination" in lowered
    assert "did anything wrong" in lowered


def test_near_duplicate_recompressed_is_flagged(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = EvidenceReuseSignal(settings)

    original = make_structured_image("a")
    original_bytes = _jpeg_bytes(original, quality=95)
    recompressed_bytes = _jpeg_bytes(original, quality=25)

    original_validated = validate_upload(original_bytes, "image/jpeg", settings)
    original_phash = compute_phash(original_validated.pil_image, hash_size=settings.reuse_hash_size)

    prior = [_record("ev-orig", "claim-orig", original_validated.sha256_hash, original_phash)]
    context = _context(settings, recompressed_bytes, prior_evidence=prior)

    result = signal.analyze(context)

    # Different bytes (different sha256, different quality) but visually the
    # same image -- should be caught as high similarity via pHash, not missed.
    assert result.signal_status in (ReuseStatus.HIGH_SIMILARITY_REUSE, ReuseStatus.POSSIBLE_REUSE)
    assert result.raw_signals["sha256_exact_match"] is False
    assert result.signal_value is not None and result.signal_value > 0.7


def test_unrelated_image_produces_no_match(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = EvidenceReuseSignal(settings)

    other_image = make_structured_image("b")
    other_bytes = _jpeg_bytes(other_image)
    other_validated = validate_upload(other_bytes, "image/jpeg", settings)
    other_phash = compute_phash(other_validated.pil_image, hash_size=settings.reuse_hash_size)

    prior = [_record("ev-other", "claim-other", other_validated.sha256_hash, other_phash)]

    current_bytes = _jpeg_bytes(make_structured_image("a"))
    context = _context(settings, current_bytes, prior_evidence=prior)

    result = signal.analyze(context)

    assert result.signal_status == ReuseStatus.NO_PRIOR_MATCH
    assert result.signal_value is not None  # a real comparison was made and reported
    assert result.raw_signals["candidates_compared"] == 1


def test_self_match_is_excluded_by_construction(tmp_path):
    """The signal itself never receives its own evidence in the candidate
    pool -- self-exclusion is the service layer's job (see
    test_analysis_service.py) -- but this confirms an empty/self-free pool
    never fabricates a match against nothing."""
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = EvidenceReuseSignal(settings)
    data = _jpeg_bytes(make_structured_image("a"))

    result = signal.analyze(_context(settings, data, prior_evidence=()))

    assert result.signal_status == ReuseStatus.NO_PRIOR_MATCH
    assert result.raw_signals["candidates_compared"] == 0


def test_best_match_chosen_among_multiple_candidates(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = EvidenceReuseSignal(settings)

    current_bytes = _jpeg_bytes(make_structured_image("a"))
    current_validated = validate_upload(current_bytes, "image/jpeg", settings)

    unrelated_validated = validate_upload(_jpeg_bytes(make_structured_image("b")), "image/jpeg", settings)
    unrelated_phash = compute_phash(unrelated_validated.pil_image, hash_size=settings.reuse_hash_size)

    prior = [
        _record("ev-far", "claim-far", unrelated_validated.sha256_hash, unrelated_phash),
        _record("ev-exact", "claim-exact", current_validated.sha256_hash, current_validated.sha256_hash[:16]),
    ]
    context = _context(settings, current_bytes, prior_evidence=prior)

    result = signal.analyze(context)

    assert result.signal_status == ReuseStatus.HIGH_SIMILARITY_REUSE
    assert result.raw_signals["matched_evidence_id"] == "ev-exact"


def test_no_internal_paths_leaked_in_raw_signals(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = EvidenceReuseSignal(settings)
    data = _jpeg_bytes(make_structured_image("a"))
    validated = validate_upload(data, "image/jpeg", settings)
    prior = [_record("ev-1", "claim-1", validated.sha256_hash, "abc123")]

    result = signal.analyze(_context(settings, data, prior_evidence=prior))

    serialized = str(result.raw_signals)
    assert str(tmp_path) not in serialized
    assert "stored_path" not in result.raw_signals
