from __future__ import annotations

import pytest

from app.config import Settings
from app.models.claim import ClaimReasonCategory
from app.schemas.claim import ClaimCreate
from app.services import analysis_service, claim_service, evidence_service
from tests.conftest import make_structured_image_bytes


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
    assert names == {"baseline_evidence_quality", "evidence_reuse"}


def test_rerunning_analysis_reports_only_latest_rows(db, settings):
    claim, evidence = _upload(db, settings, "ORD-RERUN")
    analysis_service.run_analysis(db, claim, evidence, settings)
    second_run = analysis_service.run_analysis(db, claim, evidence, settings)

    report = analysis_service.get_latest_analysis_report(db, claim.id, evidence.id)
    report_ids = {r.id for r in report}
    second_run_ids = {r.id for r in second_run}
    assert report_ids == second_run_ids
