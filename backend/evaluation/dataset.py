"""
The evaluation dataset itself -- Phase 2E-A.

*** ALL CASES BELOW ARE DEMO/SYNTHETIC (`DataSource.DEMO_SYNTHETIC`). ***
None of this is real merchant data, and none of it is real-world
labeled return-fraud ground truth -- there is no such dataset for this
project (see `ARCHITECTURE.md` Section 11). Every "expected" field encodes
what this project's OWN documented signal design says should happen for a
given evidence condition -- it is "true by construction," not a claim about
real customer behavior.

Deliberately small (26 hand-authored scenarios: 16 development, 10 frozen
holdout) -- per the task brief, quality and hard-negative coverage matter
more than volume at this stage. Every category from the brief's Section 3 is
represented (clean legitimate, reused evidence, SKU mismatch, claim/evidence
mismatch, digital-integrity anomaly, insufficient evidence), plus explicit
hard negatives from Section 4 (legitimate recompression, lighting
differences, minor crop, EXIF-free legitimate photos, a legitimately
-repeated reference image, visually similar different products, a
screenshot-like image).

Split rule: `DEVELOPMENT_CASES` may be freely revised, extended, or removed
in any future phase. `FROZEN_HOLDOUT_CASES` is frozen the moment this phase
lands -- see `manifest.py` and `frozen_holdout_manifest.json`. Changing a
frozen-holdout case's fields after this phase requires a deliberate,
reviewed re-freeze (a new `DATASET_VERSION`), never a routine edit.
"""
from __future__ import annotations

import dataclasses

from evaluation.schema import (
    DataSource,
    EvaluationCase,
    EvidenceFixtureSpec,
    FixtureKind,
    ScenarioLabel,
    SplitName,
)

DATASET_VERSION = "eval-v2"  # bumped from eval-v1: added expected_risk_tier (Phase 2E-B), re-frozen

# Anchor for anything in evaluation/fixtures.py that involves pixel-level
# pseudo-randomness (the "natural photo" noise generator). Individual cases
# below pass their own explicit per-case seed (derived from this anchor by
# simple, documented offsets) rather than relying on global RNG state, so
# reordering or adding cases never changes an existing case's rendered
# bytes.
DATASET_SEED = 20260905

_DEV = SplitName.DEVELOPMENT
_HOLD = SplitName.FROZEN_HOLDOUT
_SYN = DataSource.DEMO_SYNTHETIC


def _photo(seed: int, quality: int = 85) -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(kind=FixtureKind.NATURAL_PHOTO, seed=seed, quality=quality)


def _spliced(seed: int, patch_seed: int, quality: int = 85) -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(kind=FixtureKind.SPLICED_PHOTO, seed=seed, patch_seed=patch_seed, quality=quality)


def _catalog(sku: str, quality: int = 92) -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(kind=FixtureKind.CATALOG_IMAGE, sku=sku, quality=quality)


def _tiny(seed: int) -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(kind=FixtureKind.TINY, seed=seed)


def _screenshot(variant: str = "a") -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(kind=FixtureKind.SCREENSHOT_LIKE, screenshot_variant=variant)


def _recompressed(source_case_id: str, quality: int) -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(kind=FixtureKind.RECOMPRESSED, source_case_id=source_case_id, quality=quality)


def _duplicate(source_case_id: str) -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(kind=FixtureKind.DUPLICATE_EXACT, source_case_id=source_case_id)


def _duplicate_recompressed(source_case_id: str, quality: int) -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(
        kind=FixtureKind.DUPLICATE_RECOMPRESSED, source_case_id=source_case_id, quality=quality
    )


def _brightness(source_case_id: str, factor: float) -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(kind=FixtureKind.BRIGHTNESS_SHIFT, source_case_id=source_case_id, brightness_factor=factor)


def _crop(source_case_id: str) -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(kind=FixtureKind.MINOR_CROP, source_case_id=source_case_id)


def _metadata_injected(seed: int, software_marker: str) -> EvidenceFixtureSpec:
    return EvidenceFixtureSpec(kind=FixtureKind.METADATA_INJECTED, seed=seed, software_marker=software_marker)


