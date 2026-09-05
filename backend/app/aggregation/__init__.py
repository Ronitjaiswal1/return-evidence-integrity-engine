"""
Multi-signal risk aggregation -- Phase 2E-B.

Combines the five independent, already-implemented evidence-integrity
signals (`baseline_evidence_quality`, `evidence_reuse`, `sku_consistency`,
`claim_evidence_consistency`, `digital_evidence_integrity`) into one
transparent, deterministic `evidence_integrity_score` (0-100), a
`RiskTier` (LOW/MEDIUM/HIGH), and a `RecommendedAction`
(AUTO_APPROVE/MANUAL_REVIEW/HOLD_REQUEST_ADDITIONAL_EVIDENCE).

*** THIS DESCRIBES EVIDENCE RISK, NEVER CUSTOMER INTENT. *** No code path in
this package may produce or imply the words "fraud detected" or "customer is
fraudulent" -- see aggregator.py's explanation-generation and
tests/aggregation/test_aggregator.py's forbidden-phrase tests. A HIGH tier
means "this evidence needs a closer look before the claim is approved," not
a fraud determination.

Deliberately NOT an opaque/learned model: the combination formula is a
documented, inspectable weighted average (see `config.py` for every weight's
value and rationale) over signal-specific normalized risk values (see
`normalization.py`). No weight here is "statistically learned" -- there is
no real fraud-labeled dataset to learn from (see ARCHITECTURE.md Section
11) -- every weight is an engineering assumption, sanity-checked against
the development evaluation split only (see
`backend/evaluation/calibrate_aggregation.py`), never the frozen holdout.
"""
