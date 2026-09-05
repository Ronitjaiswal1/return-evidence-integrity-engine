from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_settings
from app.config import Settings
from app.schemas.evidence import EvidenceRead
from app.services import claim_service, evidence_service

router = APIRouter(prefix="/api/claims/{claim_id}/evidence", tags=["evidence"])


@router.post("", response_model=EvidenceRead, status_code=201)
async def upload_evidence(
    claim_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvidenceRead:
    claim = claim_service.get_claim(db, claim_id)
    content = await file.read()
    evidence = evidence_service.upload_evidence(
        db, claim, content, file.content_type, file.filename, settings
    )
    return EvidenceRead.model_validate(evidence)


@router.get("/{evidence_id}", response_model=EvidenceRead)
def get_evidence(claim_id: str, evidence_id: str, db: Session = Depends(get_db)) -> EvidenceRead:
    evidence = evidence_service.get_evidence(db, claim_id, evidence_id)
    return EvidenceRead.model_validate(evidence)


@router.get("/{evidence_id}/file")
def get_evidence_file(claim_id: str, evidence_id: str, db: Session = Depends(get_db)) -> FileResponse:
    evidence = evidence_service.get_evidence(db, claim_id, evidence_id)
    return FileResponse(evidence.stored_path, media_type=evidence.mime_type)
