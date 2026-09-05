from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.risk_assessment import RiskAssessmentRead
from app.services import risk_assessment_service

router = APIRouter(
    prefix="/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment", tags=["risk-assessment"]
)


@router.get("", response_model=RiskAssessmentRead)
def get_risk_assessment(claim_id: str, evidence_id: str, db: Session = Depends(get_db)) -> RiskAssessmentRead:
    """Combine all previously-run signal results into one transparent
    Evidence Integrity Score / tier / recommended action. Requires analysis
    to have already been run for this evidence (`POST .../analysis` first)
    -- same 404 behavior as `GET .../analysis` when it hasn't been.

    The score is always computed server-side from persisted signal results;
    no client input can influence it (see RISK_REGISTER.md's Risk
    Aggregation section)."""
    assessment = risk_assessment_service.get_risk_assessment(db, claim_id, evidence_id)
    return RiskAssessmentRead.from_assessment(assessment)
