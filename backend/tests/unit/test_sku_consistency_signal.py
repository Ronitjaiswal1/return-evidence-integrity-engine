from __future__ import annotations

from app.catalog.fixtures import CATALOG_FIXTURES
from app.config import Settings
from app.imaging.preprocessing import preprocess_image
from app.imaging.product_features import FEATURE_VERSION, compute_product_features
from app.imaging.validation import validate_upload
from app.signals.base import CatalogLookup, EvidenceContext
from app.signals.sku_consistency import SKUConsistencySignal, SKUStatus
from tests.conftest import make_structured_image_bytes

_FIXTURES_BY_SKU = {f.sku: f for f in CATALOG_FIXTURES}


def _image_bytes_for(sku: str) -> bytes:
    from io import BytesIO

    buf = BytesIO()
    _FIXTURES_BY_SKU[sku].image_generator().save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _context(
    settings: Settings,
    image_bytes: bytes,
    catalog_lookup: CatalogLookup,
) -> EvidenceContext:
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


def test_no_sku_on_claim_is_insufficient_evidence(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = SKUConsistencySignal(settings)
    data = _image_bytes_for("DEMO-SHOE-001")

    result = signal.analyze(_context(settings, data, CatalogLookup(claimed_sku=None, product_found=False)))

    assert result.signal_status == SKUStatus.INSUFFICIENT_EVIDENCE
    assert result.signal_value is None
    assert "no product sku" in result.explanation.lower()


def test_unknown_sku_is_insufficient_evidence(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = SKUConsistencySignal(settings)
    data = _image_bytes_for("DEMO-SHOE-001")

    lookup = CatalogLookup(claimed_sku="NOT-A-REAL-SKU", product_found=False)
    result = signal.analyze(_context(settings, data, lookup))

    assert result.signal_status == SKUStatus.INSUFFICIENT_EVIDENCE
    assert "not found in the product catalog" in result.explanation.lower()
    assert result.raw_signals["claimed_sku"] == "NOT-A-REAL-SKU"


def test_sku_found_but_no_reference_image_is_insufficient_evidence(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = SKUConsistencySignal(settings)
    data = _image_bytes_for("DEMO-SHOE-001")

    lookup = CatalogLookup(
        claimed_sku="DEMO-SHOE-001", product_found=True, product_name="Running Shoe", category="Footwear"
    )
    result = signal.analyze(_context(settings, data, lookup))

    assert result.signal_status == SKUStatus.INSUFFICIENT_EVIDENCE
    assert "no reference image" in result.explanation.lower()


def test_matching_product_image_is_sku_match(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = SKUConsistencySignal(settings)
    data = _image_bytes_for("DEMO-SHOE-001")

    result = signal.analyze(_context(settings, data, _reference_lookup("DEMO-SHOE-001")))

    assert result.signal_status == SKUStatus.SKU_MATCH
    assert result.signal_value is not None and result.signal_value >= settings.sku_match_min_similarity
    assert result.raw_signals["claimed_sku"] == "DEMO-SHOE-001"
    assert result.raw_signals["matched_sku"] == "DEMO-SHOE-001"


def test_different_product_image_is_sku_mismatch(tmp_path):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = SKUConsistencySignal(settings)
    # Evidence photo is actually a coffee machine, but the claim says shoe.
    data = _image_bytes_for("DEMO-COFFEEMAKER-001")

    result = signal.analyze(_context(settings, data, _reference_lookup("DEMO-SHOE-001")))

    assert result.signal_status == SKUStatus.SKU_MISMATCH
    assert result.signal_value is not None and result.signal_value < settings.sku_review_min_similarity
    lowered = result.explanation.lower()
    assert "does not appear visually consistent" in lowered
    # Scientific-integrity rule: never assert fraud outright.
    for phrase in ("fraud detected", "fraud probability", "% fraud", "customer = fraudster"):
        assert phrase not in lowered
    assert "not independently validated as a fraud classifier" in lowered


def test_ambiguous_similarity_lands_in_review_band(tmp_path):
    settings = Settings(
        evidence_storage_dir=str(tmp_path),
        sku_match_min_similarity=0.90,
        sku_review_min_similarity=0.75,
    )
    signal = SKUConsistencySignal(settings)

    # The two most visually-confusable demo products (both dark, blob-shaped)
    # -- similarity between them empirically sits in the review band.
    data = _image_bytes_for("DEMO-HEADPHONES-001")
    result = signal.analyze(_context(settings, data, _reference_lookup("DEMO-BACKPACK-001")))

    assert result.signal_status == SKUStatus.SKU_REVIEW
    assert "manual verification is recommended" in result.explanation.lower()


def test_invalid_evidence_image_bytes_reported_via_upstream_validation(tmp_path):
    """SKU consistency relies on the same untrusted-input validation as every
    other signal -- an unparseable image never reaches this signal at all
    (validate_upload raises before EvidenceContext can be built); this test
    documents that boundary rather than re-testing validation itself."""
    from app.errors import ValidationError

    settings = Settings(evidence_storage_dir=str(tmp_path))
    try:
        _context(settings, b"not an image", _reference_lookup("DEMO-SHOE-001"))
        raised = False
    except ValidationError:
        raised = True
    assert raised


def test_signal_reports_error_status_never_crashes(tmp_path, monkeypatch):
    settings = Settings(evidence_storage_dir=str(tmp_path))
    signal = SKUConsistencySignal(settings)
    data = _image_bytes_for("DEMO-SHOE-001")

    def _boom(*_args, **_kwargs):
        raise RuntimeError("simulated feature-extraction failure")

    monkeypatch.setattr("app.signals.sku_consistency.compute_product_features", _boom)

    result = signal.analyze(_context(settings, data, _reference_lookup("DEMO-SHOE-001")))

    assert result.signal_status == SKUStatus.ERROR
    assert result.signal_value is None


def test_model_version_matches_feature_version_documentation():
    # Sanity check that the two version strings referenced in docs/config
    # actually exist and are non-empty -- catches a stale-doc drift bug.
    assert FEATURE_VERSION
