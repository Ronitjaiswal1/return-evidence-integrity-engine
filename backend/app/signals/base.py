"""
The signal contract every evidence-analysis module implements.

This mirrors the `SignalResult` shape from ARCHITECTURE.md Section 4/5: a
pure-function-shaped analysis over one piece of evidence, returning a score,
an explicit status (never a silently-defaulted "clean"), a grounded
explanation, and a version string -- so Phase 2+ signals (manipulation
detection, reuse, SKU consistency, claim/evidence consistency) can be added
as new modules implementing this same interface without touching the API or
aggregation layer that will eventually call them.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.imaging.preprocessing import PreprocessedImage
from app.imaging.validation import ValidatedImage
from app.models.analysis import SignalStatus


@dataclass(frozen=True)
class SignalResult:
    signal_name: str
    signal_value: float | None
    signal_status: SignalStatus
    explanation: str
    raw_signals: dict = field(default_factory=dict)
    model_version: str = "unversioned"


@dataclass(frozen=True)
class EvidenceContext:
    """Everything a signal module needs about one piece of evidence to run."""

    validated_image: ValidatedImage
    preprocessed: PreprocessedImage
    claim_reason_category: str
    claim_reason_text: str | None


class BaseSignal(ABC):
    name: str
    version: str

    @abstractmethod
    def analyze(self, context: EvidenceContext) -> SignalResult:
        """Run this signal's analysis. Must never raise for well-formed input --
        genuine failures should be caught internally and returned as a
        SignalResult with signal_status=ERROR, so one broken signal can never
        crash the pipeline or silently look like a clean result."""
        raise NotImplementedError
