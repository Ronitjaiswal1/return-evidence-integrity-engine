# Return Evidence Integrity Engine -- Evaluation Report

Generated: 2026-09-05T20:02:22.478988+00:00
Dataset version: `eval-v2`

## Methodology

All data in this report is DEMO/SYNTHETIC (see evaluation/schema.py's DataSource enum) -- deterministically generated, hand-curated evidence-integrity scenarios, not real merchant data and not real-world labeled return-fraud ground truth. No such dataset exists for this project (see ARCHITECTURE.md Section 11). Every metric below measures whether a SIGNAL's output matches this project's own documented, narrow claim for that signal on a CONTROLLED scenario -- e.g. whether the digital-evidence-integrity signal reports MANIPULATION_INDICATORS on a controlled splice fixture. No metric here measures, or may be cited as measuring, whether a customer committed return fraud. The frozen-holdout split (see evaluation/manifest.py) was never touched while any signal's thresholds were being chosen -- those thresholds were fixed in Phases 1 through 2D, before this evaluation protocol existed, using only hand-inspection of a handful of ad hoc fixtures documented in each phase's own PROJECT_STATE.md section; this phase's frozen holdout was authored afterward specifically so no future threshold change can be tuned against it.

## Dataset

- Development scenarios: 16
- Frozen holdout scenarios: 10
- Freeze date: 2026-09-05
- Frozen holdout manifest SHA-256 (recorded): `cd5ef8698efee76c48e34fd91b25ccd94745aecf5c80bf4493f9a6f4bcae142c`
- Frozen holdout manifest SHA-256 (computed now): `cd5ef8698efee76c48e34fd91b25ccd94745aecf5c80bf4493f9a6f4bcae142c`
- Frozen holdout integrity: **INTACT**

Scenario-label counts:

| Scenario label | Development | Frozen holdout |
|---|---|---|
| CLEAN_LEGITIMATE | 3 | 2 |
| REUSED_EVIDENCE_EXACT | 1 | 1 |
| REUSED_EVIDENCE_RECOMPRESSED | 1 | 0 |
| SKU_MISMATCH | 1 | 1 |
| CLAIM_EVIDENCE_MISMATCH | 1 | 1 |
| DIGITAL_INTEGRITY_ANOMALY | 1 | 1 |
| INSUFFICIENT_EVIDENCE | 1 | 1 |
| HARD_NEGATIVE | 7 | 3 |

## Risk aggregation configuration

- Aggregation version: `aggregation-v1`
- Tier thresholds: LOW >= 80.0, MEDIUM >= 55.0, else HIGH (score range 0-100, 100 = strongest evidence integrity)
- Minimum coverage for a LOW tier: 0.5
- Signal weights:
  - `baseline_evidence_quality`: 0.1 (ENGINEERING_ASSUMPTION)
  - `evidence_reuse`: 0.3 (DEVELOPMENT_CALIBRATED)
  - `sku_consistency`: 0.3 (DEVELOPMENT_CALIBRATED)
  - `claim_evidence_consistency`: 0.2 (ENGINEERING_ASSUMPTION)
  - `digital_evidence_integrity`: 0.1 (DEVELOPMENT_CALIBRATED)

## Development split results (16 cases)

### Scenario decision performance (aggregator tier, NOT fraud-detection accuracy)

- Tier scenario match rate: 1.0000 (14/14)
- Tier distribution: {'LOW': 9, 'MEDIUM': 3, 'HIGH': 4}
- Auto-approve rate (LOW tier): 0.5625
- Manual-review-or-hold rate (MEDIUM+HIGH tier): 0.4375
- False-auto-approval cases (LOW tier assigned, scenario expected review/hold): none
- False-high-risk cases (HIGH tier assigned, scenario expected to stay clear of HIGH): none
- Average potential exposure (INR) by tier (illustrative, assumption-based):
  - LOW: 3833.3300
  - MEDIUM: 2000.0000
  - HIGH: 2500.0000

Tier confusion matrix (expected label -> actual tier counts):

- `LOW` -> LOW=3
- `LOW|MEDIUM` -> LOW=5
- `MEDIUM` -> MEDIUM=1
- `MEDIUM|HIGH` -> HIGH=3, MEDIUM=2

### Merchant economics rollup (Phase 2F, DEMO ASSUMPTION parameters -- not validated)

- Cases with a recorded claim value: 16/16
- Total claim value (INR): 50500.0000
- Total potential exposure (INR): 50500.0000
- Total estimated avoidable loss (INR): 6890.0000
- Total estimated review cost (INR): 280.0000
- Total estimated false-positive cost (INR): 660.0000
- Total expected net savings (INR): 5260.0000
- Assumptions version: `economics-v1`

### `baseline_evidence_quality`

- Coverage (cases with a documented expectation for this signal): 1.0000 (16/16)
- Scenario match rate (actual status within documented expectation): 1.0000 (16/16)
- Insufficient-evidence rate: 0.0625
- Abstention rate (deliberate ask-a-human status): 0.0000
- Error rate: 0.0000

Confusion matrix (expected label -> actual status counts):

- `BASELINE_ONLY` -> BASELINE_ONLY=15
- `INSUFFICIENT_EVIDENCE` -> INSUFFICIENT_EVIDENCE=1

### `evidence_reuse`

- Coverage (cases with a documented expectation for this signal): 1.0000 (16/16)
- Scenario match rate (actual status within documented expectation): 1.0000 (16/16)
- Insufficient-evidence rate: 0.0000
- Abstention rate (deliberate ask-a-human status): 0.0000
- Error rate: 0.0000
- Binary flag metrics (from 15 unambiguously-labeled cases): precision=1.0000, recall=1.0000, false_positive_rate=0.0000, specificity=1.0000
  - Confusion counts: TP=2, FP=0, TN=13, FN=0

Confusion matrix (expected label -> actual status counts):

- `HIGH_SIMILARITY_REUSE` -> HIGH_SIMILARITY_REUSE=2
- `NO_PRIOR_MATCH` -> NO_PRIOR_MATCH=13
- `POSSIBLE_REUSE|HIGH_SIMILARITY_REUSE` -> HIGH_SIMILARITY_REUSE=1

### `sku_consistency`

- Coverage (cases with a documented expectation for this signal): 1.0000 (16/16)
- Scenario match rate (actual status within documented expectation): 1.0000 (16/16)
- Insufficient-evidence rate: 0.5000
- Abstention rate (deliberate ask-a-human status): 0.0625
- Error rate: 0.0000
- Binary flag metrics (from 7 unambiguously-labeled cases): precision=1.0000, recall=1.0000, false_positive_rate=0.0000, specificity=1.0000
  - Confusion counts: TP=2, FP=0, TN=5, FN=0

Confusion matrix (expected label -> actual status counts):

- `INSUFFICIENT_EVIDENCE` -> INSUFFICIENT_EVIDENCE=8
- `SKU_MATCH` -> SKU_MATCH=5
- `SKU_MISMATCH` -> SKU_MISMATCH=2
- `SKU_REVIEW` -> SKU_REVIEW=1

### `claim_evidence_consistency`

- Coverage (cases with a documented expectation for this signal): 1.0000 (16/16)
- Scenario match rate (actual status within documented expectation): 1.0000 (16/16)
- Insufficient-evidence rate: 0.3125
- Abstention rate (deliberate ask-a-human status): 0.4375
- Error rate: 0.0000
- Binary flag metrics (from 4 unambiguously-labeled cases): precision=1.0000, recall=1.0000, false_positive_rate=0.0000, specificity=1.0000
  - Confusion counts: TP=1, FP=0, TN=3, FN=0

Confusion matrix (expected label -> actual status counts):

- `CLAIM_CONSISTENT` -> CLAIM_CONSISTENT=3
- `CLAIM_EVIDENCE_MISMATCH` -> CLAIM_EVIDENCE_MISMATCH=1
- `CLAIM_REVIEW` -> CLAIM_REVIEW=4
- `CLAIM_REVIEW|CLAIM_CONSISTENT` -> CLAIM_REVIEW=3
- `INSUFFICIENT_EVIDENCE` -> INSUFFICIENT_EVIDENCE=5

### `digital_evidence_integrity`

- Coverage (cases with a documented expectation for this signal): 0.5000 (8/16)
- Scenario match rate (actual status within documented expectation): 0.8750 (7/8)
  - Mismatched cases: DEV-015
- Insufficient-evidence rate: 0.0625
- Abstention rate (deliberate ask-a-human status): 0.0000
- Error rate: 0.0000
- Binary flag metrics (from 6 unambiguously-labeled cases): precision=0.5000, recall=1.0000, false_positive_rate=0.2000, specificity=0.8000
  - Confusion counts: TP=1, FP=1, TN=4, FN=0
  - False-positive cases: DEV-015
  - Observed false-positive claim value at risk (illustrative, ASSUMPTION-based, not a validated cost model): INR 2000.0000

Confusion matrix (expected label -> actual status counts):

- `INSUFFICIENT_EVIDENCE` -> INSUFFICIENT_EVIDENCE=1
- `MANIPULATION_INDICATORS` -> MANIPULATION_INDICATORS=1
- `NO_INTEGRITY_CONCERN` -> MANIPULATION_INDICATORS=1, NO_INTEGRITY_CONCERN=4
- `NO_INTEGRITY_CONCERN|INTEGRITY_REVIEW` -> NO_INTEGRITY_CONCERN=1

## Frozen holdout split results (10 cases)

### Scenario decision performance (aggregator tier, NOT fraud-detection accuracy)

- Tier scenario match rate: 1.0000 (9/9)
- Tier distribution: {'LOW': 4, 'MEDIUM': 4, 'HIGH': 2}
- Auto-approve rate (LOW tier): 0.4000
- Manual-review-or-hold rate (MEDIUM+HIGH tier): 0.6000
- False-auto-approval cases (LOW tier assigned, scenario expected review/hold): none
- False-high-risk cases (HIGH tier assigned, scenario expected to stay clear of HIGH): none
- Average potential exposure (INR) by tier (illustrative, assumption-based):
  - LOW: 2625.0000
  - MEDIUM: 8250.0000
  - HIGH: 3000.0000

Tier confusion matrix (expected label -> actual tier counts):

- `LOW` -> LOW=2
- `LOW|MEDIUM` -> LOW=2
- `MEDIUM` -> MEDIUM=1
- `MEDIUM|HIGH` -> HIGH=1, MEDIUM=3

### Merchant economics rollup (Phase 2F, DEMO ASSUMPTION parameters -- not validated)

- Cases with a recorded claim value: 10/10
- Total claim value (INR): 49500.0000
- Total potential exposure (INR): 49500.0000
- Total estimated avoidable loss (INR): 9810.0000
- Total estimated review cost (INR): 240.0000
- Total estimated false-positive cost (INR): 630.0000
- Total expected net savings (INR): 8730.0000
- Assumptions version: `economics-v1`

### `baseline_evidence_quality`

- Coverage (cases with a documented expectation for this signal): 1.0000 (10/10)
- Scenario match rate (actual status within documented expectation): 1.0000 (10/10)
- Insufficient-evidence rate: 0.1000
- Abstention rate (deliberate ask-a-human status): 0.0000
- Error rate: 0.0000

Confusion matrix (expected label -> actual status counts):

- `BASELINE_ONLY` -> BASELINE_ONLY=9
- `INSUFFICIENT_EVIDENCE` -> INSUFFICIENT_EVIDENCE=1

### `evidence_reuse`

- Coverage (cases with a documented expectation for this signal): 1.0000 (10/10)
- Scenario match rate (actual status within documented expectation): 1.0000 (10/10)
- Insufficient-evidence rate: 0.0000
- Abstention rate (deliberate ask-a-human status): 0.0000
- Error rate: 0.0000
- Binary flag metrics (from 10 unambiguously-labeled cases): precision=1.0000, recall=1.0000, false_positive_rate=0.0000, specificity=1.0000
  - Confusion counts: TP=2, FP=0, TN=8, FN=0

Confusion matrix (expected label -> actual status counts):

- `HIGH_SIMILARITY_REUSE` -> HIGH_SIMILARITY_REUSE=2
- `NO_PRIOR_MATCH` -> NO_PRIOR_MATCH=8

### `sku_consistency`

- Coverage (cases with a documented expectation for this signal): 1.0000 (10/10)
- Scenario match rate (actual status within documented expectation): 1.0000 (10/10)
- Insufficient-evidence rate: 0.5000
- Abstention rate (deliberate ask-a-human status): 0.1000
- Error rate: 0.0000
- Binary flag metrics (from 4 unambiguously-labeled cases): precision=1.0000, recall=1.0000, false_positive_rate=0.0000, specificity=1.0000
  - Confusion counts: TP=2, FP=0, TN=2, FN=0

Confusion matrix (expected label -> actual status counts):

- `INSUFFICIENT_EVIDENCE` -> INSUFFICIENT_EVIDENCE=5
- `SKU_MATCH` -> SKU_MATCH=2
- `SKU_MISMATCH` -> SKU_MISMATCH=2
- `SKU_REVIEW` -> SKU_REVIEW=1

### `claim_evidence_consistency`

- Coverage (cases with a documented expectation for this signal): 1.0000 (10/10)
- Scenario match rate (actual status within documented expectation): 1.0000 (10/10)
- Insufficient-evidence rate: 0.3000
- Abstention rate (deliberate ask-a-human status): 0.6000
- Error rate: 0.0000
- Binary flag metrics (from 1 unambiguously-labeled cases): precision=1.0000, recall=1.0000, false_positive_rate=NOT_AVAILABLE, specificity=NOT_AVAILABLE
  - Confusion counts: TP=1, FP=0, TN=0, FN=0

Confusion matrix (expected label -> actual status counts):

- `CLAIM_EVIDENCE_MISMATCH` -> CLAIM_EVIDENCE_MISMATCH=1
- `CLAIM_REVIEW` -> CLAIM_REVIEW=4
- `CLAIM_REVIEW|CLAIM_CONSISTENT` -> CLAIM_REVIEW=2
- `INSUFFICIENT_EVIDENCE` -> INSUFFICIENT_EVIDENCE=3

### `digital_evidence_integrity`

- Coverage (cases with a documented expectation for this signal): 0.5000 (5/10)
- Scenario match rate (actual status within documented expectation): 1.0000 (5/5)
- Insufficient-evidence rate: 0.1000
- Abstention rate (deliberate ask-a-human status): 0.0000
- Error rate: 0.0000
- Binary flag metrics (from 3 unambiguously-labeled cases): precision=1.0000, recall=1.0000, false_positive_rate=0.0000, specificity=1.0000
  - Confusion counts: TP=1, FP=0, TN=2, FN=0

Confusion matrix (expected label -> actual status counts):

- `INSUFFICIENT_EVIDENCE` -> INSUFFICIENT_EVIDENCE=1
- `MANIPULATION_INDICATORS` -> MANIPULATION_INDICATORS=1
- `NO_INTEGRITY_CONCERN` -> NO_INTEGRITY_CONCERN=2
- `NO_INTEGRITY_CONCERN|INTEGRITY_REVIEW` -> NO_INTEGRITY_CONCERN=1

## Limitations

- No real-world return-fraud ground truth exists for this project; every case here is synthetic and 'true by construction' (we know what we built it to look like), never 'true because it reflects real customer behavior.'
- 26 hand-authored scenarios (16 development + 10 frozen holdout) is enough to sanity-check each signal's designed behavior on the cases it was built for, not enough for a statistically powered precision/recall estimate -- every ratio below should be read alongside its N, not in isolation.
- A signal's 'scenario match rate' or binary precision/recall measures agreement with THIS PROJECT'S OWN documented expected behavior, not agreement with any external or real-world label.
- The demo product catalog's flat-color, hard-edge reference images are a documented false-positive trigger for the digital-evidence-integrity signal (see RISK_REGISTER.md DEI-2) -- cases whose evidence is catalog-derived leave that signal unscored (labeled UNLABELED / not counted toward its coverage) rather than being forced into a metric the fixture type cannot fairly support. One case (DEV-015) deliberately keeps a real expectation on a similarly-affected fixture specifically to surface this as an observed finding -- see that case's mismatch in the digital_evidence_integrity confusion matrix below.
- This phase does not implement risk aggregation, an Evidence Integrity Score, or LOW/MEDIUM/HIGH tiering -- there is no combined-system metric to report, by design (see TODO.md Phase 2E-B).
- The false-positive claim-value figures below are illustrative only, built from an assumed `claim_value_inr` per case, not an observed or validated financial figure.
- The 'scenario decision performance' figures (Phase 2E-B) measure the risk aggregator's tier decision against this project's own pre-registered expected tier per scenario -- NOT fraud -detection accuracy. No real fraud-outcome dataset exists to validate against.
- aggregation-v1's weights and thresholds were selected using development scenarios only (see evaluation/calibrate_aggregation.py); the frozen holdout's scenario decision performance below is a one-time, post-lock measurement, never fed back into weight/threshold selection.
- The 'merchant economics' rollup (Phase 2F, economics-v1) is built entirely from DEMO ASSUMPTION parameters (see app/economics/config.py) -- manual review cost, false-positive cost, and per-tier avoidable-loss rates -- none calibrated against real merchant operations or real fraud-outcome data, none of which exists for this project. These totals describe 'what this economic model implies about this synthetic dataset,' never a measured or predicted real-world saving; they are also never used to tune any risk threshold or weight (risk calibration and economic assumptions are kept fully separate -- see economics_metrics.py's own docstring).