# A catalog-derived image (flat colors, hard geometric edges -- see
# app/catalog/fixtures.py) is a documented false-positive trigger for the
# digital-evidence-integrity signal (RISK_REGISTER.md DEI-2): every one of
# this project's own 5 demo catalog images reads as MANIPULATION_INDICATORS
# under that signal, empirically confirmed while building this dataset. That
# is not a fair test of the integrity signal (it was designed against, and
# tested against, photographic evidence -- see app/imaging/forensic_features.py),
# so cases whose evidence is catalog-derived leave `expected_integrity_condition`
# unset (None = not scored on that axis) rather than asserting a status this
# fixture type cannot fairly produce. The one deliberate exception is
# DEV-015 below, which exists specifically to surface this limitation as an
# observed, documented finding.
_NOT_SCORED = None


_DEVELOPMENT_CASES_RAW: tuple[EvaluationCase, ...] = (
    EvaluationCase(
        case_id="DEV-001",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="DAMAGED",
        evidence=_photo(seed=DATASET_SEED + 1),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition=("CLAIM_REVIEW", "CLAIM_CONSISTENT"),
        expected_integrity_condition="NO_INTEGRITY_CONCERN",
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="Clean legitimate evidence: normal photo, no SKU claimed, no prior evidence.",
    ),
    EvaluationCase(
        case_id="DEV-002",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="DEFECTIVE",
        claimed_sku="DEMO-SHOE-001",
        evidence=_catalog("DEMO-SHOE-001"),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_MATCH",
        expected_claim_consistency_condition="CLAIM_REVIEW",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=3000.0,
        notes="Clean legitimate evidence: correct product, matching SKU, no prior evidence.",
    ),
    EvaluationCase(
        case_id="DEV-003",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.REUSED_EVIDENCE_EXACT,
        claim_reason_category="DAMAGED",
        evidence=_duplicate("DEV-001"),
        prior_case_ids=("DEV-001",),
        expected_reuse_condition="HIGH_SIMILARITY_REUSE",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition=("CLAIM_REVIEW", "CLAIM_CONSISTENT"),
        expected_integrity_condition="NO_INTEGRITY_CONCERN",
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="Exact byte-for-byte duplicate of DEV-001's evidence, submitted on a different claim.",
    ),
    EvaluationCase(
        case_id="DEV-004",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.REUSED_EVIDENCE_RECOMPRESSED,
        claim_reason_category="DAMAGED",
        evidence=_duplicate_recompressed("DEV-001", quality=40),
        prior_case_ids=("DEV-001",),
        expected_reuse_condition=("POSSIBLE_REUSE", "HIGH_SIMILARITY_REUSE"),
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition=("CLAIM_REVIEW", "CLAIM_CONSISTENT"),
        expected_integrity_condition="NO_INTEGRITY_CONCERN",
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="A recompressed (quality=40) copy of DEV-001's evidence, submitted on a different claim.",
    ),
    EvaluationCase(
        case_id="DEV-005",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.SKU_MISMATCH,
        claim_reason_category="DAMAGED",
        claimed_sku="DEMO-SHOE-001",
        evidence=_catalog("DEMO-COFFEEMAKER-001"),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_MISMATCH",
        expected_claim_consistency_condition="CLAIM_REVIEW",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=3000.0,
        notes="Claimed SKU is a shoe; evidence depicts a coffee machine. Category (DAMAGED) does not "
        "defer to SKU consistency, isolating the SKU signal's own behavior from claim-consistency's.",
    ),
    EvaluationCase(
        case_id="DEV-006",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.CLAIM_EVIDENCE_MISMATCH,
        claim_reason_category="WRONG_ITEM",
        claimed_sku="DEMO-SHOE-001",
        evidence=_catalog("DEMO-COFFEEMAKER-001", quality=88),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_MISMATCH",
        expected_claim_consistency_condition="CLAIM_EVIDENCE_MISMATCH",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=3000.0,
        notes="WRONG_ITEM claim category defers to SKU consistency; SKU_MISMATCH -> CLAIM_EVIDENCE_MISMATCH.",
    ),
    EvaluationCase(
        case_id="DEV-007",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="WRONG_ITEM",
        claimed_sku="DEMO-PHONE-001",
        evidence=_catalog("DEMO-PHONE-001"),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_MATCH",
        expected_claim_consistency_condition="CLAIM_CONSISTENT",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=15000.0,
        notes="A WRONG_ITEM claim where the evidence actually matches the ordered SKU -- the true-negative "
        "control case for the claim/evidence-mismatch scenario category.",
    ),
    EvaluationCase(
        case_id="DEV-008",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.DIGITAL_INTEGRITY_ANOMALY,
        claim_reason_category="OTHER",
        evidence=_spliced(seed=DATASET_SEED + 2, patch_seed=DATASET_SEED + 3),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition="INSUFFICIENT_EVIDENCE",
        expected_integrity_condition="MANIPULATION_INDICATORS",
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="Controlled splice: an independently precompressed patch pasted into a clean background.",
    ),
    EvaluationCase(
        case_id="DEV-009",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.HARD_NEGATIVE,
        claim_reason_category="OTHER",
        evidence=_recompressed("DEV-001", quality=35),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition="INSUFFICIENT_EVIDENCE",
        expected_integrity_condition=("NO_INTEGRITY_CONCERN", "INTEGRITY_REVIEW"),
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="Hard negative: a single, uniform, whole-image recompression of DEV-001's evidence at a "
        "different JPEG quality -- ordinary lossy re-saving, not a local edit. Must not reach "
        "MANIPULATION_INDICATORS.",
    ),
    EvaluationCase(
        case_id="DEV-010",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.HARD_NEGATIVE,
        claim_reason_category="OTHER",
        evidence=_metadata_injected(seed=DATASET_SEED + 4, software_marker="Adobe Photoshop 24.0"),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition="INSUFFICIENT_EVIDENCE",
        expected_integrity_condition="NO_INTEGRITY_CONCERN",
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="Hard negative: EXIF Software tag names an editor, but pixels are unmodified. A single weak "
        "metadata indicator alone must not reach MANIPULATION_INDICATORS (or even INTEGRITY_REVIEW, "
        "given this signal's documented weights).",
    ),
    EvaluationCase(
        case_id="DEV-011",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.INSUFFICIENT_EVIDENCE,
        claim_reason_category="OTHER",
        evidence=_tiny(seed=DATASET_SEED + 5),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition="INSUFFICIENT_EVIDENCE",
        expected_integrity_condition="INSUFFICIENT_EVIDENCE",
        expected_baseline_condition="INSUFFICIENT_EVIDENCE",
        claim_value_inr=1000.0,
        notes="A 20x20px image -- below every signal's minimum-usable-resolution threshold.",
    ),
    EvaluationCase(
        case_id="DEV-012",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.HARD_NEGATIVE,
        claim_reason_category="NOT_AS_DESCRIBED",
        claimed_sku="DEMO-SHOE-001",
        evidence=_crop("DEV-002"),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_MATCH",
        expected_claim_consistency_condition="CLAIM_CONSISTENT",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=3000.0,
        notes="Hard negative: a minor (5%) crop of DEV-002's correct-SKU evidence. Must still SKU_MATCH.",
    ),
    EvaluationCase(
        case_id="DEV-013",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.HARD_NEGATIVE,
        claim_reason_category="NOT_AS_DESCRIBED",
        claimed_sku="DEMO-SHOE-001",
        evidence=_brightness("DEV-002", factor=1.3),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_MATCH",
        expected_claim_consistency_condition="CLAIM_CONSISTENT",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=3000.0,
        notes="Hard negative: DEV-002's evidence under different lighting (brightened 1.3x). Must still SKU_MATCH.",
    ),
    EvaluationCase(
        case_id="DEV-014",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.HARD_NEGATIVE,
        claim_reason_category="DAMAGED",
        claimed_sku="DEMO-BACKPACK-001",
        evidence=_catalog("DEMO-HEADPHONES-001"),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_REVIEW",
        expected_claim_consistency_condition="CLAIM_REVIEW",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2500.0,
        notes="Hard negative: the two most visually confusable demo products (see "
        "tests/unit/test_product_features.py). Must land in SKU_REVIEW, not a confident SKU_MISMATCH.",
    ),
    EvaluationCase(
        case_id="DEV-015",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.HARD_NEGATIVE,
        claim_reason_category="OTHER",
        evidence=_screenshot(variant="a"),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition="INSUFFICIENT_EVIDENCE",
        expected_integrity_condition="NO_INTEGRITY_CONCERN",
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="Hard negative, DELIBERATELY EXPECTED TO FAIL: a flat-color, hard-edge, screenshot-like "
        "image with no natural photographic noise. `expected_integrity_condition` states the honest "
        "expectation for genuinely unedited evidence (NO_INTEGRITY_CONCERN); this project's own "
        "digital-evidence-integrity signal is known to instead report MANIPULATION_INDICATORS on "
        "this fixture style (see RISK_REGISTER.md DEI-2). Included so the evaluation report surfaces "
        "this as an observed false positive rather than hiding it.",
    ),
    EvaluationCase(
        case_id="DEV-016",
        split=_DEV,
        data_source=_SYN,
        scenario_label=ScenarioLabel.HARD_NEGATIVE,
        claim_reason_category="DEFECTIVE",
        claimed_sku="DEMO-SHOE-001",
        evidence=_duplicate("DEV-002"),
        prior_case_ids=("DEV-002",),
        expected_reuse_condition="HIGH_SIMILARITY_REUSE",
        expected_sku_condition="SKU_MATCH",
        expected_claim_consistency_condition="CLAIM_REVIEW",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=3000.0,
        notes="Hard negative, EXPECTED TO BE FLAGGED (not a bug): the same manufacturer/reference photo "
        "legitimately reused across two unrelated claims for the same correct product. The reuse "
        "signal correctly detects the similarity (see RISK_REGISTER.md REUSE-2) -- the point of this "
        "case is that 'flagged' here is correct signal behavior, not proof of anything improper; "
        "over-interpreting the flag as fraud is a human/process risk, not a signal defect.",
    ),
)


