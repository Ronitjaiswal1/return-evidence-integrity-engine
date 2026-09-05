"""
Freeze mechanism for the frozen-holdout evaluation split -- Phase 2E-A.

The held-out test set must be frozen BEFORE any threshold is tuned against
it (see the package docstring and RISK_REGISTER.md's "Evaluation Protocol"
section). "Frozen" here means, concretely and checkably:

1. An immutable, canonical, JSON-serializable manifest of every frozen
   -holdout case (`build_manifest`), with a deterministic field order and
   no wall-clock-dependent content.
2. A committed copy of that manifest on disk (`frozen_holdout_manifest.json`
   in this directory) -- a snapshot taken once, at freeze time.
3. A SHA-256 hash of that manifest's canonical JSON, computed from the
   ACTUAL manifest content (never invented), recorded as a constant
   (`FROZEN_HOLDOUT_MANIFEST_SHA256`) below.
4. A test (`tests/evaluation/test_manifest_freeze.py`) that recomputes the
   manifest from `evaluation.dataset.FROZEN_HOLDOUT_CASES` (the live Python
   source) and asserts it byte-for-byte matches BOTH the committed JSON file
   AND the recorded hash constant. Any future edit to a frozen-holdout
   case's fields -- even a single field -- changes the computed hash and
   fails this test, forcing a deliberate, reviewed decision (bumping
   `DATASET_VERSION` and re-running the freeze procedure below) rather than
   a silent drift.

To (re-)freeze after a deliberate, reviewed dataset change:
    cd backend && source .venv/bin/activate
    python -m evaluation.manifest --write
This regenerates `frozen_holdout_manifest.json` and prints the new hash to
paste into `FROZEN_HOLDOUT_MANIFEST_SHA256` below -- it never auto-edits
this file, so the new hash is a visible, reviewable diff.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from evaluation.dataset import DATASET_VERSION, DEVELOPMENT_CASES, FROZEN_HOLDOUT_CASES
from evaluation.schema import EvaluationCase, SplitName

MANIFEST_PATH = Path(__file__).resolve().parent / "frozen_holdout_manifest.json"

# Computed by `python -m evaluation.manifest --write` from the actual
# FROZEN_HOLDOUT_CASES content below and pasted here deliberately -- this is
# not a placeholder and not invented; see test_manifest_freeze.py, which
# fails loudly if this constant ever stops matching the real content.
FROZEN_HOLDOUT_MANIFEST_SHA256 = "d866c993652f124988147a8470e94cb49a25951a236b5d7d90e2929dbc9af02d"

FREEZE_DATE = "2026-09-05"


def build_manifest(cases: tuple[EvaluationCase, ...], split: SplitName) -> dict:
    sorted_cases = sorted(cases, key=lambda c: c.case_id)
    return {
        "dataset_version": DATASET_VERSION,
        "split": split.value,
        "freeze_date": FREEZE_DATE,
        "case_count": len(sorted_cases),
        "cases": [case.to_manifest_dict() for case in sorted_cases],
    }


def canonical_json(manifest: dict) -> str:
    return json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def compute_manifest_hash(manifest: dict) -> str:
    return hashlib.sha256(canonical_json(manifest).encode("utf-8")).hexdigest()


def frozen_holdout_manifest() -> dict:
    return build_manifest(FROZEN_HOLDOUT_CASES, SplitName.FROZEN_HOLDOUT)


def development_manifest() -> dict:
    """Development-split manifest -- NOT frozen, NOT hash-checked. Provided
    for symmetry/reporting only; development cases may be freely revised in
    future phases without any re-freeze procedure."""
    return build_manifest(DEVELOPMENT_CASES, SplitName.DEVELOPMENT)


def _write_frozen_manifest_file() -> str:
    manifest = frozen_holdout_manifest()
    MANIFEST_PATH.write_text(canonical_json(manifest) + "\n", encoding="utf-8")
    return compute_manifest_hash(manifest)


if __name__ == "__main__":
    import sys

    if "--write" in sys.argv:
        computed_hash = _write_frozen_manifest_file()
        print(f"Wrote {MANIFEST_PATH}")
        print(f"manifest_sha256: {computed_hash}")
        print("Paste this into FROZEN_HOLDOUT_MANIFEST_SHA256 in evaluation/manifest.py if it changed.")
    else:
        print(f"Current frozen-holdout manifest hash: {compute_manifest_hash(frozen_holdout_manifest())}")
        print(f"Recorded FROZEN_HOLDOUT_MANIFEST_SHA256: {FROZEN_HOLDOUT_MANIFEST_SHA256}")
