"""
Evaluation CLI entrypoint -- Phase 2E-A.

Usage (from `backend/`, with the virtualenv active):

    python -m evaluation.run

Runs every implemented signal, through the real service-layer pipeline,
against both the development and frozen-holdout splits; writes
`evaluation/results/latest.json` and `evaluation/results/latest.md`; prints
a short summary to stdout. Requires no external services or network access
-- everything runs against an in-memory SQLite database created fresh for
each case (see harness.py).

Deterministic: re-running this command against an unchanged repository
state produces byte-identical `latest.json` (aside from the
`generated_at_utc` timestamp field) and `latest.md` output every time -- see
tests/evaluation/test_harness_determinism.py.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from evaluation.dataset import DEVELOPMENT_CASES, FROZEN_HOLDOUT_CASES, cases_by_id
from evaluation.harness import run_cases
from evaluation.manifest import FROZEN_HOLDOUT_MANIFEST_SHA256, compute_manifest_hash, frozen_holdout_manifest
from evaluation.report import build_report, render_markdown

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def run_evaluation() -> dict:
    by_id = cases_by_id()
    with tempfile.TemporaryDirectory() as evidence_dir, tempfile.TemporaryDirectory() as catalog_dir:
        dev_results = run_cases(DEVELOPMENT_CASES, by_id, evidence_dir, catalog_dir)
        holdout_results = run_cases(FROZEN_HOLDOUT_CASES, by_id, evidence_dir, catalog_dir)
    return build_report(dev_results, holdout_results)


def main() -> int:
    live_hash = compute_manifest_hash(frozen_holdout_manifest())
    if live_hash != FROZEN_HOLDOUT_MANIFEST_SHA256:
        print(
            "WARNING: frozen-holdout manifest hash does not match the recorded "
            f"FROZEN_HOLDOUT_MANIFEST_SHA256 ({FROZEN_HOLDOUT_MANIFEST_SHA256}); "
            f"computed {live_hash}. The frozen holdout may have been edited without "
            "going through the re-freeze procedure in evaluation/manifest.py.",
            file=sys.stderr,
        )

    report = run_evaluation()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "latest.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (RESULTS_DIR / "latest.md").write_text(render_markdown(report), encoding="utf-8")

    print(f"Dataset version: {report['dataset']['dataset_version']}")
    print(
        f"Development cases: {report['dataset']['development_case_count']}  "
        f"Frozen holdout cases: {report['dataset']['frozen_holdout_case_count']}"
    )
    print(f"Frozen holdout integrity: {'INTACT' if report['dataset']['frozen_holdout_integrity_intact'] else 'MISMATCH'}")
    for split_key in ("development", "frozen_holdout"):
        print(f"\n{split_key}:")
        for signal_name, m in report[split_key]["metrics"].items():
            print(
                f"  {signal_name}: scenario_match_rate={m['scenario_match_rate']} "
                f"({m['scenario_matches']}/{m['labeled_cases']}), coverage={m['coverage']}"
            )
    print(f"\nWrote {RESULTS_DIR / 'latest.json'}")
    print(f"Wrote {RESULTS_DIR / 'latest.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