_FROZEN_HOLDOUT_CASES_RAW: tuple[EvaluationCase, ...] = (
    EvaluationCase(
        case_id="HOLD-001",
        split=_HOLD,
        data_source=_SYN,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="DAMAGED",
        evidence=_photo(seed=DATASET_SEED + 101),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition=("CLAIM_REVIEW", "CLAIM_CONSISTENT"),
        expected_integrity_condition="NO_INTEGRITY_CONCERN",
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="Clean legitimate evidence: normal photo, no SKU claimed, no prior evidence.",
    ),
    EvaluationCase(
        case_id="HOLD-002",
        split=_HOLD,
        data_source=_SYN,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="DEFECTIVE",
        claimed_sku="DEMO-HEADPHONES-001",
        evidence=_catalog("DEMO-HEADPHONES-001", quality=90),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_MATCH",
        expected_claim_consistency_condition="CLAIM_REVIEW",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=4000.0,
        notes="Clean legitimate evidence: correct product, matching SKU, no prior evidence.",
    ),
    EvaluationCase(
        case_id="HOLD-003",
        split=_HOLD,
        data_source=_SYN,
        scenario_label=ScenarioLabel.REUSED_EVIDENCE_EXACT,
        claim_reason_category="DAMAGED",
        evidence=_duplicate("HOLD-001"),
        prior_case_ids=("HOLD-001",),
        expected_reuse_condition="HIGH_SIMILARITY_REUSE",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition=("CLAIM_REVIEW", "CLAIM_CONSISTENT"),
        expected_integrity_condition="NO_INTEGRITY_CONCERN",
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="Exact byte-for-byte duplicate of HOLD-001's evidence, submitted on a different claim.",
    ),
    EvaluationCase(
        case_id="HOLD-004",
        split=_HOLD,
        data_source=_SYN,
        scenario_label=ScenarioLabel.SKU_MISMATCH,
        claim_reason_category="DAMAGED",
        claimed_sku="DEMO-PHONE-001",
        evidence=_catalog("DEMO-BACKPACK-001"),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_MISMATCH",
        expected_claim_consistency_condition="CLAIM_REVIEW",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=15000.0,
        notes="Claimed SKU is a phone; evidence depicts a backpack. Category (DAMAGED) isolates the "
        "SKU signal's own behavior from claim-consistency's.",
    ),
    EvaluationCase(
        case_id="HOLD-005",
        split=_HOLD,
        data_source=_SYN,
        scenario_label=ScenarioLabel.CLAIM_EVIDENCE_MISMATCH,
        claim_reason_category="WRONG_ITEM",
        claimed_sku="DEMO-PHONE-001",
        evidence=_catalog("DEMO-BACKPACK-001", quality=88),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_MISMATCH",
        expected_claim_consistency_condition="CLAIM_EVIDENCE_MISMATCH",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=15000.0,
        notes="WRONG_ITEM claim category defers to SKU consistency; SKU_MISMATCH -> CLAIM_EVIDENCE_MISMATCH.",
    ),
    EvaluationCase(
        case_id="HOLD-006",
        split=_HOLD,
        data_source=_SYN,
        scenario_label=ScenarioLabel.DIGITAL_INTEGRITY_ANOMALY,
        claim_reason_category="OTHER",
        evidence=_spliced(seed=DATASET_SEED + 102, patch_seed=DATASET_SEED + 103),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition="INSUFFICIENT_EVIDENCE",
        expected_integrity_condition="MANIPULATION_INDICATORS",
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="Controlled splice, independent seeds from the development-set equivalent (DEV-008).",
    ),
    EvaluationCase(
        case_id="HOLD-007",
        split=_HOLD,
        data_source=_SYN,
        scenario_label=ScenarioLabel.HARD_NEGATIVE,
        claim_reason_category="OTHER",
        evidence=_recompressed("HOLD-001", quality=45),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition="INSUFFICIENT_EVIDENCE",
        expected_integrity_condition=("NO_INTEGRITY_CONCERN", "INTEGRITY_REVIEW"),
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2000.0,
        notes="Hard negative: a single, uniform, whole-image recompression of HOLD-001's evidence. Must "
        "not reach MANIPULATION_INDICATORS.",
    ),
    EvaluationCase(
        case_id="HOLD-008",
        split=_HOLD,
        data_source=_SYN,
        scenario_label=ScenarioLabel.INSUFFICIENT_EVIDENCE,
        claim_reason_category="OTHER",
        evidence=_tiny(seed=DATASET_SEED + 105),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="INSUFFICIENT_EVIDENCE",
        expected_claim_consistency_condition="INSUFFICIENT_EVIDENCE",
        expected_integrity_condition="INSUFFICIENT_EVIDENCE",
        expected_baseline_condition="INSUFFICIENT_EVIDENCE",
        claim_value_inr=1000.0,
        notes="A 20x20px image -- below every signal's minimum-usable-resolution threshold.",
    ),
    EvaluationCase(
        case_id="HOLD-009",
        split=_HOLD,
        data_source=_SYN,
        scenario_label=ScenarioLabel.HARD_NEGATIVE,
        claim_reason_category="DEFECTIVE",
        claimed_sku="DEMO-BACKPACK-001",
        evidence=_catalog("DEMO-HEADPHONES-001", quality=88),
        expected_reuse_condition="NO_PRIOR_MATCH",
        expected_sku_condition="SKU_REVIEW",
        expected_claim_consistency_condition="CLAIM_REVIEW",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=2500.0,
        notes="Hard negative: the two most visually confusable demo products, independent quality from "
        "the development-set equivalent (DEV-014). Must land in SKU_REVIEW.",
    ),
    EvaluationCase(
        case_id="HOLD-010",
        split=_HOLD,
        data_source=_SYN,
        scenario_label=ScenarioLabel.HARD_NEGATIVE,
        claim_reason_category="DEFECTIVE",
        claimed_sku="DEMO-HEADPHONES-001",
        evidence=_duplicate("HOLD-002"),
        prior_case_ids=("HOLD-002",),
        expected_reuse_condition="HIGH_SIMILARITY_REUSE",
        expected_sku_condition="SKU_MATCH",
        expected_claim_consistency_condition="CLAIM_REVIEW",
        expected_integrity_condition=_NOT_SCORED,
        expected_baseline_condition="BASELINE_ONLY",
        claim_value_inr=4000.0,
        notes="Hard negative, EXPECTED TO BE FLAGGED (not a bug): the same reference photo legitimately "
        "reused across two unrelated claims for the same correct product (see DEV-016's note).",
    ),
)


