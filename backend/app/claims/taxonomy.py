"""
Claim taxonomy for the claim/evidence consistency signal -- Phase 2C.

Maps a return claim onto a small, explainable taxonomy of claim types, and
defines what kind of visual evidence each type could plausibly be confirmed
or contradicted by. This is Layer 1 of the two-layer design described in
app.signals.claim_evidence_consistency: a deterministic rule/keyword
classifier that works completely independently of any model.

Taxonomy (kept deliberately small -- see the Phase 2C task brief Section 2):
    DAMAGED_PRODUCT, WRONG_PRODUCT, MISSING_PART, DEFECTIVE_PRODUCT,
    INCORRECT_ITEM, EMPTY_PACKAGE, OTHER

Mapping from the existing `ClaimReasonCategory` (app.models.claim.py):

    ClaimReasonCategory.DAMAGED           -> DAMAGED_PRODUCT
    ClaimReasonCategory.WRONG_ITEM        -> WRONG_PRODUCT
    ClaimReasonCategory.NOT_AS_DESCRIBED  -> INCORRECT_ITEM
    ClaimReasonCategory.DEFECTIVE         -> DEFECTIVE_PRODUCT
    ClaimReasonCategory.OTHER             -> OTHER

`ClaimReasonCategory` is deliberately NOT extended for this phase: two of
the seven taxonomy categories (MISSING_PART, EMPTY_PACKAGE) have no direct
equivalent among its five existing values, and adding them would touch the
Claim schema, the claim-creation API, and the frontend's reason dropdown --
well beyond this signal's scope for a distinction that free-text keyword
matching can already cover. MISSING_PART and EMPTY_PACKAGE are reached only
through a fixed keyword list checked against the claim's free-text
`claim_reason_text`, before falling back to the coarse-category mapping
above. This is a real, if limited, deterministic classifier -- a fixed
keyword list, not a model -- and honest about what it does not attempt: it
does not do general free-text understanding, sentiment analysis, or
multi-language matching. A claim whose free text doesn't happen to use one
of the listed keywords falls back to whatever its `claim_reason_category`
maps to (or OTHER), which is a known, documented limitation (see
RISK_REGISTER.md "Claim/Evidence Consistency Signal").
"""
from __future__ import annotations

import enum
from dataclasses import dataclass

from app.models.claim import ClaimReasonCategory


class ClaimTaxonomyCategory(str, enum.Enum):
    DAMAGED_PRODUCT = "DAMAGED_PRODUCT"
    WRONG_PRODUCT = "WRONG_PRODUCT"
    MISSING_PART = "MISSING_PART"
    DEFECTIVE_PRODUCT = "DEFECTIVE_PRODUCT"
    INCORRECT_ITEM = "INCORRECT_ITEM"
    EMPTY_PACKAGE = "EMPTY_PACKAGE"
    OTHER = "OTHER"


_CATEGORY_MAP: dict[ClaimReasonCategory, ClaimTaxonomyCategory] = {
    ClaimReasonCategory.DAMAGED: ClaimTaxonomyCategory.DAMAGED_PRODUCT,
    ClaimReasonCategory.WRONG_ITEM: ClaimTaxonomyCategory.WRONG_PRODUCT,
    ClaimReasonCategory.NOT_AS_DESCRIBED: ClaimTaxonomyCategory.INCORRECT_ITEM,
    ClaimReasonCategory.DEFECTIVE: ClaimTaxonomyCategory.DEFECTIVE_PRODUCT,
    ClaimReasonCategory.OTHER: ClaimTaxonomyCategory.OTHER,
}

# Fixed, documented keyword lists -- not a model, not free-text understanding.
_EMPTY_PACKAGE_KEYWORDS = (
    "empty box",
    "empty package",
    "empty parcel",
    "box was empty",
    "package was empty",
    "nothing inside",
    "nothing in the box",
)
_MISSING_PART_KEYWORDS = (
    "missing part",
    "missing piece",
    "missing accessory",
    "missing component",
    "missing charger",
    "missing cable",
    "part missing",
    "no charger",
    "no cable included",
)


