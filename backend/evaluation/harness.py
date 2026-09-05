"""
Evaluation harness -- Phase 2E-A.

Runs the exact same service-layer code path the real API uses
(`claim_service.create_claim` -> `evidence_service.upload_evidence` ->
`analysis_service.run_analysis`) against evaluation-dataset cases. No
signal, service, or route code is mocked, stubbed, or bypassed -- this
measures the real pipeline, not a simulation of it.

Isolation: each case runs against a FRESH, empty, in-memory database (a
demo-catalog seed, plus this case's own `prior_case_ids` replayed in order
if any are declared). This is a deliberate design choice, not an
oversight: the evidence-reuse signal's design goal is broad tolerance
(catching resized/recompressed/lightly-edited duplicates), so running every
case in one shared database would make cases silently cross-contaminate
each other's reuse results depending on list order and imagery overlap. Per
-case isolation makes every case's expected-condition annotation trustworthy
and independent of how the dataset is extended later; scenarios that
specifically need reuse-history context declare it explicitly via
`EvaluationCase.prior_case_ids`.

Phase 2E-B extension: after running the five per-signal checks, each case's
results are also fed through `app.aggregation.aggregator.compute_risk_assessment`
(the exact same function the live `/risk-assessment` API endpoint uses) so
`CaseRunResult.assessment` carries the case's Evidence Integrity Score, risk
tier, recommended action, and potential exposure alongside its raw per-signal
statuses.

Phase 2F extension: each case's assessment is additionally fed through
`app.economics.calculator.compute_economics` (again, the exact same function
the live API endpoint uses) so `CaseRunResult.economics` carries the case's
estimated avoidable loss, review cost, false-positive cost, and expected net
savings. These figures are tracked for reporting only (see
`evaluation/economics_metrics.py`) -- they are never fed back into risk
-threshold or weight selection (see `evaluation/calibrate_aggregation.py`'s
own guarantee that calibration only ever reads tier-match labels, never
economics figures).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.aggregation.aggregator import compute_risk_assessment
from app.aggregation.normalization import SignalOutput
from app.aggregation.schema import EvidenceIntegrityAssessment
from app.catalog.seed import seed_demo_catalog
from app.config import Settings
from app.db import Base
from app.economics.calculator import Economics, compute_economics
from app.models.claim import ClaimReasonCategory
from app.schemas.claim import ClaimCreate
from app.services import analysis_service, claim_service, evidence_service

from evaluation.fixtures import render_fixture
from evaluation.schema import EvaluationCase


class FixtureCache:
    """Memoizes rendered evidence bytes by case_id within one harness run.
    Rendering is a pure function of a case's fixture spec (see
    evaluation/fixtures.py), so caching changes nothing about correctness --
    it only avoids re-deriving a case referenced by several others."""

    def __init__(self, cases_by_id: dict[str, EvaluationCase]):
        self._cases_by_id = cases_by_id
        self._cache: dict[str, bytes] = {}

    def resolve(self, case_id: str) -> bytes:
        if case_id not in self._cache:
            case = self._cases_by_id[case_id]
            self._cache[case_id] = render_fixture(case.evidence, self.resolve)
        return self._cache[case_id]


@dataclass(frozen=True)
class CaseRunResult:
    case: EvaluationCase
    signals: dict[str, dict] = field(default_factory=dict)
    assessment: EvidenceIntegrityAssessment | None = None
    economics: Economics | None = None
    error: str | None = None


def _new_settings(evidence_dir: str, catalog_dir: str) -> Settings:
    return Settings(
        database_url="sqlite://",
        evidence_storage_dir=evidence_dir,
        catalog_storage_dir=catalog_dir,
    )


def run_case(
    case: EvaluationCase,
    cases_by_id: dict[str, EvaluationCase],
    evidence_dir: str,
    catalog_dir: str,
    fixture_cache: FixtureCache | None = None,
) -> CaseRunResult:
    """Run exactly one case in its own fresh, isolated database."""
    settings = _new_settings(evidence_dir, catalog_dir)
    cache = fixture_cache or FixtureCache(cases_by_id)

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    try:
        seed_demo_catalog(db, settings)

        for prior_id in case.prior_case_ids:
            prior_case = cases_by_id[prior_id]
            prior_bytes = cache.resolve(prior_id)
            prior_claim = claim_service.create_claim(
                db,
                ClaimCreate(
                    order_reference=f"EVAL-{prior_id}",
                    claim_reason_category=ClaimReasonCategory(prior_case.claim_reason_category),
                    claim_reason_text=prior_case.claim_reason_text,
                    product_sku=prior_case.claimed_sku,
                    claim_value_inr=prior_case.claim_value_inr,
                ),
            )
            evidence_service.upload_evidence(
                db, prior_claim, prior_bytes, "image/jpeg", f"{prior_id}.jpg", settings
            )

        own_bytes = cache.resolve(case.case_id)
        claim = claim_service.create_claim(
            db,
            ClaimCreate(
                order_reference=f"EVAL-{case.case_id}",
                claim_reason_category=ClaimReasonCategory(case.claim_reason_category),
                claim_reason_text=case.claim_reason_text,
                product_sku=case.claimed_sku,
                claim_value_inr=case.claim_value_inr,
            ),
        )
        evidence = evidence_service.upload_evidence(
            db, claim, own_bytes, "image/jpeg", f"{case.case_id}.jpg", settings
        )
        records = analysis_service.run_analysis(db, claim, evidence, settings)
        signals = {
            record.signal_name: {
                "signal_status": record.signal_status,
                "signal_value": record.signal_value,
                "raw_signals": record.raw_signals,
            }
            for record in records
        }

        signal_outputs = [
            SignalOutput(signal_name=r.signal_name, signal_status=r.signal_status, signal_value=r.signal_value)
            for r in records
        ]
        assessment = compute_risk_assessment(
            claim_id=claim.id,
            evidence_id=evidence.id,
            signal_outputs=signal_outputs,
            claim_value_inr=claim.claim_value_inr,
            analysis_timestamp=max(r.analysis_timestamp for r in records).isoformat(),
        )
        economics = compute_economics(
            claim_value_inr=assessment.claim_value_inr,
            potential_exposure_inr=assessment.potential_exposure_inr,
            risk_tier=assessment.risk_tier,
            recommended_action=assessment.recommended_action,
        )
        return CaseRunResult(case=case, signals=signals, assessment=assessment, economics=economics)
    except Exception as exc:  # noqa: BLE001 -- a harness failure must be visible in the report, never silently dropped
        return CaseRunResult(case=case, signals={}, error=f"{exc.__class__.__name__}: {exc}")
    finally:
        db.close()


def run_cases(
    cases: tuple[EvaluationCase, ...], cases_by_id: dict[str, EvaluationCase], evidence_dir: str, catalog_dir: str
) -> list[CaseRunResult]:
    """Run a list of cases. A shared FixtureCache is used across the whole
    call so a case referenced by several others (e.g. a reuse scenario's
    source) is only rendered once -- purely a performance choice, since
    rendering is deterministic and pure."""
    cache = FixtureCache(cases_by_id)
    return [run_case(case, cases_by_id, evidence_dir, catalog_dir, fixture_cache=cache) for case in cases]