# --- Phase 2E-B: expected final risk-tier labels ---------------------------
#
# Pre-registered here, by SCENARIO CATEGORY, before app.aggregation was
# implemented or run against a single one of these cases. This mapping is
# never edited in response to an observed aggregator score -- see
# evaluation/calibrate_aggregation.py's module docstring for how weights are
# allowed to change (development set only) without ever touching these
# labels, and RISK_REGISTER.md's "Risk Aggregation" section for why that
# separation matters.
#
# Tuples are used wherever the scenario legitimately admits more than one
# defensible tier -- e.g. a single strong concern signal amid otherwise
# clean evidence is documented (task brief Section 9) as NOT automatically
# HIGH, so REUSED_EVIDENCE_EXACT etc. accept MEDIUM or HIGH rather than
# asserting one exact tier a reasonable design could legitimately land
# either side of.
_DEFAULT_EXPECTED_TIER_BY_LABEL: dict[ScenarioLabel, str | tuple[str, ...]] = {
    ScenarioLabel.CLEAN_LEGITIMATE: "LOW",
    ScenarioLabel.REUSED_EVIDENCE_EXACT: ("MEDIUM", "HIGH"),
    ScenarioLabel.REUSED_EVIDENCE_RECOMPRESSED: ("MEDIUM", "HIGH"),
    ScenarioLabel.SKU_MISMATCH: ("MEDIUM", "HIGH"),
    ScenarioLabel.CLAIM_EVIDENCE_MISMATCH: ("MEDIUM", "HIGH"),
    ScenarioLabel.DIGITAL_INTEGRITY_ANOMALY: ("MEDIUM", "HIGH"),
    ScenarioLabel.INSUFFICIENT_EVIDENCE: "MEDIUM",
    ScenarioLabel.HARD_NEGATIVE: ("LOW", "MEDIUM"),
}

