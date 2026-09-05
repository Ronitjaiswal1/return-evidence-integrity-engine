"""
Claim/Evidence Consistency signal -- Phase 2C, "Signal 4" from ARCHITECTURE.md.

Purpose: estimate whether the submitted evidence is reasonably consistent
with the customer's stated return/refund claim (see app.claims.taxonomy for
the claim categories this recognizes).

What this signal answers: "does the evidence appear consistent, ambiguous,
or inconsistent with the stated return reason?" What it NEVER answers, and
never claims to: "is the customer fraudulent?" `CLAIM_EVIDENCE_MISMATCH`
means the evidence doesn't visually support the stated claim closely enough
by this baseline's measure -- it does not by itself prove the claim is
false, let alone that anyone did anything wrong. This is a merchant
verification aid, not a fraud classifier -- every explanation this module
produces says so.

Two-layer design (see the Phase 2C task brief Section 1):

  Layer 1 -- deterministic taxonomy/rule baseline. ALWAYS runs, needs no
  model, and is the only layer this phase actually ships with real
  behavior wired up:
    - Classify the claim into a small taxonomy (app.claims.taxonomy).
    - For WRONG_PRODUCT / INCORRECT_ITEM: defer entirely to the
      already-computed SKU-consistency result (never recompute product
      similarity here -- see EvidenceContext.sku_consistency_result).
    - For every other category: check whether the evidence is even legible
      (reusing, never recomputing, the baseline evidence-quality result --
      see EvidenceContext.baseline_quality_result). If it is legible, this
      layer is honest that it cannot itself verify semantic content like
      "does this photo show damage" from pixels alone (see the module
      docstring in app.imaging.product_features and this signal's own
      explanation text) -- it returns CLAIM_REVIEW, not a guess. If the
      evidence isn't legible, or the category has no defined expectation
      at all (OTHER), it returns INSUFFICIENT_EVIDENCE.

  Layer 2 -- optional ambiguity-resolution assistance via a pluggable
  `ClaimEvidenceSemanticAnalyzer` interface. No real analyzer is wired up in
  this phase: this project has no VLM/LLM client, no API-key handling, and
  Phase 2C's brief explicitly says not to add a paid external dependency or
  model-download infrastructure "by default." `NullSemanticAnalyzer` (the
  shipped default) always reports itself unavailable, so Layer 1 is the
  only thing that actually runs today, and it works completely
  independently of Layer 2 -- disabling/removing Layer 2 entirely would not
  change this signal's behavior. The interface exists so a future phase
  can register a real analyzer without changing this signal's control flow:
  see `ClaimEvidenceSemanticAnalyzer`/`SemanticObservation` below, and
  PROJECT_STATE.md's "VLM support status" for the full rationale.

Whatever Layer 2 (if ever enabled) reports is treated as one additional
input to this signal's own transparent logic -- never as an opaque final
verdict, and never presented as ground truth (see `_interpret_semantic_observation`).
"""
from __future__ import annotations

import enum
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass

from app.claims.taxonomy import (
    ClaimTaxonomyCategory,
    classify_claim,
    get_evidence_expectation,
)
from app.config import Settings
from app.models.claim import ClaimReasonCategory
from app.signals.base import BaseSignal, EvidenceContext, SignalResult

SIGNAL_NAME = "claim_evidence_consistency"

# Baseline-quality statuses (app.signals.baseline_quality.SIGNAL_NAME) that
# mean "the image itself carries enough usable visual information to
# potentially support a claim/evidence judgment." Anything else
# (INSUFFICIENT_EVIDENCE, ERROR, or no result at all) is treated as not legible.
_LEGIBLE_BASELINE_STATUSES = {"BASELINE_ONLY"}


class ClaimEvidenceStatus(str, enum.Enum):
    """Status vocabulary specific to the claim/evidence consistency signal
    (see the docstring on app.models.analysis.SignalStatus for why each
    signal now owns its own status enum rather than sharing one)."""

    # The evidence appears consistent with the stated claim.
    CLAIM_CONSISTENT = "CLAIM_CONSISTENT"
    # Ambiguous -- the current evidence/baseline cannot confidently confirm
    # or contradict the claim; a human should look.
    CLAIM_REVIEW = "CLAIM_REVIEW"
    # The evidence does not appear to support the stated claim.
    CLAIM_EVIDENCE_MISMATCH = "CLAIM_EVIDENCE_MISMATCH"
    # No meaningful check could be performed at all (unrecognized claim
    # category, illegible evidence, or a prerequisite signal unavailable).
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    # The signal failed unexpectedly.
    ERROR = "ERROR"


