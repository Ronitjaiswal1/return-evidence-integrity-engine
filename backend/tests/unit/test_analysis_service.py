from __future__ import annotations

from io import BytesIO

import pytest

from app.catalog.fixtures import CATALOG_FIXTURES
from app.config import Settings
from app.models.claim import ClaimReasonCategory
from app.schemas.claim import ClaimCreate
from app.services import analysis_service, claim_service, evidence_service
from tests.conftest import make_natural_photo_bytes, make_spliced_photo_bytes, make_structured_image_bytes

_FIXTURES_BY_SKU = {f.sku: f for f in CATALOG_FIXTURES}


def _catalog_image_bytes(sku: str) -> bytes:
    buf = BytesIO()
    _FIXTURES_BY_SKU[sku].image_generator().save(buf, format="JPEG", quality=92)
    return buf.getvalue()


@pytest.fixture()
def db(db_session_factory):
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return Settings(evidence_storage_dir=str(tmp_path / "evidence"))


def _upload(db, settings, order_reference: str, variant: str = "a"):
    claim = claim_service.create_claim(
        db, ClaimCreate(order_reference=order_reference, claim_reason_category=ClaimReasonCategory.DAMAGED)
    )
    data = make_structured_image_bytes(variant=variant)
    evidence = evidence_service.upload_evidence(db, claim, data, "image/jpeg", "photo.jpg", settings)
    return claim, evidence


def _reuse_result(records):
    matches = [r for r in records if r.signal_name == "evidence_reuse"]
    assert matches, "evidence_reuse signal did not run"
    return matches[0]


def _sku_result(records):
    matches = [r for r in records if r.signal_name == "sku_consistency"]
    assert matches, "sku_consistency signal did not run"
    return matches[0]


def _upload_with_sku(db, settings, order_reference: str, product_sku: str | None, image_bytes: bytes):
    claim = claim_service.create_claim(
        db,
        ClaimCreate(
            order_reference=order_reference,
            claim_reason_category=ClaimReasonCategory.NOT_AS_DESCRIBED,
            product_sku=product_sku,
        ),
    )
    evidence = evidence_service.upload_evidence(db, claim, image_bytes, "image/jpeg", "photo.jpg", settings)
    return claim, evidence


def test_upload_computes_and_stores_perceptual_hash(db, settings):
    _, evidence = _upload(db, settings, "ORD-1")
    assert evidence.perceptual_hash
    assert len(evidence.perceptual_hash) == 16


def test_fetch_prior_evidence_excludes_self(db, settings):
    claim_1, evidence_1 = _upload(db, settings, "ORD-A")
    claim_2, evidence_2 = _upload(db, settings, "ORD-B")

    prior_for_1 = analysis_service._fetch_prior_evidence(db, evidence_1.id)
    prior_ids = {p.evidence_id for p in prior_for_1}

    assert evidence_1.id not in prior_ids
    assert evidence_2.id in prior_ids


def test_first_evidence_has_no_prior_match(db, settings):
    claim, evidence = _upload(db, settings, "ORD-FIRST")
    records = analysis_service.run_analysis(db, claim, evidence, settings)
    reuse = _reuse_result(records)
    assert reuse.signal_status == "NO_PRIOR_MATCH"
    assert reuse.signal_value is None


def test_second_similar_evidence_produces_reuse_signal(db, settings):
    claim_1, evidence_1 = _upload(db, settings, "ORD-DUP-1", variant="a")
    analysis_service.run_analysis(db, claim_1, evidence_1, settings)

    claim_2, evidence_2 = _upload(db, settings, "ORD-DUP-2", variant="a")
    records = analysis_service.run_analysis(db, claim_2, evidence_2, settings)

    reuse = _reuse_result(records)
    assert reuse.signal_status in ("HIGH_SIMILARITY_REUSE", "POSSIBLE_REUSE")
    assert reuse.raw_signals["matched_evidence_id"] == evidence_1.id
    assert reuse.raw_signals["matched_same_claim"] is False


def test_unrelated_evidence_produces_no_match(db, settings):
    claim_1, evidence_1 = _upload(db, settings, "ORD-REL-1", variant="a")
    analysis_service.run_analysis(db, claim_1, evidence_1, settings)

    claim_2, evidence_2 = _upload(db, settings, "ORD-REL-2", variant="b")
    records = analysis_service.run_analysis(db, claim_2, evidence_2, settings)

    reuse = _reuse_result(records)
    assert reuse.signal_status == "NO_PRIOR_MATCH"