# The three documented exceptions: cases deliberately built to demonstrate a
# KNOWN, ALREADY-DOCUMENTED signal limitation (RISK_REGISTER.md DEI-2 /
# REUSE-2) firing correctly. Scoring a "should be LOW" expectation against
# them would just re-assert the same known limitation as a fresh finding;
# None means "not scored for tier" (excluded from tier coverage/metrics),
# exactly like `_NOT_SCORED` above for per-signal expectations.
_EXPECTED_TIER_OVERRIDES: dict[str, str | tuple[str, ...] | None] = {
    "DEV-015": None,  # screenshot-like image -- known digital_evidence_integrity false positive (DEI-2)
    "DEV-016": None,  # legitimately-repeated reference photo -- known reuse flag (REUSE-2)
    "HOLD-010": None,  # same as DEV-016, in the frozen holdout
}


def _with_expected_tier(case: EvaluationCase) -> EvaluationCase:
    tier = (
        _EXPECTED_TIER_OVERRIDES[case.case_id]
        if case.case_id in _EXPECTED_TIER_OVERRIDES
        else _DEFAULT_EXPECTED_TIER_BY_LABEL[case.scenario_label]
    )
    return dataclasses.replace(case, expected_risk_tier=tier)


DEVELOPMENT_CASES: tuple[EvaluationCase, ...] = tuple(_with_expected_tier(c) for c in _DEVELOPMENT_CASES_RAW)
FROZEN_HOLDOUT_CASES: tuple[EvaluationCase, ...] = tuple(_with_expected_tier(c) for c in _FROZEN_HOLDOUT_CASES_RAW)


