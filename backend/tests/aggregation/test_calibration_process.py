"""
Verifies the actual calibration claim made in evaluation/calibrate_aggregation.py
and app/aggregation/config.py's AGGREGATION_V1 docstring: the locked
configuration achieves a perfect scenario-tier match rate on the
DEVELOPMENT split, using pre-registered expectations that were never
adjusted after the fact. This test never touches the frozen holdout --
that separation is exactly what's being protected.
"""
from __future__ import annotations

import tempfile

from app.aggregation.config import AGGREGATION_V1
from evaluation.calibrate_aggregation import evaluate_config
from evaluation.dataset import DEVELOPMENT_CASES, cases_by_id
from evaluation.harness import run_cases


def test_locked_config_matches_all_labeled_development_cases():
    by_id = cases_by_id()
    with tempfile.TemporaryDirectory() as evidence_dir, tempfile.TemporaryDirectory() as catalog_dir:
        results = run_cases(DEVELOPMENT_CASES, by_id, evidence_dir, catalog_dir)

    report = evaluate_config(results, AGGREGATION_V1, "locked config")
    assert report["mismatches"] == []
    assert report["match_rate"] == 1.0
    assert report["total_labeled"] > 0


def test_calibration_module_never_imports_frozen_holdout_cases():
    """The module's own namespace must never bind FROZEN_HOLDOUT_CASES (the
    string appears once in the module docstring as an explicit warning NOT
    to do this -- that prose mention is fine; an actual import binding it
    into the module's namespace is what this test forbids)."""
    import evaluation.calibrate_aggregation as calibration_module

    assert "FROZEN_HOLDOUT_CASES" not in calibration_module.__dict__

    source = open(calibration_module.__file__, encoding="utf-8").read()
    import_lines = [line for line in source.splitlines() if line.strip().startswith(("import ", "from "))]
    assert not any("FROZEN_HOLDOUT_CASES" in line for line in import_lines)
