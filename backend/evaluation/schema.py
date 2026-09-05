"""
Evaluation dataset schema -- Phase 2E-A.

Defines the structured, JSON-serializable shape of one evaluation scenario
(`EvaluationCase`) and its evidence-fixture descriptor (`EvidenceFixtureSpec`).
A case describes EVIDENCE CONDITIONS ("this evidence is a spliced patch",
"this claim's SKU does not match the photographed product"), never CUSTOMER
INTENT -- there is deliberately no field, label, or enum value anywhere in
this schema meaning "fraudulent_customer", "malicious_customer", or
"criminal". See ARCHITECTURE.md Section 0 and every signal's own module
docstring for why: this project's signals measure evidence properties, not
people, and the evaluation dataset must not smuggle in a claim the signals
themselves are careful never to make.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass


class DataSource(str, enum.Enum):
    """Where a case's underlying evidence content originates. Every case in
    this repository is DEMO_SYNTHETIC -- see the package docstring. The
    other two values exist so the schema can represent (and any future
    dataset can honestly label) data of a different provenance without a
    schema change; they are not currently used by any case in this repo."""

    DEMO_SYNTHETIC = "DEMO_SYNTHETIC"
    REAL_EXTERNAL = "REAL_EXTERNAL"
    HELD_OUT_EVALUATION = "HELD_OUT_EVALUATION"


class SplitName(str, enum.Enum):
    DEVELOPMENT = "development"
    FROZEN_HOLDOUT = "frozen_holdout"


class ScenarioLabel(str, enum.Enum):
    """What EVIDENCE CONDITION this case is constructed to exercise -- never
    a statement about the customer. See module docstring."""

    CLEAN_LEGITIMATE = "CLEAN_LEGITIMATE"
    REUSED_EVIDENCE_EXACT = "REUSED_EVIDENCE_EXACT"
    REUSED_EVIDENCE_RECOMPRESSED = "REUSED_EVIDENCE_RECOMPRESSED"
    SKU_MISMATCH = "SKU_MISMATCH"
    CLAIM_EVIDENCE_MISMATCH = "CLAIM_EVIDENCE_MISMATCH"
    DIGITAL_INTEGRITY_ANOMALY = "DIGITAL_INTEGRITY_ANOMALY"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    HARD_NEGATIVE = "HARD_NEGATIVE"


class FixtureKind(str, enum.Enum):
    """How to deterministically render this case's evidence bytes. Every
    kind is a pure function of its EvidenceFixtureSpec fields (plus, for the
    derived kinds, another named case's already-rendered bytes) -- no
    wall-clock time, no external network or filesystem state, no
    non-deterministic randomness (all pixel noise uses a fixed, recorded
    numpy seed). See evaluation/fixtures.py."""

    NATURAL_PHOTO = "NATURAL_PHOTO"
    SPLICED_PHOTO = "SPLICED_PHOTO"
    TINY = "TINY"
    CATALOG_IMAGE = "CATALOG_IMAGE"
    SCREENSHOT_LIKE = "SCREENSHOT_LIKE"
    RECOMPRESSED = "RECOMPRESSED"
    DUPLICATE_EXACT = "DUPLICATE_EXACT"
    DUPLICATE_RECOMPRESSED = "DUPLICATE_RECOMPRESSED"
    BRIGHTNESS_SHIFT = "BRIGHTNESS_SHIFT"
    MINOR_CROP = "MINOR_CROP"
    METADATA_INJECTED = "METADATA_INJECTED"


# A signal's expected outcome for a case: a single status string (exact
# match required), a tuple of acceptable statuses (the design itself
# documents more than one status as legitimately correct -- e.g. Phase 2C's
# own tests accept CLAIM_REVIEW or CLAIM_CONSISTENT for an ambiguous damage
# claim), or None ("this signal's output is not scored against this case at
# all" -- see metrics.py for exactly when that is and is not appropriate).
Expectation = str | tuple[str, ...] | None


@dataclass(frozen=True)
class EvidenceFixtureSpec:
    kind: FixtureKind
    seed: int | None = None
    patch_seed: int | None = None
    quality: int | None = None
    sku: str | None = None
    source_case_id: str | None = None
    software_marker: str | None = None
    brightness_factor: float | None = None
    screenshot_variant: str | None = None

    def as_dict(self) -> dict:
        return {
            "kind": self.kind.value,
            "seed": self.seed,
            "patch_seed": self.patch_seed,
            "quality": self.quality,
            "sku": self.sku,
            "source_case_id": self.source_case_id,
            "software_marker": self.software_marker,
            "brightness_factor": self.brightness_factor,
            "screenshot_variant": self.screenshot_variant,
        }


@dataclass(frozen=True)
class EvaluationCase:
    case_id: str
    split: SplitName
    data_source: DataSource
    scenario_label: ScenarioLabel
    claim_reason_category: str
    evidence: EvidenceFixtureSpec
    claim_reason_text: str | None = None
    claimed_sku: str | None = None
    # Other cases (must be in the SAME split -- enforced by dataset.py's
    # validation) whose claim+evidence must be uploaded into this case's
    # isolated evaluation database BEFORE this case's own evidence, so the
    # evidence-reuse signal has genuine prior-evidence history to compare
    # against. Order matters and is preserved.
    prior_case_ids: tuple[str, ...] = ()
    expected_reuse_condition: Expectation = None
    expected_sku_condition: Expectation = None
    expected_claim_consistency_condition: Expectation = None
    expected_integrity_condition: Expectation = None
    expected_baseline_condition: Expectation = None
    # Phase 2E-B: the expected final RiskTier ("LOW"/"MEDIUM"/"HIGH", or a
    # tuple of acceptable tiers, or None when this case is a documented,
    # already-understood exception -- see dataset.py's
    # _EXPECTED_TIER_OVERRIDES). Pre-registered by scenario category BEFORE
    # the aggregator was implemented/run against these cases -- never
    # reverse-engineered from an observed score. See
    # evaluation/calibrate_aggregation.py's module docstring for the
    # procedural guarantee that this label was not adjusted after the fact.
    expected_risk_tier: Expectation = None
    # ASSUMPTION, not an observed or calculated value -- a plausible order
    # value used only so the evaluation schema can support a future
    # false-positive-cost/exposure calculation (see report.py). Never
    # combined into a real financial figure in this phase -- that is
    # explicitly Phase 2E-B+ scope (see TODO.md).
    claim_value_inr: float | None = None
    notes: str = ""

    def to_manifest_dict(self) -> dict:
        """Canonical, JSON-serializable, order-stable representation used
        both for the frozen-holdout manifest file and for hashing. Every
        field is included explicitly and by name (never `dataclasses.asdict`
        on a schema that might grow silently-unhashed fields later)."""
        return {
            "case_id": self.case_id,
            "split": self.split.value,
            "data_source": self.data_source.value,
            "scenario_label": self.scenario_label.value,
            "claim_reason_category": self.claim_reason_category,
            "claim_reason_text": self.claim_reason_text,
            "claimed_sku": self.claimed_sku,
            "evidence": self.evidence.as_dict(),
            "prior_case_ids": list(self.prior_case_ids),
            "expected_reuse_condition": _expectation_to_json(self.expected_reuse_condition),
            "expected_sku_condition": _expectation_to_json(self.expected_sku_condition),
            "expected_claim_consistency_condition": _expectation_to_json(
                self.expected_claim_consistency_condition
            ),
            "expected_integrity_condition": _expectation_to_json(self.expected_integrity_condition),
            "expected_baseline_condition": _expectation_to_json(self.expected_baseline_condition),
            "expected_risk_tier": _expectation_to_json(self.expected_risk_tier),
            "claim_value_inr": self.claim_value_inr,
            "notes": self.notes,
        }


def _expectation_to_json(expectation: Expectation) -> list[str] | None:
    if expectation is None:
        return None
    if isinstance(expectation, str):
        return [expectation]
    return list(expectation)


def expectation_label(expectation: Expectation) -> str:
    """Human/report-facing rendering of an Expectation, used as a confusion
    -matrix row key. E.g. "CLAIM_REVIEW" or "CLAIM_REVIEW|CLAIM_CONSISTENT"."""
    if expectation is None:
        return "UNLABELED"
    if isinstance(expectation, str):
        return expectation
    return "|".join(expectation)


def expectation_set(expectation: Expectation) -> frozenset[str]:
    if expectation is None:
        return frozenset()
    if isinstance(expectation, str):
        return frozenset({expectation})
    return frozenset(expectation)
