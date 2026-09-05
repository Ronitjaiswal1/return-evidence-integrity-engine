from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import NotFoundError
from app.imaging.validation import sanitize_original_filename, validate_upload
from app.logging_config import get_logger
from app.models.claim import Claim, ClaimStatus
from app.models.evidence import Evidence
from app.storage.file_storage import evidence_file_path, write_atomic

logger = get_logger(__name__)


def upload_evidence(
    db: Session,
    claim: Claim,
    file_bytes: bytes,
    declared_content_type: str | None,
    original_filename: str | None,
    settings: Settings,
) -> Evidence:
    """Validate, preprocess-safe-store, and persist one evidence upload.

    Raises ValidationError (via validate_upload) for any untrusted-input
    problem; the caller/API layer maps that to a 422 response. Nothing here
    trusts the client-supplied filename or content-type as authoritative.
    """
    validated = validate_upload(file_bytes, declared_content_type, settings)

    evidence = Evidence(
        claim_id=claim.id,
        original_filename=sanitize_original_filename(original_filename),
        stored_path="",  # filled in once we know the generated id
        mime_type=f"image/{validated.extension if validated.extension != 'jpg' else 'jpeg'}",
        file_size_bytes=validated.file_size_bytes,
        sha256_hash=validated.sha256_hash,
        width=validated.width,
        height=validated.height,
        image_format=validated.image_format,
        exif_present=validated.exif_present,
    )
    db.add(evidence)
    db.flush()  # assigns evidence.id without committing yet

    dest_path: Path = evidence_file_path(settings.evidence_storage_dir, evidence.id, validated.extension)
    write_atomic(dest_path, file_bytes)
    evidence.stored_path = str(dest_path)

    claim.status = ClaimStatus.EVIDENCE_UPLOADED

    db.commit()
    db.refresh(evidence)

    logger.info(
        "evidence_uploaded evidence_id=%s claim_id=%s sha256=%s size_bytes=%s "
        "dimensions=%sx%s mime_matches_declared=%s",
        evidence.id,
        claim.id,
        evidence.sha256_hash,
        evidence.file_size_bytes,
        evidence.width,
        evidence.height,
        validated.mime_matches_declared,
    )
    return evidence


def get_evidence(db: Session, claim_id: str, evidence_id: str) -> Evidence:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None or evidence.claim_id != claim_id:
        raise NotFoundError(f"Evidence '{evidence_id}' was not found on claim '{claim_id}'.")
    return evidence