def classify_claim(
    category: ClaimReasonCategory, claim_reason_text: str | None
) -> ClaimTaxonomyCategory:
    """Deterministic taxonomy classification -- no model, always available.

    Keyword matches on free text take priority over the coarse category
    mapping, since they're more specific (e.g. a DAMAGED-category claim
    whose text says "box arrived empty" is more usefully treated as
    EMPTY_PACKAGE for evidence-expectation purposes).
    """
    text = (claim_reason_text or "").lower()
    if any(keyword in text for keyword in _EMPTY_PACKAGE_KEYWORDS):
        return ClaimTaxonomyCategory.EMPTY_PACKAGE
    if any(keyword in text for keyword in _MISSING_PART_KEYWORDS):
        return ClaimTaxonomyCategory.MISSING_PART
    return _CATEGORY_MAP.get(category, ClaimTaxonomyCategory.OTHER)


@dataclass(frozen=True)
class EvidenceExpectation:
    """What kind of visual evidence a claim category could plausibly be
    confirmed or contradicted by -- a structured, explainable expectation,
    not a promise that the expectation can always be checked."""

    summary: str
    description: str
    # Whether this category's evidence check should defer to the
    # already-computed SKU-consistency signal (see
    # app.signals.claim_evidence_consistency) rather than image semantics.
    uses_sku_consistency: bool = False
    # Whether an optional Layer-2 semantic analyzer (if available) could
    # plausibly help resolve this category's ambiguity.
    supports_semantic_analysis: bool = True


_EVIDENCE_EXPECTATIONS: dict[ClaimTaxonomyCategory, EvidenceExpectation] = {
    ClaimTaxonomyCategory.DAMAGED_PRODUCT: EvidenceExpectation(
        summary="visible physical damage may be present",
        description=(
            "Evidence for a damage claim would ideally show a visible defect on the "
            "product itself, but damage is not always visible in a single photo."
        ),
    ),
    ClaimTaxonomyCategory.DEFECTIVE_PRODUCT: EvidenceExpectation(
        summary="visual evidence of the described defect may be needed",
        description=(
            "Evidence for a defect claim would ideally show the malfunction or fault "
            "described, but many defects (electrical, mechanical) are not visible at all."
        ),
    ),
    ClaimTaxonomyCategory.WRONG_PRODUCT: EvidenceExpectation(
        summary="evidence should be visually consistent with the expected/claimed product",
        description=(
            "Evidence for a wrong-product claim can be checked against the claimed "
            "product's catalog reference (see the SKU-consistency signal)."
        ),
        uses_sku_consistency=True,
        supports_semantic_analysis=False,
    ),
    ClaimTaxonomyCategory.INCORRECT_ITEM: EvidenceExpectation(
        summary="evidence should be visually consistent with the expected/claimed product",
        description=(
            "Evidence for an incorrect-item claim can be checked against the claimed "
            "product's catalog reference (see the SKU-consistency signal)."
        ),
        uses_sku_consistency=True,
        supports_semantic_analysis=False,
    ),
    ClaimTaxonomyCategory.MISSING_PART: EvidenceExpectation(
        summary="evidence may show package/product state but visual confirmation may be incomplete",
        description=(
            "A missing-part claim is often structurally hard to confirm from a single "
            "photo -- the absence of a small component is easy to miss and easy to "
            "misjudge either way."
        ),
    ),
    ClaimTaxonomyCategory.EMPTY_PACKAGE: EvidenceExpectation(
        summary="evidence should show package interior/contents condition",
        description=(
            "An empty-package claim would ideally show the opened package's interior "
            "clearly enough to judge whether contents are present."
        ),
    ),
    ClaimTaxonomyCategory.OTHER: EvidenceExpectation(
        summary="no specific visual expectation is defined for this claim type",
        description="This claim category has no structured evidence expectation in the current taxonomy.",
        supports_semantic_analysis=False,
    ),
}


def get_evidence_expectation(category: ClaimTaxonomyCategory) -> EvidenceExpectation:
    return _EVIDENCE_EXPECTATIONS[category]
