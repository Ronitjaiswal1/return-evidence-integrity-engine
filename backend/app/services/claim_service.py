from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import NotFoundError
from app.logging_config import get_logger
from app.models.claim import Claim
from app.schemas.claim import ClaimCreate

logger = get_logger(__name__)


def create_claim(db: Session, payload: ClaimCreate, workspace_id: str | None = None) -> Claim:
    claim = Claim(
        order_reference=payload.order_reference,
        claim_reason_category=payload.claim_reason_category,
        claim_reason_text=payload.claim_reason_text,
        product_sku=payload.product_sku,
        claim_value_inr=payload.claim_value_inr,
        workspace_id=workspace_id,
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)
    logger.info("claim_created claim_id=%s order_reference=%s", claim.id, claim.order_reference)
    return claim


def list_claims(db: Session, workspace_id: str | None = None) -> list[Claim]:
    """Claims in one workspace only (None = the default shared workspace)."""
    workspace_filter = (
        Claim.workspace_id.is_(None) if workspace_id is None else Claim.workspace_id == workspace_id
    )
    stmt = select(Claim).where(workspace_filter).order_by(Claim.created_at.desc())
    return list(db.scalars(stmt))


def get_claim(db: Session, claim_id: str) -> Claim:
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise NotFoundError(f"Claim '{claim_id}' was not found.")
    return claim
