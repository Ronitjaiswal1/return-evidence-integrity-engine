from __future__ import annotations

from pathlib import Path

import pytest

from app.config import Settings
from app.errors import NotFoundError, ValidationError
from app.models.claim import ClaimStatus
from app.schemas.claim import ClaimCreate
from app.services import claim_service, evidence_service
from tests.conftest import make_image_bytes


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


def test_upload_evidence_persists_file_and_metadata(db, settings):
    claim = claim_service.create_claim(db, ClaimCreate(order_reference="ORD-1"))
    data = make_image_bytes(width=300, height=200, fmt="JPEG")

    evidence = evidence_service.upload_evidence(
        db, claim, data, "image/jpeg", "../evil/photo.jpg", settings
    )

    assert evidence.id
    # Only the basename is kept as display metadata; the directory
    # components a hostile client might send are discarded entirely.
    assert evidence.original_filename == "photo.jpg"
    assert evidence.width == 300
    assert evidence.height == 200
    assert Path(evidence.stored_path).exists()
    assert Path(evidence.stored_path).read_bytes() == data
    assert claim.status == ClaimStatus.EVIDENCE_UPLOADED


def test_upload_evidence_rejects_corrupt_file(db, settings):
    claim = claim_service.create_claim(db, ClaimCreate(order_reference="ORD-2"))
    with pytest.raises(ValidationError):
        evidence_service.upload_evidence(db, claim, b"garbage", "image/jpeg", "x.jpg", settings)


def test_get_evidence_scoped_to_claim(db, settings):
    claim_a = claim_service.create_claim(db, ClaimCreate(order_reference="ORD-A"))
    claim_b = claim_service.create_claim(db, ClaimCreate(order_reference="ORD-B"))
    data = make_image_bytes()
    evidence = evidence_service.upload_evidence(db, claim_a, data, "image/jpeg", "a.jpg", settings)

    # Fetching evidence via the wrong claim id must not leak it.
    with pytest.raises(NotFoundError):
        evidence_service.get_evidence(db, claim_b.id, evidence.id)

    found = evidence_service.get_evidence(db, claim_a.id, evidence.id)
    assert found.id == evidence.id


def test_stored_filename_is_never_client_controlled(db, settings):
    claim = claim_service.create_claim(db, ClaimCreate(order_reference="ORD-3"))
    data = make_image_bytes()
    evidence = evidence_service.upload_evidence(
        db, claim, data, "image/jpeg", "../../../etc/passwd.jpg", settings
    )
    stored = Path(evidence.stored_path)
    # The stored path must be inside the configured storage dir and named by
    # the generated evidence id, never by attacker-controlled input.
    assert stored.parent == Path(settings.evidence_storage_dir).resolve()
    assert stored.stem == evidence.id