@dataclass(frozen=True)
class SemanticObservation:
    """Structured, optional output from a Layer-2 semantic analyzer (e.g. a
    future VLM integration). Every field is an independent, nullable
    observation -- `None` means "this analyzer did not report on this
    attribute," never "false." Never treated as ground truth by this
    signal's logic (see `_interpret_semantic_observation`): it is one
    additional input alongside Layer 1's deterministic result, and its
    absence (the default in this phase) does not degrade Layer 1's own
    correctness."""

    visible_damage: bool | None = None
    visible_product_type: str | None = None
    package_state: str | None = None
    missing_component_evidence: bool | None = None
    notes: str | None = None


class ClaimEvidenceSemanticAnalyzer(ABC):
    """Layer 2 (optional): ambiguity-resolution assistance for claim
    categories Layer 1 cannot confidently resolve from taxonomy + SKU
    consistency + legibility alone (damage/defect/missing-part/empty-package
    claims). No implementation is wired up to a real model in this phase --
    see `NullSemanticAnalyzer` and PROJECT_STATE.md's "VLM support status."
    """

    @abstractmethod
    def is_available(self) -> bool:
        """Whether this analyzer can be called right now (e.g. an API key is
        configured). Checked before every call so a misconfigured or
        disabled analyzer never blocks Layer 1's own result."""
        raise NotImplementedError

    @abstractmethod
    def analyze(
        self, context: EvidenceContext, claim_category: ClaimTaxonomyCategory
    ) -> SemanticObservation | None:
        """Return a structured observation, or None if the analyzer has
        nothing useful to report. Must never raise -- callers treat any
        exception as equivalent to "unavailable," but a well-behaved
        analyzer should catch its own failures and return None."""
        raise NotImplementedError


class NullSemanticAnalyzer(ClaimEvidenceSemanticAnalyzer):
    """Always-unavailable default. Phase 2C ships with no real VLM/LLM
    backend wired up -- there is no existing model client in this project,
    no API-key configuration, and adding one was explicitly out of scope
    for this phase (see the Phase 2C task brief Section 6: "do not
    introduce paid external API dependencies by default"). Layer 1's
    deterministic baseline (app.claims.taxonomy + this module's own logic)
    works completely independently of this class."""

    def is_available(self) -> bool:
        return False

    def analyze(
        self, context: EvidenceContext, claim_category: ClaimTaxonomyCategory
    ) -> SemanticObservation | None:
        return None


