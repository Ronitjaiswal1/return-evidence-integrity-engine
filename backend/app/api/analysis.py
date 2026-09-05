from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_settings
from app.config import Settings
from app.schemas.analysis import AnalysisRead, AnalysisReport
from app.services import analysis_service, claim_service, evidence_service

router = APIRouter(
    prefix="/api/claims/{claim_id}/evidence/{evidence_id}/analysis", tags=["analysis"]
)


@router.post("", response_model=AnalysisReport, status_code=201)
def analyze_evidence(
    claim_id: str,
    evidence_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalysisReport:
    claim = claim_service.get_claim(db, claim_id)
    evidence = evidence_service.get_evidence(db, claim_id, evidence_id)
    results = analysis_service.run_analysis(db, claim, evidence, settings)
    return AnalysisReport(
        claim_id=claim_id,
        evidence_id=evidence_id,
        signals=[AnalysisRead.model_validate(r) for r in results],
    )


@router.get("", response_model=AnalysisReport)
def get_analysis(claim_id: str, evidence_id: str, db: Session = Depends(get_db)) -> AnalysisReport:
    results = analysis_service.get_latest_analysis_report(db, claim_id, evidence_id)
    return AnalysisReport(
        claim_id=claim_id,
        evidence_id=evidence_id,
        signals=[AnalysisRead.model_validate(r) for r in results],
    )
