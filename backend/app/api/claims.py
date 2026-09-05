from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.claim import ClaimCreate, ClaimDetail, ClaimRead
from app.services import claim_service

router = APIRouter(prefix="/api/claims", tags=["claims"])


@router.post("", response_model=ClaimRead, status_code=201)
def create_claim(payload: ClaimCreate, db: Session = Depends(get_db)) -> ClaimRead:
    claim = claim_service.create_claim(db, payload)
    return ClaimRead.model_validate(claim)


@router.get("", response_model=list[ClaimRead])
def list_claims(db: Session = Depends(get_db)) -> list[ClaimRead]:
    claims = claim_service.list_claims(db)
    return [ClaimRead.model_validate(c) for c in claims]


@router.get("/{claim_id}", response_model=ClaimDetail)
def get_claim(claim_id: str, db: Session = Depends(get_db)) -> ClaimDetail:
    claim = claim_service.get_claim(db, claim_id)
    return ClaimDetail.model_validate(claim)