def all_cases() -> tuple[EvaluationCase, ...]:
    return DEVELOPMENT_CASES + FROZEN_HOLDOUT_CASES


def cases_by_id() -> dict[str, EvaluationCase]:
    return {case.case_id: case for case in all_cases()}


def _validate_dataset() -> None:
    """Fail fast, at import time, on any dataset-construction mistake --
    the class of bug this project has repeatedly cared about catching early
    (see MODEL-2 in RISK_REGISTER.md: a silent bug that looks like a clean
    result is the most dangerous defect class here). Also see
    tests/evaluation/test_dataset_split.py, which exercises every branch of
    this function explicitly rather than relying on import-time execution
    alone."""
    seen_ids: set[str] = set()
    for case in all_cases():
        if case.case_id in seen_ids:
            raise ValueError(f"Duplicate case_id in evaluation dataset: {case.case_id!r}")
        seen_ids.add(case.case_id)

    by_id = cases_by_id()
    for case in all_cases():
        referenced = set(case.prior_case_ids)
        if case.evidence.source_case_id:
            referenced.add(case.evidence.source_case_id)
        for other_id in referenced:
            if other_id not in by_id:
                raise ValueError(f"Case {case.case_id!r} references unknown case_id {other_id!r}")
            other = by_id[other_id]
            if other.split != case.split:
                raise ValueError(
                    f"Case {case.case_id!r} (split={case.split.value}) references case "
                    f"{other_id!r} from a DIFFERENT split ({other.split.value}) -- "
                    "cross-split references are forbidden (see RISK_REGISTER.md's "
                    "'Evaluation Protocol' leakage entries)."
                )
        if case.evidence.source_case_id and case.evidence.source_case_id not in case.prior_case_ids:
            # A derived fixture's source case does not itself need to be
            # uploaded as reuse-history (fixture rendering is independent of
            # the database) -- but it must still exist and be in-split,
            # checked above.
            pass


_validate_dataset()
