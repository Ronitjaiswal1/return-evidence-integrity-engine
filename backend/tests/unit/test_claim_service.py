from __future__ import annotations

import pytest

from app.errors import NotFoundError
from app.models.claim import ClaimReasonCategory, ClaimStatus
from app.schemas.claim import ClaimCreate
from app.services import claim_service


@pytest.fixture()
def db(db_session_factory):
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


def test_create_claim_persists_and_defaults_status(db):
    claim = claim_service.create_claim(
        db,
        ClaimCreate(order_reference="ORD-1", claim_reason_category=ClaimReasonCategory.DAMAGED),
    )
    assert claim.id
    assert claim.status == ClaimStatus.CREATED
    assert claim.order_reference == "ORD-1"


def test_get_claim_found(db):
    created = claim_service.create_claim(db, ClaimCreate(order_reference="ORD-2"))
    fetched = claim_service.get_claim(db, created.id)
    assert fetched.id == created.id


def test_get_claim_not_found_raises(db):
    with pytest.raises(NotFoundError):
        claim_service.get_claim(db, "does-not-exist")


def test_list_claims_orders_newest_first(db):
    first = claim_service.create_claim(db, ClaimCreate(order_reference="ORD-A"))
    second = claim_service.create_claim(db, ClaimCreate(order_reference="ORD-B"))
    claims = claim_service.list_claims(db)
    ids = [c.id for c in claims]
    assert ids.index(second.id) < ids.index(first.id)
