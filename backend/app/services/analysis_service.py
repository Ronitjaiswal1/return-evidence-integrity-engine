from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import NotFoundError, ValidationError
from app.imaging.preprocessing import preprocess_image
from app.imaging.validation import validate_upload
from app.logging_config import get_logger
from app.models.analysis import AnalysisResult
from app.models.claim import Claim, ClaimStatus
from app.models.evidence import Evidence
from app.signals.baseline_quality import BaselineEvidenceQualitySignal
from app.signals.base import EvidenceContext
from app.storage.file_storage import read_bytes

logger = get_logger(__name__)


def run_analysis(db: Session, claim: Claim, evidence: Evidence, settings: Settings) -> AnalysisResult:
    """Run the (currently single) baseline signal against stored evidence and persist the result.

    Re-validates/re-decodes the stored file rather than trusting the DB
    metadata blindly -- the file on disk is the source of truth, and this
    guards against the (unlikely but possible) case of a corrupted or
    tampered-with stored file.
    """
    from pathlib import Path

    file_bytes = read_bytes(Path(evidence.stored_path))
    try:
        validated = validate_upload(file_bytes, evidence.mime_type, settings)
    except ValidationError as exc:
        # The stored file no longer validates (corrupted on disk, etc). This is
        # a real failure state, not a silently-clean result.
        raise ValidationError(
            f"Stored evidence file for '{evidence.id}' could not be re-validated: {exc.message}"
        ) from exc

    preprocessed = preprocess_image(validated.pil_image, settings)

    context = EvidenceContext(
        validated_image=validated,
        preprocessed=preprocessed,
        claim_reason_category=str(claim.claim_reason_category.value),
        claim_reason_text=claim.claim_reason_text,
    )

    signal = BaselineEvidenceQualitySignal(settings)
    result = signal.analyze(context)

    record = AnalysisResult(
        claim_id=claim.id,
        evidence_id=evidence.id,
        signal_name=result.signal_name,
        signal_value=result.signal_value,
        signal_status=result.signal_status,
        explanation=result.explanation,
        raw_signals=result.raw_signals,
        model_version=result.model_version,
    )
    db.add(record)
    claim.status = ClaimStatus.ANALYZED
    db.commit()
    db.refresh(record)

    logger.info(
        "analysis_completed claim_id=%s evidence_id=%s signal_name=%s "
        "signal_status=%s signal_value=%s",
        claim.id,
        evidence.id,
        record.signal_name,
        record.signal_status,
        record.signal_value,
    )
    return record


def get_latest_analysis(db: Session, claim_id: str, evidence_id: str) -> AnalysisResult:
    stmt = (
        select(AnalysisResult)
        .where(AnalysisResult.claim_id == claim_id, AnalysisResult.evidence_id == evidence_id)
        .order_by(AnalysisResult.analysis_timestamp.desc())
    )
    record = db.scalars(stmt).first()
    if record is None:
        raise NotFoundError(
            f"No analysis has been run yet for evidence '{evidence_id}' on claim '{claim_id}'."
        )
    return record
