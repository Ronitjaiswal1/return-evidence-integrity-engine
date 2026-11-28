from __future__ import annotations

import dataclasses
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import NotFoundError, ValidationError
from app.imaging.perceptual_hash import compute_phash
from app.imaging.preprocessing import preprocess_image
from app.imaging.validation import validate_upload
from app.logging_config import get_logger
from app.models.analysis import AnalysisResult
from app.models.catalog import Product, ProductReferenceImage
from app.models.claim import Claim, ClaimStatus
from app.models.evidence import Evidence
from app.signals.base import (
    BaseSignal,
    CatalogLookup,
    EvidenceContext,
    PriorEvidenceRecord,
    UpstreamSignalSummary,
)
from app.signals.baseline_quality import BaselineEvidenceQualitySignal
from app.signals.claim_evidence_consistency import ClaimEvidenceConsistencySignal
from app.signals.digital_evidence_integrity import DigitalEvidenceIntegritySignal
from app.signals.evidence_reuse import EvidenceReuseSignal
from app.signals.sku_consistency import SKUConsistencySignal
from app.storage.file_storage import read_bytes

logger = get_logger(__name__)

# Ordered registry of implemented signals. This is the one place that knows
# about all signals -- nothing else in this module, the API layer, or the
# frontend needs to change shape to add a future signal here (see
# ARCHITECTURE.md Section 4).
SIGNAL_REGISTRY: list[type[BaseSignal]] = [
    BaselineEvidenceQualitySignal,
    EvidenceReuseSignal,
    SKUConsistencySignal,
    ClaimEvidenceConsistencySignal,
    DigitalEvidenceIntegritySignal,
]

# Signals whose result claim_evidence_consistency needs to reference (see
# EvidenceContext.baseline_quality_result / sku_consistency_result) are
# computed once, up front, in run_analysis -- never recomputed inside the
# main registry loop below.
_PRECOMPUTED_SIGNALS: tuple[type[BaseSignal], ...] = (
    BaselineEvidenceQualitySignal,
    SKUConsistencySignal,
)


def _fetch_prior_evidence(
    db: Session, current_evidence_id: str, workspace_id: str | None = None
) -> list[PriorEvidenceRecord]:
    """All previously indexed evidence in the same workspace, except the
    evidence being analyzed now.

    Deliberately workspace-wide (not scoped to one claim) so that reuse
    across different claims, the fraud-relevant case, is detected, not just
    reuse within a single claim's own photos. The `matched_same_claim` flag
    in the signal's raw_signals lets callers distinguish the two cases.
    `workspace_id=None` is the default shared workspace, which is every
    claim created without an `X-Workspace-Id` header (see app.models.claim).

    Only non-sensitive comparison fields are selected -- no filenames, no
    stored_path, no customer data -- consistent with the "minimum necessary
    metadata" requirement for this signal.
    """
    workspace_filter = (
        Claim.workspace_id.is_(None) if workspace_id is None else Claim.workspace_id == workspace_id
    )
    stmt = (
        select(Evidence)
        .join(Claim, Evidence.claim_id == Claim.id)
        .where(
            Evidence.id != current_evidence_id,
            Evidence.perceptual_hash.is_not(None),
            workspace_filter,
        )
    )
    rows = db.scalars(stmt).all()
    return [
        PriorEvidenceRecord(
            evidence_id=row.id,
            claim_id=row.claim_id,
            sha256_hash=row.sha256_hash,
            perceptual_hash=row.perceptual_hash,
            created_at=row.uploaded_at,
        )
        for row in rows
    ]


def _lookup_catalog(db: Session, claimed_sku: str | None) -> CatalogLookup:
    """Resolve a claim's product_sku against the demo catalog.

    MVP reference-image selection policy: the earliest-created reference
    image for the SKU. The schema (ProductReferenceImage is its own table,
    one-to-many from Product) already supports multiple reference images
    per SKU; only the *selection policy* is single-image for now -- a
    documented, narrow choice, not a schema limitation.
    """
    if not claimed_sku:
        return CatalogLookup(claimed_sku=None, product_found=False)

    product = db.get(Product, claimed_sku)
    if product is None:
        return CatalogLookup(claimed_sku=claimed_sku, product_found=False)

    stmt = (
        select(ProductReferenceImage)
        .where(ProductReferenceImage.sku == claimed_sku)
        .order_by(ProductReferenceImage.created_at.asc())
    )
    reference = db.scalars(stmt).first()
    if reference is None:
        return CatalogLookup(
            claimed_sku=claimed_sku,
            product_found=True,
            product_name=product.name,
            category=product.category,
        )

    return CatalogLookup(
        claimed_sku=claimed_sku,
        product_found=True,
        product_name=product.name,
        category=product.category,
        reference_image_id=reference.id,
        reference_feature_vector=tuple(reference.feature_vector),
    )


