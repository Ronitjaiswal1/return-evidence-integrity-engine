"""
The signal contract every evidence-analysis module implements.

This mirrors the `SignalResult` shape from ARCHITECTURE.md Section 4/5: a
pure-function-shaped analysis over one piece of evidence, returning a score,
an explicit status (never a silently-defaulted "clean"), a grounded
explanation, and a version string -- so Phase 2+ signals (manipulation
detection, reuse, SKU consistency, claim/evidence consistency) can be added
as new modules implementing this same interface without touching the API or
aggregation layer that will eventually call them.

Phase 2A extension: the evidence-reuse signal is NOT a pure function of one
image alone -- it inherently needs to compare against previously submitted
evidence. Rather than give signals direct database access (which would
couple every signal module to SQLAlchemy and make them harder to unit test
in isolation), the analysis service fetches the candidate history and hands
it to the signal as plain data (`PriorEvidenceRecord`) via `EvidenceContext`.
Signals stay pure functions of their input context; only the service layer
talks to the database.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

from app.imaging.preprocessing import PreprocessedImage
from app.imaging.validation import ValidatedImage


@dataclass(frozen=True)
class SignalResult:
    signal_name: str
    signal_value: float | None
    # A signal-specific status string (see each signal module's own status
    # enum, e.g. app.models.analysis.SignalStatus or
    # app.signals.evidence_reuse.ReuseStatus). Not a single shared enum type
    # -- see app.models.analysis.SignalStatus's docstring for why.
    signal_status: str
    explanation: str
    raw_signals: dict = field(default_factory=dict)
    model_version: str = "unversioned"


@dataclass(frozen=True)
class PriorEvidenceRecord:
    """The minimum, non-sensitive metadata needed to compare a piece of
    previously submitted evidence against the evidence being analyzed now.
    Deliberately excludes anything not needed for similarity comparison --
    no filenames, no filesystem paths, no customer information."""

    evidence_id: str
    claim_id: str
    sha256_hash: str
    perceptual_hash: str
    created_at: datetime


@dataclass(frozen=True)
class EvidenceContext:
    """Everything a signal module needs about one piece of evidence to run."""

    validated_image: ValidatedImage
    preprocessed: PreprocessedImage
    claim_reason_category: str
    claim_reason_text: str | None
    evidence_id: str
    claim_id: str
    # Precomputed by the service layer (and persisted as the reuse index --
    # see app.models.evidence.Evidence.perceptual_hash) so it's computed
    # exactly once per upload rather than once per signal run.
    own_perceptual_hash: str | None = None
    # Every other indexed evidence record available to compare against,
    # already excluding this evidence's own record (self-match exclusion is
    # the service layer's responsibility -- see
    # app.services.analysis_service._fetch_prior_evidence).
    prior_evidence: tuple[PriorEvidenceRecord, ...] = ()


class BaseSignal(ABC):
    name: str
    version: str

    @abstractmethod
    def analyze(self, context: EvidenceContext) -> SignalResult:
        """Run this signal's analysis. Must never raise for well-formed input --
        genuine failures should be caught internally and returned as a
        SignalResult with an ERROR status, so one broken signal can never
        crash the pipeline or silently look like a clean result."""
        raise NotImplementedError