def test_get_latest_analysis_report_returns_both_signals(db, settings):
    claim, evidence = _upload(db, settings, "ORD-REPORT")
    analysis_service.run_analysis(db, claim, evidence, settings)

    report = analysis_service.get_latest_analysis_report(db, claim.id, evidence.id)
    names = {r.signal_name for r in report}
    assert names == {
        "baseline_evidence_quality",
        "evidence_reuse",
        "sku_consistency",
        "claim_evidence_consistency",
        "digital_evidence_integrity",
    }


def test_rerunning_analysis_reports_only_latest_rows(db, settings):
    claim, evidence = _upload(db, settings, "ORD-RERUN")
    analysis_service.run_analysis(db, claim, evidence, settings)
    second_run = analysis_service.run_analysis(db, claim, evidence, settings)

    report = analysis_service.get_latest_analysis_report(db, claim.id, evidence.id)
    report_ids = {r.id for r in report}
    second_run_ids = {r.id for r in second_run}
    assert report_ids == second_run_ids


# --- SKU consistency, end to end through run_analysis ------------------


def test_correct_product_image_yields_sku_match(db, settings):
    claim, evidence = _upload_with_sku(
        db, settings, "ORD-SKU-MATCH", "DEMO-SHOE-001", _catalog_image_bytes("DEMO-SHOE-001")
    )
    records = analysis_service.run_analysis(db, claim, evidence, settings)

    sku = _sku_result(records)
    assert sku.signal_status == "SKU_MATCH"
    assert sku.raw_signals["claimed_sku"] == "DEMO-SHOE-001"


def test_similar_product_image_yields_sku_review(db, settings):
    # Claimed SKU is the backpack; evidence photo is actually headphones --
    # the two most visually-confusable demo products (see
    # test_product_features.py), empirically landing in the review band.
    claim, evidence = _upload_with_sku(
        db, settings, "ORD-SKU-REVIEW", "DEMO-BACKPACK-001", _catalog_image_bytes("DEMO-HEADPHONES-001")
    )
    records = analysis_service.run_analysis(db, claim, evidence, settings)

    sku = _sku_result(records)
    assert sku.signal_status == "SKU_REVIEW"


def test_clearly_different_product_image_yields_sku_mismatch(db, settings):
    claim, evidence = _upload_with_sku(
        db, settings, "ORD-SKU-MISMATCH", "DEMO-SHOE-001", _catalog_image_bytes("DEMO-COFFEEMAKER-001")
    )
    records = analysis_service.run_analysis(db, claim, evidence, settings)

    sku = _sku_result(records)
    assert sku.signal_status == "SKU_MISMATCH"


def test_unknown_sku_yields_insufficient_evidence(db, settings):
    claim, evidence = _upload_with_sku(
        db, settings, "ORD-SKU-UNKNOWN", "NOT-A-CATALOG-SKU", _catalog_image_bytes("DEMO-SHOE-001")
    )
    records = analysis_service.run_analysis(db, claim, evidence, settings)

    sku = _sku_result(records)
    assert sku.signal_status == "INSUFFICIENT_EVIDENCE"


def test_no_sku_on_claim_yields_insufficient_evidence(db, settings):
    claim, evidence = _upload_with_sku(
        db, settings, "ORD-SKU-NONE", None, _catalog_image_bytes("DEMO-SHOE-001")
    )
    records = analysis_service.run_analysis(db, claim, evidence, settings)

    sku = _sku_result(records)
    assert sku.signal_status == "INSUFFICIENT_EVIDENCE"


def test_catalog_lookup_resolves_product_and_reference(db, settings):
    lookup = analysis_service._lookup_catalog(db, "DEMO-SHOE-001")
    assert lookup.product_found is True
    assert lookup.product_name == "Running Shoe"
    assert lookup.reference_feature_vector is not None
    assert len(lookup.reference_feature_vector) == 48


def test_catalog_lookup_handles_unknown_sku(db, settings):
    lookup = analysis_service._lookup_catalog(db, "NOT-A-CATALOG-SKU")
    assert lookup.product_found is False
    assert lookup.reference_feature_vector is None


def test_catalog_lookup_handles_no_sku(db, settings):
    lookup = analysis_service._lookup_catalog(db, None)
    assert lookup.claimed_sku is None
    assert lookup.product_found is False


# --- Claim/evidence consistency, end to end through run_analysis ------------


def _claim_evidence_result(records):
    matches = [r for r in records if r.signal_name == "claim_evidence_consistency"]
    assert matches, "claim_evidence_consistency signal did not run"
    return matches[0]


