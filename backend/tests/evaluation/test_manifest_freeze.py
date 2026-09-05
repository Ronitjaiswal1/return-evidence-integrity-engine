from __future__ import annotations

import json

from evaluation.dataset import FROZEN_HOLDOUT_CASES
from evaluation.manifest import (
    FROZEN_HOLDOUT_MANIFEST_SHA256,
    MANIFEST_PATH,
    build_manifest,
    canonical_json,
    compute_manifest_hash,
    frozen_holdout_manifest,
)
from evaluation.schema import EvaluationCase, SplitName


def test_recorded_hash_matches_live_frozen_holdout_cases():
    """The single most important test in this phase: the recorded
    FROZEN_HOLDOUT_MANIFEST_SHA256 constant must match a hash freshly
    computed from evaluation.dataset.FROZEN_HOLDOUT_CASES right now. If this
    fails, either the frozen holdout was edited without going through the
    re-freeze procedure, or the recorded hash was never real -- both are
    the exact failure mode this mechanism exists to catch."""
    live_hash = compute_manifest_hash(frozen_holdout_manifest())
    assert live_hash == FROZEN_HOLDOUT_MANIFEST_SHA256


def test_recorded_hash_matches_committed_manifest_file():
    committed_content = MANIFEST_PATH.read_text(encoding="utf-8")
    committed_manifest = json.loads(committed_content)
    assert compute_manifest_hash(committed_manifest) == FROZEN_HOLDOUT_MANIFEST_SHA256


def test_committed_manifest_file_matches_live_cases_byte_for_byte():
    committed_content = MANIFEST_PATH.read_text(encoding="utf-8").rstrip("\n")
    live_content = canonical_json(frozen_holdout_manifest())
    assert committed_content == live_content


def test_manifest_hash_changes_if_a_case_field_is_tampered_with():
    """Proves the freeze mechanism actually detects tampering rather than
    always trivially matching -- mutate one field of one frozen case and
    confirm the hash changes."""
    original_manifest = frozen_holdout_manifest()
    original_hash = compute_manifest_hash(original_manifest)

    tampered_case = FROZEN_HOLDOUT_CASES[0]
    import dataclasses

    mutated = dataclasses.replace(tampered_case, claim_value_inr=999999.0)
    mutated_cases = (mutated,) + FROZEN_HOLDOUT_CASES[1:]
    mutated_manifest = build_manifest(mutated_cases, SplitName.FROZEN_HOLDOUT)
    mutated_hash = compute_manifest_hash(mutated_manifest)

    assert mutated_hash != original_hash


def test_manifest_hash_changes_if_a_case_is_removed():
    original_hash = compute_manifest_hash(frozen_holdout_manifest())
    fewer_cases = FROZEN_HOLDOUT_CASES[:-1]
    fewer_hash = compute_manifest_hash(build_manifest(fewer_cases, SplitName.FROZEN_HOLDOUT))
    assert fewer_hash != original_hash


def test_manifest_is_order_independent_by_case_id():
    """build_manifest sorts by case_id internally, so passing the same
    cases in a different order must produce the identical manifest/hash --
    this guards against a future refactor accidentally making the freeze
    hash depend on Python tuple ordering rather than content."""
    forward = build_manifest(FROZEN_HOLDOUT_CASES, SplitName.FROZEN_HOLDOUT)
    reversed_cases = tuple(reversed(FROZEN_HOLDOUT_CASES))
    backward = build_manifest(reversed_cases, SplitName.FROZEN_HOLDOUT)
    assert compute_manifest_hash(forward) == compute_manifest_hash(backward)


def test_canonical_json_is_deterministic_across_calls():
    manifest = frozen_holdout_manifest()
    assert canonical_json(manifest) == canonical_json(manifest)


def test_frozen_holdout_case_count_matches_manifest():
    manifest = frozen_holdout_manifest()
    assert manifest["case_count"] == len(FROZEN_HOLDOUT_CASES)
    assert len(manifest["cases"]) == len(FROZEN_HOLDOUT_CASES)
