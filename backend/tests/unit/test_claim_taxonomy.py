from __future__ import annotations

from app.claims.taxonomy import (
    ClaimTaxonomyCategory,
    classify_claim,
    get_evidence_expectation,
)
from app.models.claim import ClaimReasonCategory


def test_damaged_maps_to_damaged_product():
    assert classify_claim(ClaimReasonCategory.DAMAGED, None) == ClaimTaxonomyCategory.DAMAGED_PRODUCT


def test_wrong_item_maps_to_wrong_product():
    assert classify_claim(ClaimReasonCategory.WRONG_ITEM, None) == ClaimTaxonomyCategory.WRONG_PRODUCT


def test_not_as_described_maps_to_incorrect_item():
    assert (
        classify_claim(ClaimReasonCategory.NOT_AS_DESCRIBED, None)
        == ClaimTaxonomyCategory.INCORRECT_ITEM
    )


def test_defective_maps_to_defective_product():
    assert classify_claim(ClaimReasonCategory.DEFECTIVE, None) == ClaimTaxonomyCategory.DEFECTIVE_PRODUCT


def test_other_maps_to_other():
    assert classify_claim(ClaimReasonCategory.OTHER, None) == ClaimTaxonomyCategory.OTHER


def test_empty_package_keyword_overrides_category():
    result = classify_claim(ClaimReasonCategory.OTHER, "The box was empty when it arrived.")
    assert result == ClaimTaxonomyCategory.EMPTY_PACKAGE


def test_missing_part_keyword_overrides_category():
    result = classify_claim(ClaimReasonCategory.DAMAGED, "Missing charger in the box.")
    assert result == ClaimTaxonomyCategory.MISSING_PART


def test_keyword_matching_is_case_insensitive():
    result = classify_claim(ClaimReasonCategory.OTHER, "NOTHING INSIDE THE BOX!!!")
    assert result == ClaimTaxonomyCategory.EMPTY_PACKAGE


def test_no_keyword_match_falls_back_to_category_mapping():
    result = classify_claim(ClaimReasonCategory.DAMAGED, "It looked fine but the screen doesn't work.")
    assert result == ClaimTaxonomyCategory.DAMAGED_PRODUCT


def test_none_text_does_not_crash():
    result = classify_claim(ClaimReasonCategory.WRONG_ITEM, None)
    assert result == ClaimTaxonomyCategory.WRONG_PRODUCT


def test_every_taxonomy_category_has_an_evidence_expectation():
    for category in ClaimTaxonomyCategory:
        expectation = get_evidence_expectation(category)
        assert expectation.summary
        assert expectation.description


def test_wrong_product_and_incorrect_item_use_sku_consistency():
    assert get_evidence_expectation(ClaimTaxonomyCategory.WRONG_PRODUCT).uses_sku_consistency is True
    assert get_evidence_expectation(ClaimTaxonomyCategory.INCORRECT_ITEM).uses_sku_consistency is True


def test_damage_and_defect_categories_do_not_use_sku_consistency():
    assert get_evidence_expectation(ClaimTaxonomyCategory.DAMAGED_PRODUCT).uses_sku_consistency is False
    assert get_evidence_expectation(ClaimTaxonomyCategory.DEFECTIVE_PRODUCT).uses_sku_consistency is False


def test_other_category_does_not_support_semantic_analysis():
    assert get_evidence_expectation(ClaimTaxonomyCategory.OTHER).supports_semantic_analysis is False