def _interpret_semantic_observation(
    category: ClaimTaxonomyCategory, observation: SemanticObservation
) -> tuple[ClaimEvidenceStatus, str] | None:
    """Turn a Layer-2 observation into a status + explanation, or None if the
    observation doesn't resolve this category's ambiguity. Every returned
    explanation is hedged: a positive observation is "consistent with," a
    negative one is "did not identify... does not by itself establish the
    claim is false" -- this function never states a semantic observation as
    settled fact, per the Phase 2C task brief's "no model output should be
    presented as ground truth" rule."""
    hedge = (
        "This reflects an optional structured observation from an assistance layer, "
        "used as one input alongside the deterministic baseline -- not a standalone "
        "determination."
    )

    if category in (ClaimTaxonomyCategory.DAMAGED_PRODUCT, ClaimTaxonomyCategory.DEFECTIVE_PRODUCT):
        if observation.visible_damage is True:
            return (
                ClaimEvidenceStatus.CLAIM_CONSISTENT,
                f"The submitted evidence appears to show visible damage/defect consistent "
                f"with the stated claim. {hedge}",
            )
        if observation.visible_damage is False:
            return (
                ClaimEvidenceStatus.CLAIM_REVIEW,
                "The submitted evidence does not appear to show visible damage/defect "
                "matching the stated claim. This does not by itself establish that the "
                f"claim is false -- damage is not always visible in a single photo. Manual "
                f"verification is recommended. {hedge}",
            )
        return None

    if category == ClaimTaxonomyCategory.EMPTY_PACKAGE:
        if observation.package_state == "empty":
            return (
                ClaimEvidenceStatus.CLAIM_CONSISTENT,
                f"The submitted evidence appears consistent with an empty package, matching "
                f"the stated claim. {hedge}",
            )
        if observation.package_state == "contains_items":
            return (
                ClaimEvidenceStatus.CLAIM_REVIEW,
                "The submitted evidence appears to show package contents, which may not "
                "match an empty-package claim. This does not by itself establish that the "
                f"claim is false. Manual verification is recommended. {hedge}",
            )
        return None

    if category == ClaimTaxonomyCategory.MISSING_PART:
        if observation.missing_component_evidence is True:
            return (
                ClaimEvidenceStatus.CLAIM_CONSISTENT,
                f"The submitted evidence appears consistent with a missing component, "
                f"matching the stated claim. {hedge}",
            )
        if observation.missing_component_evidence is False:
            return (
                ClaimEvidenceStatus.CLAIM_REVIEW,
                "The submitted evidence does not clearly show a missing component. This "
                "does not by itself establish that the claim is false -- a missing part is "
                f"easy to miss in a single photo. Manual verification is recommended. {hedge}",
            )
        return None

    return None