def run_analysis(db: Session, claim: Claim, evidence: Evidence, settings: Settings) -> list[AnalysisResult]:
    """Run every registered signal against stored evidence and persist one
    AnalysisResult row per signal.

    Re-validates/re-decodes the stored file rather than trusting the DB
    metadata blindly -- the file on disk is the source of truth, and this
    guards against the (unlikely but possible) case of a corrupted or
    tampered-with stored file.
    """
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

    # The perceptual hash should already be on the Evidence row (computed at
    # upload time -- see evidence_service.upload_evidence). Recomputing it
    # here as a fallback only covers a row written before this column
    # existed; it is never the primary path.
    own_hash = evidence.perceptual_hash or compute_phash(
        validated.pil_image, hash_size=settings.reuse_hash_size
    )
    prior_evidence = _fetch_prior_evidence(db, evidence.id, claim.workspace_id)
    catalog_lookup = _lookup_catalog(db, claim.product_sku)

    base_context = EvidenceContext(
        validated_image=validated,
        preprocessed=preprocessed,
        claim_reason_category=str(claim.claim_reason_category.value),
        claim_reason_text=claim.claim_reason_text,
        evidence_id=evidence.id,
        claim_id=claim.id,
        own_perceptual_hash=own_hash,
        prior_evidence=tuple(prior_evidence),
        catalog_lookup=catalog_lookup,
    )

    # Baseline quality and SKU consistency are computed once here (using the
    # context before either result exists, since neither depends on the
    # other), then threaded into the context every other signal sees --
    # specifically so claim_evidence_consistency can reference both without
    # duplicating either algorithm (see ARCHITECTURE.md's "do not duplicate
    # the SKU algorithm" principle, extended to baseline quality too).
    precomputed_results = {
        signal_cls: signal_cls(settings).analyze(base_context) for signal_cls in _PRECOMPUTED_SIGNALS
    }

    def _summary(signal_cls: type[BaseSignal]) -> UpstreamSignalSummary:
        result = precomputed_results[signal_cls]
        return UpstreamSignalSummary(
            signal_name=result.signal_name,
            signal_status=result.signal_status,
            signal_value=result.signal_value,
        )

    context = dataclasses.replace(
        base_context,
        baseline_quality_result=_summary(BaselineEvidenceQualitySignal),
        sku_consistency_result=_summary(SKUConsistencySignal),
    )

    records: list[AnalysisResult] = []
    for signal_cls in SIGNAL_REGISTRY:
        result = precomputed_results.get(signal_cls) or signal_cls(settings).analyze(context)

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
        records.append(record)

        logger.info(
            "analysis_signal_completed claim_id=%s evidence_id=%s signal_name=%s "
            "signal_status=%s signal_value=%s",
            claim.id,
            evidence.id,
            record.signal_name,
            record.signal_status,
            record.signal_value,
        )

    claim.status = ClaimStatus.ANALYZED
    db.commit()
    for record in records:
        db.refresh(record)

    return records


def get_latest_analysis_report(db: Session, claim_id: str, evidence_id: str) -> list[AnalysisResult]:
    """Latest AnalysisResult row per signal_name for this evidence.

    Phase 1 had exactly one signal, so "the latest row" and "the latest
    report" were the same query. With multiple signals persisted as separate
    rows (see AnalysisResult), "latest" means the most recent row per
    signal_name -- computed in Python rather than SQL for simplicity at this
    data volume; revisit with a proper grouped query if that ever matters.
    """
    stmt = (
        select(AnalysisResult)
        .where(AnalysisResult.claim_id == claim_id, AnalysisResult.evidence_id == evidence_id)
        .order_by(AnalysisResult.analysis_timestamp.desc())
    )
    rows = db.scalars(stmt).all()
    if not rows:
        raise NotFoundError(
            f"No analysis has been run yet for evidence '{evidence_id}' on claim '{claim_id}'."
        )

    latest_by_signal: dict[str, AnalysisResult] = {}
    for row in rows:  # already newest-first
        latest_by_signal.setdefault(row.signal_name, row)

    # Stable, deterministic ordering matching the signal registry, rather
    # than whatever order dict insertion happened to produce.
    order = {cls.name: i for i, cls in enumerate(SIGNAL_REGISTRY)}
    return sorted(
        latest_by_signal.values(), key=lambda r: order.get(r.signal_name, len(SIGNAL_REGISTRY))
    )
