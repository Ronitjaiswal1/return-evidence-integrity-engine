from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.risk_assessment import RiskAssessmentRead
from app.services import economics_service, risk_assessment_service

router = APIRouter(
    prefix="/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment", tags=["risk-assessment"]
)


@router.get("", response_model=RiskAssessmentRead)
def get_risk_assessment(claim_id: str, evidence_id: str, db: Session = Depends(get_db)) -> RiskAssessmentRead:
    """Combine all previously-run signal results into one transparent
    Evidence Integrity Score / tier / recommended action. Requires analysis
    to have already been run for this evidence (`POST .../analysis` first)
    -- same 404 behavior as `GET .../analysis` when it hasn't been.

    The score, tier, action, and economics are always computed server-side
    from persisted signal results and the claim's own recorded value; no
    client input (query param or body) can influence any of them -- this is
    a GET endpoint with no accepted request body at all (see
    RISK_REGISTER.md's Risk Aggregation and economics sections)."""
    assessment = risk_assessment_service.get_risk_assessment(db, claim_id, evidence_id)
    economics = economics_service.get_economics_for_assessment(assessment)
    return RiskAssessmentRead.from_assessment(assessment, economics)
