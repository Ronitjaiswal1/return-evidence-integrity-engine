from __future__ import annotations

from sqlalchemy.orm import Session

from app.aggregation.aggregator import compute_risk_assessment
from app.aggregation.normalization import SignalOutput
from app.aggregation.schema import EvidenceIntegrityAssessment
from app.services import analysis_service, claim_service


def get_risk_assessment(db: Session, claim_id: str, evidence_id: str) -> EvidenceIntegrityAssessment:
    """Compute the current risk assessment for one piece of evidence.

    Purely derived from already-persisted signal results (via
    `analysis_service.get_latest_analysis_report`, which raises
    `NotFoundError` if analysis has never been run -- the same behavior the
    existing `GET .../analysis` endpoint already has) and the claim's own
    `claim_value_inr` -- nothing here is persisted as a new row. Computing
    it fresh on every request (rather than caching/storing it) keeps the
    aggregate always in sync with the latest signal results and needs no
    schema migration."""
    claim = claim_service.get_claim(db, claim_id)
    records = analysis_service.get_latest_analysis_report(db, claim_id, evidence_id)

    signal_outputs = [
        SignalOutput(signal_name=r.signal_name, signal_status=r.signal_status, signal_value=r.signal_value)
        for r in records
    ]
    latest_timestamp = max(r.analysis_timestamp for r in records)

    return compute_risk_assessment(
        claim_id=claim_id,
        evidence_id=evidence_id,
        signal_outputs=signal_outputs,
        claim_value_inr=claim.claim_value_inr,
        analysis_timestamp=latest_timestamp.isoformat(),
    )