def test_damaged_product_with_valid_evidence_is_review_or_consistent(db, settings):
    """No real semantic layer is wired up in this phase, so the honest
    result is CLAIM_REVIEW -- asserted loosely per the task brief's own
    framing ("CLAIM_REVIEW or CLAIM_CONSISTENT depending on actual
    implemented evidence features") rather than pinned to one exact value,
    since a future Layer 2 could legitimately change this."""
    claim, evidence = _upload(db, settings, "ORD-CEC-DAMAGE")
    records = analysis_service.run_analysis(db, claim, evidence, settings)

    result = _claim_evidence_result(records)
    assert result.signal_status in ("CLAIM_REVIEW", "CLAIM_CONSISTENT")
    assert result.raw_signals["claim_category"] == "DAMAGED_PRODUCT"


def test_wrong_product_with_matching_sku_is_claim_consistent(db, settings):
    claim, evidence = _upload_with_sku(
        db, settings, "ORD-CEC-MATCH", "DEMO-SHOE-001", _catalog_image_bytes("DEMO-SHOE-001")
    )
    claim.claim_reason_category = ClaimReasonCategory.WRONG_ITEM
    db.commit()

    records = analysis_service.run_analysis(db, claim, evidence, settings)

    result = _claim_evidence_result(records)
    assert result.signal_status == "CLAIM_CONSISTENT"
    assert result.raw_signals["claim_category"] == "WRONG_PRODUCT"


def test_wrong_product_with_sku_mismatch_is_claim_evidence_mismatch(db, settings):
    claim, evidence = _upload_with_sku(
        db, settings, "ORD-CEC-MISMATCH", "DEMO-SHOE-001", _catalog_image_bytes("DEMO-COFFEEMAKER-001")
    )
    claim.claim_reason_category = ClaimReasonCategory.WRONG_ITEM
    db.commit()

    records = analysis_service.run_analysis(db, claim, evidence, settings)

    result = _claim_evidence_result(records)
    assert result.signal_status == "CLAIM_EVIDENCE_MISMATCH"
    sku_result = next(r for r in records if r.signal_name == "sku_consistency")
    assert sku_result.signal_status == "SKU_MISMATCH"


def test_unknown_other_claim_is_insufficient_evidence(db, settings):
    claim, evidence = _upload(db, settings, "ORD-CEC-OTHER")
    claim.claim_reason_category = ClaimReasonCategory.OTHER
    db.commit()

    records = analysis_service.run_analysis(db, claim, evidence, settings)

    result = _claim_evidence_result(records)
    assert result.signal_status == "INSUFFICIENT_EVIDENCE"
    assert result.signal_value is None


# --- Digital evidence integrity, end to end through run_analysis -----------


def _digital_integrity_result(records):
    matches = [r for r in records if r.signal_name == "digital_evidence_integrity"]
    assert matches, "digital_evidence_integrity signal did not run"
    return matches[0]


def _upload_bytes(db, settings, order_reference: str, image_bytes: bytes):
    claim = claim_service.create_claim(
        db, ClaimCreate(order_reference=order_reference, claim_reason_category=ClaimReasonCategory.DAMAGED)
    )
    evidence = evidence_service.upload_evidence(db, claim, image_bytes, "image/jpeg", "photo.jpg", settings)
    return claim, evidence


def test_normal_photo_yields_no_integrity_concern(db, settings):
    claim, evidence = _upload_bytes(db, settings, "ORD-DEI-NORMAL", make_natural_photo_bytes())
    records = analysis_service.run_analysis(db, claim, evidence, settings)

    result = _digital_integrity_result(records)
    assert result.signal_status == "NO_INTEGRITY_CONCERN"


def test_recompressed_photo_does_not_trigger_manipulation_indicators(db, settings):
    original = make_natural_photo_bytes()
    from io import BytesIO

    from PIL import Image

    image = Image.open(BytesIO(original)).convert("RGB")
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=50)

    claim, evidence = _upload_bytes(db, settings, "ORD-DEI-RECOMPRESS", buf.getvalue())
    records = analysis_service.run_analysis(db, claim, evidence, settings)

    result = _digital_integrity_result(records)
    assert result.signal_status != "MANIPULATION_INDICATORS"


def test_spliced_photo_yields_manipulation_indicators(db, settings):
    claim, evidence = _upload_bytes(db, settings, "ORD-DEI-SPLICED", make_spliced_photo_bytes())
    records = analysis_service.run_analysis(db, claim, evidence, settings)

    result = _digital_integrity_result(records)
    assert result.signal_status == "MANIPULATION_INDICATORS"
    assert result.signal_value is not None


def test_low_quality_photo_yields_insufficient_evidence(db, settings):
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (20, 20), (100, 100, 100)).save(buf, format="JPEG")

    claim, evidence = _upload_bytes(db, settings, "ORD-DEI-TINY", buf.getvalue())
    records = analysis_service.run_analysis(db, claim, evidence, settings)

    result = _digital_integrity_result(records)
    assert result.signal_status == "INSUFFICIENT_EVIDENCE"
    assert result.signal_value is None
