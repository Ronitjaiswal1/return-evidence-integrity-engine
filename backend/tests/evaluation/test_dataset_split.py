from __future__ import annotations

import pytest

from evaluation.dataset import DEVELOPMENT_CASES, FROZEN_HOLDOUT_CASES, _validate_dataset, all_cases, cases_by_id
from evaluation.fixtures import render_fixture
from evaluation.harness import FixtureCache
from evaluation.schema import DataSource, EvaluationCase, EvidenceFixtureSpec, FixtureKind, ScenarioLabel, SplitName


def test_no_duplicate_case_ids_across_or_within_splits():
    ids = [case.case_id for case in all_cases()]
    assert len(ids) == len(set(ids)), "duplicate case_id found in the evaluation dataset"


def test_development_and_frozen_holdout_are_disjoint_id_sets():
    dev_ids = {c.case_id for c in DEVELOPMENT_CASES}
    hold_ids = {c.case_id for c in FROZEN_HOLDOUT_CASES}
    assert dev_ids.isdisjoint(hold_ids)


def test_every_case_is_in_exactly_one_split_list():
    for case in DEVELOPMENT_CASES:
        assert case.split == SplitName.DEVELOPMENT
    for case in FROZEN_HOLDOUT_CASES:
        assert case.split == SplitName.FROZEN_HOLDOUT


def test_no_cross_split_prior_case_references():
    by_id = cases_by_id()
    for case in all_cases():
        for prior_id in case.prior_case_ids:
            assert by_id[prior_id].split == case.split, (
                f"{case.case_id} ({case.split.value}) declares prior_case_ids referencing "
                f"{prior_id} from a different split -- this is a leakage risk between splits"
            )


def test_no_cross_split_fixture_source_references():
    by_id = cases_by_id()
    for case in all_cases():
        source = case.evidence.source_case_id
        if source is not None:
            assert by_id[source].split == case.split, (
                f"{case.case_id} ({case.split.value}) derives its evidence from {source}, which is "
                "in a different split -- a holdout case must never depend on development-set "
                "imagery, or vice versa"
            )


def test_all_referenced_case_ids_exist():
    by_id = cases_by_id()
    for case in all_cases():
        for prior_id in case.prior_case_ids:
            assert prior_id in by_id
        if case.evidence.source_case_id is not None:
            assert case.evidence.source_case_id in by_id


def test_no_duplicate_rendered_evidence_bytes_across_splits_except_declared_hard_negatives():
    """Two cases in DIFFERENT splits must never render byte-identical
    evidence by coincidence -- that would silently let a holdout case's
    exact image also appear in development (or vice versa), quietly
    weakening the split's independence. Every case that deliberately
    reuses another case's bytes does so via a same-split `source_case_id`/
    `prior_case_ids` reference (enforced by the tests above), so this
    check should never find a legitimate collision."""
    by_id = {case.case_id: case for case in all_cases()}
    cache = FixtureCache(by_id)
    hash_to_split: dict[bytes, str] = {}
    for case in all_cases():
        data = cache.resolve(case.case_id)
        digest = data  # exact bytes, not just a hash, for a small dataset this is fine
        if digest in hash_to_split and hash_to_split[digest] != case.split.value:
            pytest.fail(
                f"Case {case.case_id} ({case.split.value}) renders evidence byte-identical to a "
                f"case in split {hash_to_split[digest]} -- cross-split image leakage"
            )
        hash_to_split.setdefault(digest, case.split.value)


def test_validate_dataset_rejects_duplicate_case_id(monkeypatch):
    dup = DEVELOPMENT_CASES[0]
    duplicate_case = EvaluationCase(
        case_id=dup.case_id,
        split=dup.split,
        data_source=dup.data_source,
        scenario_label=dup.scenario_label,
        claim_reason_category=dup.claim_reason_category,
        evidence=dup.evidence,
    )
    monkeypatch.setattr(
        "evaluation.dataset.all_cases", lambda: DEVELOPMENT_CASES + (duplicate_case,)
    )
    with pytest.raises(ValueError, match="Duplicate case_id"):
        _validate_dataset()


def test_validate_dataset_rejects_unknown_reference(monkeypatch):
    bad_case = EvaluationCase(
        case_id="DEV-999",
        split=SplitName.DEVELOPMENT,
        data_source=DataSource.DEMO_SYNTHETIC,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="OTHER",
        evidence=EvidenceFixtureSpec(kind=FixtureKind.DUPLICATE_EXACT, source_case_id="NOT-A-REAL-CASE"),
    )
    monkeypatch.setattr("evaluation.dataset.all_cases", lambda: DEVELOPMENT_CASES + (bad_case,))
    with pytest.raises(ValueError, match="unknown case_id"):
        _validate_dataset()


def test_validate_dataset_rejects_cross_split_reference(monkeypatch):
    bad_case = EvaluationCase(
        case_id="DEV-998",
        split=SplitName.DEVELOPMENT,
        data_source=DataSource.DEMO_SYNTHETIC,
        scenario_label=ScenarioLabel.CLEAN_LEGITIMATE,
        claim_reason_category="OTHER",
        evidence=EvidenceFixtureSpec(kind=FixtureKind.DUPLICATE_EXACT, source_case_id=FROZEN_HOLDOUT_CASES[0].case_id),
    )
    monkeypatch.setattr("evaluation.dataset.all_cases", lambda: DEVELOPMENT_CASES + FROZEN_HOLDOUT_CASES + (bad_case,))
    with pytest.raises(ValueError, match="DIFFERENT split"):
        _validate_dataset()


def test_every_scenario_label_appears_at_least_once():
    labels_present = {case.scenario_label for case in all_cases()}
    assert labels_present == set(ScenarioLabel)


def test_development_set_covers_more_hard_negatives_than_holdout():
    """Not a hard scientific requirement, just documents the deliberate
    curation choice: development carries the broader hard-negative coverage
    since it is revisable, while holdout stays small and frozen."""
    dev_hard_negatives = sum(1 for c in DEVELOPMENT_CASES if c.scenario_label == ScenarioLabel.HARD_NEGATIVE)
    hold_hard_negatives = sum(1 for c in FROZEN_HOLDOUT_CASES if c.scenario_label == ScenarioLabel.HARD_NEGATIVE)
    assert dev_hard_negatives >= hold_hard_negatives
    assert dev_hard_negatives >= 3
    assert hold_hard_negatives >= 1