class ClaimEvidenceConsistencySignal(BaseSignal):
    name = SIGNAL_NAME

    def __init__(self, settings: Settings, semantic_analyzer: ClaimEvidenceSemanticAnalyzer | None = None):
        self.settings = settings
        self.version = settings.claim_consistency_model_version
        self.semantic_analyzer = semantic_analyzer or NullSemanticAnalyzer()

    def analyze(self, context: EvidenceContext) -> SignalResult:
        try:
            return self._analyze(context)
        except Exception as exc:  # noqa: BLE001 -- a broken signal must report ERROR, not crash
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=ClaimEvidenceStatus.ERROR,
                explanation=(
                    "Claim/evidence consistency analysis failed unexpectedly "
                    f"({exc.__class__.__name__}). No result is available for this evidence."
                ),
                raw_signals={"error_type": exc.__class__.__name__},
                model_version=self.version,
            )

    def _analyze(self, context: EvidenceContext) -> SignalResult:
        try:
            reason_category = ClaimReasonCategory(context.claim_reason_category)
        except ValueError:
            reason_category = ClaimReasonCategory.OTHER

        category = classify_claim(reason_category, context.claim_reason_text)
        expectation = get_evidence_expectation(category)

        raw_signals: dict = {
            "claim_category": category.value,
            "expected_evidence": expectation.summary,
            "supporting_signals": {},
        }
        if context.baseline_quality_result is not None:
            raw_signals["supporting_signals"]["baseline_evidence_quality_status"] = (
                context.baseline_quality_result.signal_status
            )

        if category == ClaimTaxonomyCategory.OTHER:
            raw_signals["observed_evidence"] = None
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=ClaimEvidenceStatus.INSUFFICIENT_EVIDENCE,
                explanation=(
                    "This claim's reason category has no structured evidence expectation in "
                    "the current taxonomy, so no automated claim/evidence consistency check "
                    "could be performed. Manual review is recommended."
                ),
                raw_signals=raw_signals,
                model_version=self.version,
            )

        # WRONG_PRODUCT / INCORRECT_ITEM: defer entirely to the
        # already-computed SKU-consistency result. Never recompute the
        # product-similarity algorithm here.
        if expectation.uses_sku_consistency:
            return self._analyze_via_sku_consistency(context, category, raw_signals)

        # Every other category needs at least a legible image before this
        # baseline can say anything at all.
        baseline = context.baseline_quality_result
        is_legible = bool(baseline and baseline.signal_status in _LEGIBLE_BASELINE_STATUSES)
        raw_signals["observed_evidence"] = "baseline_evidence_quality_result"

        if not is_legible:
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=ClaimEvidenceStatus.INSUFFICIENT_EVIDENCE,
                explanation=(
                    "The submitted evidence does not provide enough usable visual "
                    f"information (per the evidence-quality check) to assess consistency "
                    f"with the stated claim ({expectation.summary}). Manual verification is "
                    "recommended."
                ),
                raw_signals=raw_signals,
                model_version=self.version,
            )

        # Optional Layer 2: only consulted for categories where semantic
        # assistance could plausibly help, and only if an analyzer is both
        # registered and reports itself available.
        if expectation.supports_semantic_analysis and self.semantic_analyzer.is_available():
            observation = self.semantic_analyzer.analyze(context, category)
            if observation is not None:
                raw_signals["observed_evidence"] = "semantic_analyzer_observation"
                raw_signals["supporting_signals"]["semantic_observation"] = {
                    k: v for k, v in asdict(observation).items() if v is not None
                }
                resolved = _interpret_semantic_observation(category, observation)
                if resolved is not None:
                    status, explanation = resolved
                    return SignalResult(
                        signal_name=self.name,
                        signal_value=None,
                        signal_status=status,
                        explanation=explanation,
                        raw_signals=raw_signals,
                        model_version=self.version,
                    )

        # Honest Layer-1-only fallback: the evidence is legible, but this
        # baseline cannot itself verify semantic content (visible damage, a
        # missing part, package contents) from pixels alone -- see the
        # module docstring for why that's a deliberate limit, not a gap.
        return SignalResult(
            signal_name=self.name,
            signal_value=None,
            signal_status=ClaimEvidenceStatus.CLAIM_REVIEW,
            explanation=(
                "The submitted evidence is readable and processable, but the current "
                f"baseline cannot establish that {expectation.summary} with sufficient "
                "confidence from image analysis alone. Manual verification is recommended."
            ),
            raw_signals=raw_signals,
            model_version=self.version,
        )

    def _analyze_via_sku_consistency(
        self,
        context: EvidenceContext,
        category: ClaimTaxonomyCategory,
        raw_signals: dict,
    ) -> SignalResult:
        sku = context.sku_consistency_result
        raw_signals["observed_evidence"] = "sku_consistency_result"

        if sku is None or sku.signal_status in ("INSUFFICIENT_EVIDENCE", "ERROR"):
            return SignalResult(
                signal_name=self.name,
                signal_value=None,
                signal_status=ClaimEvidenceStatus.INSUFFICIENT_EVIDENCE,
                explanation=(
                    f"This claim's category ({category.value}) can be checked against the "
                    "claimed product's catalog reference, but no usable SKU-consistency "
                    "result is available (no product SKU on file, or the SKU/reference image "
                    "is missing). Manual verification is recommended."
                ),
                raw_signals=raw_signals,
                model_version=self.version,
            )

        raw_signals["supporting_signals"]["sku_consistency_status"] = sku.signal_status
        raw_signals["supporting_signals"]["sku_consistency_similarity"] = sku.signal_value

        if sku.signal_status == "SKU_MATCH":
            status = ClaimEvidenceStatus.CLAIM_CONSISTENT
            explanation = (
                "The submitted evidence is visually consistent with the claimed product "
                "(per the SKU-consistency signal), which is consistent with this claim. "
                "This is a merchant verification aid, not a fraud determination."
            )
        elif sku.signal_status == "SKU_MISMATCH":
            status = ClaimEvidenceStatus.CLAIM_EVIDENCE_MISMATCH
            explanation = (
                "The evidence does not provide support consistent with the stated claim -- "
                "the submitted image is not visually consistent with the claimed product "
                "(per the SKU-consistency signal). This does not by itself establish that "
                "anything improper occurred. Manual verification is recommended."
            )
        else:  # SKU_REVIEW
            status = ClaimEvidenceStatus.CLAIM_REVIEW
            explanation = (
                "The submitted evidence is only partially consistent with the claimed "
                "product (per the SKU-consistency signal), so this claim's consistency with "
                "the evidence cannot be confidently established. Manual verification is "
                "recommended."
            )

        return SignalResult(
            signal_name=self.name,
            signal_value=sku.signal_value,
            signal_status=status,
            explanation=explanation,
            raw_signals=raw_signals,
            model_version=self.version,
        )
