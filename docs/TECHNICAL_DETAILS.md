# Technical details: signals, aggregation, economics and evaluation

> Back to the [project README](../README.md). Design docs referenced below (`ARCHITECTURE.md`, `RISK_REGISTER.md`, ...) live in the repository root.

A defensive merchant risk system for evaluating return/refund evidence. See `ARCHITECTURE.md` for
the full design, `PROJECT_STATE.md` for the current build status, `IMPLEMENTATION_PLAN.md` for the
phased build order, and `RISK_REGISTER.md` for tracked risks.

**Current status: Phase 2G (final red-team and submission hardening complete).** Five real signals are implemented end-to-end — a baseline
evidence-quality check (sharpness + resolution), a digital evidence integrity check (forensic +
metadata indicators of possible manipulation), an evidence-reuse (recycling) check
(perceptual-hash similarity against previously submitted evidence), a product/SKU consistency
check (visual similarity against a small demo product catalog), and a claim/evidence consistency
check (does the evidence support the stated return reason). All four signals named in
`ARCHITECTURE.md` now exist, a frozen evaluation protocol (see "Evaluation Methodology" below)
measures each of them against a hand-curated scenario dataset, a transparent risk aggregator (see
"Evidence Integrity Score" below) combines all five into one score, a LOW/MEDIUM/HIGH tier, and a
recommended action, and a merchant-economics layer (see "Merchant Economics" below) translates that
tier into a decision-support estimate of financial impact. Nothing in this codebase claims to
detect fraud yet — see `TODO.md` for exactly what remains.

## What works right now

Merchant → create/select a return claim (optionally tagging it with a claim reason, a demo-catalog
product SKU, and a claim value in INR) → upload an evidence photo → backend validates and
preprocesses it → runs all five implemented signals (evidence quality, digital evidence integrity,
evidence reuse, SKU consistency, claim/evidence consistency) → a risk aggregator combines them into
an Evidence Integrity Score, risk tier, and recommended action → a merchant-economics layer
estimates potential exposure, expected avoidable loss, review cost, and expected net savings →
frontend displays the combined assessment above all five individual signal results. This is a real,
working vertical slice, not a mock.

## The digital evidence integrity signal

**What it does:** reports measurable indicators of digital manipulation, synthetic generation, or
metadata/image-integrity anomalies in a submitted evidence photo. It is **not a generic "AI image
detector"** and **not a fraud detector** — it never states or implies "customer fraud," "fraudulent
return," "malicious customer," or "fabricated claim." Four indicator groups feed one blended concern
score:

- **Error-Level-Analysis (ELA) local-anomaly indicator** — resaves the image at a fixed reference
  JPEG quality and measures how far the most extreme region's re-compression error deviates from the
  image's overall error. A uniform, single-generation photo (or one that was simply, uniformly
  recompressed a second time) produces a spatially even error map; a region that was compressed
  independently before being pasted into the rest of the image (a splice) typically stands out. This
  is the strongest, most discriminative indicator this baseline can genuinely compute.
- **Per-cell noise/texture-consistency indicator** — a second, independent, corroborating check for
  regions with a distinctly different noise character than their surroundings.
- **JPEG quantization-table indicator** — purely descriptive diagnostic data; does not attempt to
  reverse-engineer a "JPEG quality" percentage.
- **EXIF metadata-anomaly indicators** — an editing-software name marker in the `Software` tag, and a
  logically inconsistent timestamp pair. **Missing EXIF alone is never treated as suspicious** — most
  legitimate upload pipelines (WhatsApp, browsers, screenshots) strip it entirely from perfectly
  ordinary photos.

Result is one of `NO_INTEGRITY_CONCERN`, `INTEGRITY_REVIEW`, `MANIPULATION_INDICATORS`, or
`INSUFFICIENT_EVIDENCE` (image too small for the grid-based indicators to compute reliably). The
four indicators are blended with documented, non-validated weights chosen so that **a single weak
indicator alone can never reach `MANIPULATION_INDICATORS`** — only multiple corroborating indicators
together can.

**What it does NOT prove:** that the customer digitally altered the evidence, or that anything wrong
happened. `MANIPULATION_INDICATORS` means *"this image contains measurable characteristics
associated with possible digital editing or image-integrity anomalies — verify manually,"* never
*"the customer fabricated this."* It also cannot detect a cleanly, wholly AI-generated image that was
never independently compressed or composited (there's no local splice seam for these indicators to
find), and it is prone to false positives on flat-color, hard-edge synthetic images (screenshots,
simple graphics) that lack natural photographic noise. See `app/signals/digital_evidence_integrity.py`'s
module docstring and `RISK_REGISTER.md`'s "Digital Evidence Integrity Signal" section for the full
list of known failure modes.

**Optional Layer 2 (not implemented):** a `DigitalIntegrityModelAnalyzer` interface for a future
local, pretrained manipulation-detection model is defined and fully wired into the scoring logic,
but ships only with a `NullModelAnalyzer` default (always unavailable) — this project's dependencies
remain Pillow + numpy only, and adding an ML framework, a paid API, or a heavy model download was
judged out of scope for this phase.

### Testing the digital-evidence-integrity signal specifically

```bash
cd backend && source .venv/bin/activate
pytest tests/unit/test_metadata_forensics.py tests/unit/test_forensic_features.py tests/unit/test_digital_evidence_integrity_signal.py -v
```

Or manually, via the API: upload a normal photo, analyze it (expect `NO_INTEGRITY_CONCERN`), then
upload a copy that was uniformly recompressed at a different JPEG quality (expect the same — ordinary
recompression is never flagged), then upload an image with a genuinely spliced/pasted region (expect
`MANIPULATION_INDICATORS`), and check the `digital_evidence_integrity` signal in each response.

## The evidence-reuse signal

**What it does:** flags evidence that is identical or visually near-identical to evidence
previously submitted — on this claim or any other claim in the system. It computes a perceptual
hash (pHash) of every uploaded image and compares it, by Hamming distance, against every prior
upload. A byte-for-byte identical file is always flagged; a visually similar file (resized,
recompressed, lightly edited) is flagged if the hashes are close enough.

**What it does NOT prove:** that the customer committed fraud, or that anything wrong happened at
all. A match means *"this evidence has been seen before and requires a closer look"* — never
*"this customer is a fraudster."* Legitimate, non-fraudulent reasons for a match include: the
customer re-uploading the same photo after a failed submission, multiple photos of the same item
within one claim, a common manufacturer/stock product photo, or a coincidental visual similarity.
The signal's explanation text says this explicitly every time, and the UI never states or implies
otherwise. See `app/signals/evidence_reuse.py` for the full reasoning and `RISK_REGISTER.md`'s
"Evidence Reuse Signal" section for the known failure modes (transformations that defeat the hash,
legitimate repeated photos, unvalidated thresholds, cross-claim privacy).

**Method:** a 64-bit perceptual hash via a numpy-only 2D DCT-II (no external hashing library, no
embeddings, no vector database — see `IMPLEMENTATION_PLAN.md` for that upgrade path). Three
possible outcomes: `NO_PRIOR_MATCH`, `POSSIBLE_REUSE`, `HIGH_SIMILARITY_REUSE`, based on Hamming
distance thresholds that are a **documented engineering baseline** (see `app/config.py`), not a
value validated against any real fraud-labeled dataset — none exists for this project.

### Testing the reuse signal specifically

```bash
cd backend && source .venv/bin/activate
pytest tests/unit/test_perceptual_hash.py tests/unit/test_evidence_reuse_signal.py tests/unit/test_analysis_service.py -v
```

Or manually, via the API: create two claims, upload the *same* image file to both, run analysis on
each (`POST /api/claims/{id}/evidence/{id}/analysis`), and check the second evidence's
`evidence_reuse` signal in the response — it should report `HIGH_SIMILARITY_REUSE` with
`sha256_exact_match: true` and the first claim's ID in `matched_claim_id`.

## The product/SKU consistency signal

**How the demo catalog works:** `app/catalog/fixtures.py` defines five generic, non-branded
products (a smartphone, a black backpack, a running shoe, wireless headphones, a coffee machine).
Each is a simple shape drawn programmatically with Pillow — nothing is downloaded, scraped, or
copied from real product photography, which avoids both a copyright concern and any implication
this represents a real merchant's inventory. Every catalog row is stored with `is_demo_catalog:
true`, a queryable database fact, not just a comment. The catalog is seeded automatically and
idempotently the first time the backend starts (see `app/catalog/seed.py`).

**How SKU consistency works:** a claim can optionally carry a `product_sku`. When evidence for that
claim is analyzed, the signal resolves the SKU against the catalog, computes a 48-dimensional
classical color/shape descriptor for both the catalog's reference image and the submitted evidence
(see `app/imaging/product_features.py` for the exact method — background-subtracted foreground
shape + hue, three feature groups independently normalized so none dominates), and compares them by
cosine similarity. Result is one of `SKU_MATCH`, `SKU_REVIEW`, `SKU_MISMATCH`, or
`INSUFFICIENT_EVIDENCE` (no SKU set, SKU not in the catalog, or no reference image for it).

**What it does NOT prove:** that the customer submitted the wrong item, let alone that anyone did
anything wrong. `SKU_MISMATCH` means *"this evidence doesn't visually resemble the claimed product
closely enough by this baseline's measure — verify manually,"* never *"fraud detected."* Lighting,
background, camera angle, and this baseline's own coarse-comparison limits can all produce a low
similarity score for perfectly legitimate evidence. See `app/signals/sku_consistency.py`'s module
docstring and `RISK_REGISTER.md`'s "Product/SKU Consistency Signal" section for the full,
specific list of known failure modes (visually similar different products, packaging changes,
camera angle sensitivity, background dominance).

**Why not an embedding model (e.g. CLIP)?** Kept deliberately lightweight for this phase — Pillow +
numpy only, no new dependency — per `RISK_REGISTER.md`'s ENG-1 (a full `torch`+CLIP install is heavy
and slow to set up under hackathon time pressure). This is a real, working similarity signal, just a
simpler one than the embedding-based upgrade `ARCHITECTURE.md` names for a later phase.

### Testing the SKU-consistency signal specifically

```bash
cd backend && source .venv/bin/activate
pytest tests/unit/test_product_features.py tests/unit/test_sku_consistency_signal.py -v
```

Or manually, via the API: `GET /api/catalog/products` to see the demo catalog, create a claim with
`product_sku` set to one of those SKUs, upload evidence, then `POST .../analysis` and check the
`sku_consistency` signal in the response.

## The claim/evidence consistency signal

**How claims are classified:** every claim's existing `claim_reason_category` (and, for two
categories with no direct schema equivalent, keyword matching on its free-text
`claim_reason_text`) is mapped onto a small fixed taxonomy: `DAMAGED_PRODUCT`, `WRONG_PRODUCT`,
`MISSING_PART`, `DEFECTIVE_PRODUCT`, `INCORRECT_ITEM`, `EMPTY_PACKAGE`, `OTHER`. See
`app/claims/taxonomy.py` for the exact mapping and its documented limits (the keyword lists for
`MISSING_PART`/`EMPTY_PACKAGE` are small and English-only).

**What it does:** for each taxonomy category, the signal has a structured expectation of what the
evidence should be able to show, and evaluates the actual evidence against it:

- `WRONG_PRODUCT` / `INCORRECT_ITEM` — reuses the *existing* product/SKU consistency signal's
  result rather than re-implementing product comparison: `SKU_MATCH` → `CLAIM_CONSISTENT`,
  `SKU_MISMATCH` → `CLAIM_EVIDENCE_MISMATCH`, `SKU_REVIEW` → `CLAIM_REVIEW`, and no usable SKU
  signal → `INSUFFICIENT_EVIDENCE`.
- `DAMAGED_PRODUCT`, `DEFECTIVE_PRODUCT`, `MISSING_PART`, `EMPTY_PACKAGE` — the deterministic
  baseline does **not** attempt to detect damage, defects, missing parts, or empty packaging from
  pixels; there is no genuine, validated way to do that with classical image processing. It only
  checks whether the evidence is legible at all (reusing the baseline evidence-quality signal's own
  result). Legible evidence for these categories returns `CLAIM_REVIEW` — an honest "a human should
  look at this, the evidence can't be automatically verified against the claim" — rather than a
  fabricated verdict. Illegible evidence returns `INSUFFICIENT_EVIDENCE`.
- `OTHER` (and any unrecognized category) — always `INSUFFICIENT_EVIDENCE`; there is nothing
  structured to check it against.

**Two-layer design:** the rule/taxonomy baseline above (Layer 1) always runs and needs no model.
A second, optional layer — a `ClaimEvidenceSemanticAnalyzer` interface for a future VLM/semantic
model that could, e.g., genuinely observe "package appears empty" or "visible damage present" from
the image — is defined in `app/signals/claim_evidence_consistency.py` and fully wired into the
interpretation logic, but **no real implementation of it ships in this build** (no paid API, no
credentials, no heavy model download were justified for this phase). It defaults to a `NullSemanticAnalyzer`
that always reports itself unavailable, so Layer 1's honest `CLAIM_REVIEW`/`INSUFFICIENT_EVIDENCE`
behavior is exactly what you'll see today. `claim_consistency_semantic_analysis_enabled` in
`app/config.py` documents this as off-by-default future work.

**What it does NOT prove:** whether the customer's claimed damage, defect, missing part, or empty
package is real. `CLAIM_REVIEW` means *"the evidence is legible but this baseline cannot verify the
specific claim from it — check manually,"* never *"the claim is false"* or *"fraud detected."* Even
`CLAIM_EVIDENCE_MISMATCH` (only reachable today via the SKU-consistency path) carries the same
caveats as the underlying SKU signal. See `RISK_REGISTER.md`'s "Claim/Evidence Consistency Signal"
section for the full list of known limitations.

### Testing the claim/evidence-consistency signal specifically

```bash
cd backend && source .venv/bin/activate
pytest tests/unit/test_claim_taxonomy.py tests/unit/test_claim_evidence_consistency_signal.py -v
```

Or manually, via the API: create a claim with a `claim_reason_category` (and optionally
`product_sku`), upload evidence, `POST .../analysis`, and check the `claim_evidence_consistency`
signal in the response — its `raw_signals.claim_category` shows which taxonomy bucket the claim was
mapped to.

## Evidence Integrity Score

**What it is:** a single, transparent 0-100 score (`app/aggregation/`) combining all five signals
above. **100 = strong evidence integrity, 0 = serious integrity concerns** -- this convention is
fixed and used everywhere in the code, API, and UI. The score maps to one of three tiers, each with
exactly one recommended action:

| Tier | Score | Recommended Action |
|---|---|---|
| **LOW** | >= 80 | AUTO APPROVE |
| **MEDIUM** | 55-79 | MANUAL REVIEW |
| **HIGH** | < 55 | HOLD / REQUEST ADDITIONAL EVIDENCE |

There is deliberately no "auto deny" anywhere in this system -- the most aggressive action it can
ever recommend is to hold the claim and ask for more evidence.

**How it's computed:** a documented, deterministic weighted average, never an opaque or learned
model. Each signal's status is normalized into a risk value (0=no concern, 1=maximum concern) and a
confidence (how much this specific reading should count); missing or `INSUFFICIENT_EVIDENCE`/`ERROR`
signals get confidence 0 and are excluded entirely -- an inability to verify something is never
treated as evidence of a problem. If less than half of the total possible signal weight produced
usable information, the tier is floored at MEDIUM regardless of how clean the few available signals
looked: incomplete evidence can only make the system more cautious, never quietly waved through as
LOW. Every weight (e.g. `evidence_reuse` and `sku_consistency` at 0.30 each, `digital_evidence_integrity`
at 0.10) is recorded in `app/aggregation/config.py` with its rationale and whether it's an
engineering assumption or was sanity-checked against development scenarios (`evaluation/calibrate_aggregation.py`)
-- **never statistically fit**, since no real fraud-labeled dataset exists for this project.

**What it does NOT prove:** whether the customer committed fraud. Every explanation this system
produces ends with the same fixed disclaimer: *"This assessment identifies evidence that may
require verification. It does not establish that the customer committed fraud or that the claim is
fraudulent."* A HIGH tier / HOLD recommendation means the evidence warrants a closer look before
approving -- nothing more.

**Merchant exposure:** if a claim has a value on file (`claim_value_inr`), the response includes
`potential_exposure_inr` -- currently just that same value, explicitly labeled a **potential**
exposure, not a guaranteed loss. The full ₹ expected-loss/savings translation of this exposure is
the merchant-economics layer described next.

**Calibration, and why it's honest about being small-sample:** `aggregation-v1`'s weights and the
80/55 tier thresholds were chosen using 16 development scenarios only (14 of them carrying a
pre-registered expected tier), confirmed to score **14/14** correctly, then locked BEFORE being run
against the 10-scenario frozen holdout even once. That one holdout run scored **9/9 (100%)** on its
labeled cases, with zero false-auto-approvals and zero false-high-risk cases -- reported as
"scenario decision performance," deliberately never called "fraud detection accuracy," since no
real fraud-outcome data exists to validate against. See "Evaluation Methodology" below for the full
protocol this was built on.

### Testing the risk aggregator specifically

```bash
cd backend && source .venv/bin/activate
pytest tests/aggregation/ -v
```

Or manually, via the API: after running analysis (`POST .../analysis`), call
`GET /api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment` and check
`evidence_integrity_score`, `risk_tier`, `recommended_action`, and `potential_exposure_inr` in the
response -- individual signal results remain fully visible in `signals`, never hidden behind the
aggregate.

## Merchant Economics

**What it is:** a decision-support layer (`app/economics/`) that translates the risk assessment
above into an estimate of financial impact -- distinguishing clearly between the claim's actual
value, the potential exposure, the expected avoidable loss, the cost of review, and the expected net
savings, with ROI where meaningful. **This is a decision-support model, not a guarantee of
savings.** No signal or aggregation code was modified to build it -- it is a new, additive layer
composed from the already-computed risk assessment.

**The Evidence Integrity Score is NOT a fraud probability, and this layer never treats it as one.**
No code path computes or exposes a `fraud_probability`. Where a probability-like factor is needed
for economic modeling, it is a separate, explicitly-labeled *economic assumption*
(`avoidable_loss_rate_by_tier`) -- about how much of a **tier's** exposure a review/hold action is
modeled to catch, never a statement about any individual customer's likelihood of fraud.

**Every parameter is categorized OBSERVED / ASSUMPTION / CALCULATED** (`app/economics/config.py`).
This project has no real merchant operations-cost data and no real fraud-outcome ground truth, so
every parameter in the locked `economics-v1` configuration is an ASSUMPTION, explicitly labeled
"DEMO ASSUMPTION" in its own documented rationale:

| Parameter | Value | Category |
|---|---|---|
| `manual_review_cost_inr` | ₹40 | DEMO ASSUMPTION |
| `false_positive_cost_inr` | ₹150 | DEMO ASSUMPTION |
| `avoidable_loss_rate` — LOW | 0.02 | DEMO ASSUMPTION |
| `avoidable_loss_rate` — MEDIUM | 0.20 | DEMO ASSUMPTION |
| `avoidable_loss_rate` — HIGH | 0.50 | DEMO ASSUMPTION |

**Formula**, deterministic, no learned/opaque model:

```
estimated_avoidable_loss_inr      = potential_exposure_inr * avoidable_loss_rate[tier]
estimated_review_cost_inr         = manual_review_cost_inr        if action requires review else 0
estimated_false_positive_cost_inr = (1 - avoidable_loss_rate[tier]) * false_positive_cost_inr
                                     if action requires review else 0
expected_net_savings_inr          = (avoidable_loss - review_cost - false_positive_cost)
                                     if action requires review else 0
roi                                = expected_net_savings_inr / estimated_review_cost_inr
                                     (or "NOT_AVAILABLE" if no review cost was incurred)
```

`estimated_avoidable_loss_inr` is reported for every tier as an informational "what's at stake"
figure. Review cost, false-positive cost, net savings, and ROI are only ever nonzero when the
recommended action actually performs a review step (`MANUAL_REVIEW`/`HOLD_REQUEST_ADDITIONAL_EVIDENCE`)
-- `AUTO_APPROVE` performs no verification step, so attributing "savings" to it would fabricate a
benefit that never occurred. This reproduces the task brief's own worked example exactly: a ₹5,000
HIGH-tier claim yields a ₹2,500 expected avoidable loss (0.50 rate), a ₹40 review cost, and a
correspondingly reduced expected net savings after also subtracting the false-positive-cost term.

**Edge cases, all tested:** a missing claim value yields every economics field as `null`, never a
fabricated number; a ₹0 claim yields zero exposure but review cost is still charged (reviewing isn't
free just because the claim happens to be worth nothing) -- net savings can legitimately be
negative, which is an honest model output, not a bug; a negative claim value is rejected at API
intake and additionally clamped to zero inside the calculator as defense-in-depth; unusually large
claims scale without special-casing.

**API:** the `GET .../risk-assessment` response gained an `economics` object (`claim_value_inr`,
`potential_exposure_inr`, `estimated_avoidable_loss_inr`, `estimated_review_cost_inr`,
`estimated_false_positive_cost_inr`, `expected_net_savings_inr`, `roi`, `assumptions_version`),
computed fresh on every request -- nothing new is persisted, and no client input can influence any
of these figures (this remains a GET endpoint with no accepted request body).

**Explicitly stated everywhere this appears:** current economic estimates use demo assumptions.
They are not measured merchant savings, and they are not a guarantee of savings. See
`RISK_REGISTER.md`'s "Merchant Economics" section for the full risk register (assumption risk,
misleading-ROI risk, false-positive-cost uncertainty, segment-uniformity risk, assumption drift).

### Testing the economics layer specifically

```bash
cd backend && source .venv/bin/activate
pytest tests/economics/ -v
```

Or manually, via the API: after fetching a risk assessment (see above), check the `economics` object
in the response -- a LOW-tier claim shows `estimated_review_cost_inr: 0` and `roi: "NOT_AVAILABLE"`;
a HIGH-tier claim with a claim value on file shows a positive avoidable loss, review cost, and (if
avoidable loss exceeds review + false-positive cost) a positive expected net savings.

## Evaluation Methodology

**All evaluation data in this repository is controlled/demo/synthetic.** `backend/evaluation/`
holds a small, hand-curated scenario dataset (26 cases: 16 development + 10 frozen holdout), a
harness that runs every implemented signal, the risk aggregator, AND the merchant-economics
calculator through the real service-layer pipeline against it, and a metrics/report layer —
originally established (Phase 2E-A) specifically to give risk-aggregation thresholds something
honest to be measured against before any of them got tuned, extended (Phase 2E-B) to report the
aggregator's own "scenario decision performance" (see "Evidence Integrity Score" above), and
extended again (Phase 2F) to report an illustrative per-split merchant-economics rollup (see
"Merchant Economics" above) -- never used to tune any risk threshold or weight.

**This is not real-world fraud ground truth, and never claims to be.** No labeled return-fraud
dataset exists for this project (see `ARCHITECTURE.md` Section 11) — every case is deterministically
generated from a small parameter set (a numpy seed, a JPEG quality, a demo-catalog SKU), tagged
`DataSource.DEMO_SYNTHETIC`, and "true by construction" (we know what we built it to look like),
never "true because it reflects real customer behavior." Every metric this harness produces measures
whether a signal's output matches this project's own documented, narrow design claim on a controlled
scenario — e.g. whether `digital_evidence_integrity` reports `MANIPULATION_INDICATORS` on a
controlled splice fixture — never whether a customer committed fraud.

**A frozen holdout exists and is hash-verified.** The 10 frozen-holdout cases were never touched
while any signal's thresholds were chosen (those were all fixed in Phases 1–2D, before this
protocol existed) and are now frozen going forward: a committed manifest
(`backend/evaluation/frozen_holdout_manifest.json`) and a recorded SHA-256
(`FROZEN_HOLDOUT_MANIFEST_SHA256` in `backend/evaluation/manifest.py`) are re-checked on every test
run, so any future edit to a frozen case — even one field — fails CI until a deliberate, reviewed
re-freeze is performed.

**Metrics are honest about what they can and can't say.** Each signal gets a "scenario match rate"
(does its output fall within the documented expected condition) plus, where the labels genuinely
support it, binary precision/recall/false-positive-rate/specificity and a full confusion matrix.
Any ratio with no labeled cases to compute it from is reported as the literal string
`"NOT_AVAILABLE"`, never a fabricated number. The evaluation immediately surfaced a real, honest
finding on its first run: the demo catalog's flat-color reference images trigger a false
`MANIPULATION_INDICATORS` on `digital_evidence_integrity` (a known, documented limitation — see
`RISK_REGISTER.md` DEI-2) — the report shows this as an observed mismatch rather than hiding it.

**Future production validation requires real labeled merchant data**, which does not exist for this
project and is not assumed. Everything in this section stays scoped to "does the pipeline do what
we built it to do," per `ARCHITECTURE.md` Section 11 — never "does it generalize to real-world
fraud."

### Running the evaluation

```bash
cd backend && source .venv/bin/activate
python -m evaluation.run
```

Writes `evaluation/results/latest.json` and `latest.md`. Requires no external services or network
access (an in-memory SQLite database is created fresh per case). Re-running against an unchanged
repository produces byte-identical output (aside from the timestamp) — verified in
`tests/evaluation/test_harness_determinism.py`.

```bash
pytest tests/evaluation/ -v
```

runs the evaluation-specific test suite (schema validation, split-leakage detection, manifest
freeze/tamper-detection, metrics edge cases, harness determinism).

## Repository layout

```
backend/    FastAPI application (Phase 2F API + 5 signals + risk aggregator + economics + demo catalog + tests)
backend/app/aggregation/  Risk aggregation: normalization, config (weights/thresholds), aggregator
backend/app/economics/    Merchant economics: config (DEMO ASSUMPTION parameters), calculator
backend/evaluation/  Frozen evaluation protocol: dataset, harness, metrics, report, calibration
frontend/   React + Vite dashboard (Phase 2F UI + tests)
ARCHITECTURE.md, PROJECT_STATE.md, IMPLEMENTATION_PLAN.md, RISK_REGISTER.md
```

## Running the backend

Requires Python 3.11+.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

The API is now at `http://localhost:8000` (interactive docs at `/docs`). It uses a local SQLite
file (`backend/data/app.db`), stores uploaded evidence under `backend/data/evidence/`, and stores
demo catalog reference images under `backend/data/catalog/` — all created automatically and
git-ignored. See `backend/.env.example` for configurable settings (all optional; sane defaults are
built in).

Note on database choice: `ARCHITECTURE.md` specifies Postgres (+pgvector) as the target production
store. This build uses SQLite through the same SQLAlchemy layer so the project runs with zero
external setup; switching `DATABASE_URL` to a Postgres DSN later requires no application code
changes. This is documented as a deliberate implementation choice in `PROJECT_STATE.md`.

## Running the frontend

Requires Node.js 18+.

```bash
cd frontend
npm install
npm run dev
```

Opens at `http://localhost:5173` and talks to the backend at `http://localhost:8000` by default
(override via `frontend/.env`, see `frontend/.env.example`). Start the backend first.

Note on frontend framework: `ARCHITECTURE.md` names Next.js. This build uses Vite + React instead —
this is a pure client-rendered SPA calling a separate API, so Next.js's server-rendering/routing
features aren't needed yet, and Vite keeps local setup and test tooling simpler. Documented as an
implementation choice, not an architecture change; revisit if/when server-side rendering or
file-based routing actually becomes useful.

## Running tests

Backend (352 tests: unit + API + evaluation + aggregation + economics + red-team + workspace isolation):

```bash
cd backend
source .venv/bin/activate
pytest
```

Frontend (10 tests: component + upload/analyze flow + one-click demo scenarios):

```bash
cd frontend
npm test
```

## Demo

Three deterministic scenarios, reproducible against the real running application (not fabricated
output) -- each uses only the built-in demo catalog (`app/catalog/fixtures.py`), so no external
image files are needed.

**1. Start the backend** (from `backend/`, with the virtualenv active):

```bash
uvicorn app.main:app --reload --port 8000
```

**2. Start the frontend** (from `frontend/`, in a second terminal):

```bash
npm run dev
```

Open `http://localhost:5173`.

**3. Create a demo claim** for each scenario below: fill in the claim form's order reference, reason,
product SKU, and claim value exactly as shown, then upload the evidence photo named and click
Analyze. "Evidence photo" for each scenario is generated from the same demo catalog image already
shown in the SKU dropdown/catalog listing (`GET /api/catalog/products`) -- e.g. save the reference
image for the named SKU from `/api/catalog/products` (or reuse the one from a prior scenario's
upload) and, for the MEDIUM scenario only, resize it down as noted before uploading.

| Scenario | Reason | Claimed SKU | Claim value | Evidence photo | Expected tier / action |
|---|---|---|---|---|---|
| **LOW** | DEFECTIVE | `DEMO-SHOE-001` | ₹2,000 | The catalog's own `DEMO-SHOE-001` reference photo (correct product) | LOW / AUTO APPROVE |
| **MEDIUM** | DEFECTIVE | `DEMO-BACKPACK-001` | ₹1,800 | The catalog's `DEMO-HEADPHONES-001` reference photo, downscaled to ~280x210px (a different, visually-confusable demo product -- see RISK_REGISTER.md SKU-1) | MEDIUM / MANUAL REVIEW |
| **HIGH** | WRONG_ITEM | `DEMO-SHOE-001` | ₹5,000 | The catalog's `DEMO-COFFEEMAKER-001` reference photo (a clearly different, unrelated product) | HIGH / HOLD / REQUEST ADDITIONAL EVIDENCE |

**What the merchant should see** after clicking Analyze on each: the five individual signal cards,
then the Evidence Integrity Score panel above them showing the score, risk tier badge, recommended
action, potential merchant exposure, and (in the "Merchant Impact" box) estimated avoidable loss,
review cost, expected net savings, and ROI -- with the fixed "not a fraud determination" banner and
the "demo assumptions, not measured savings" notice visible on every scenario.

Actual results from running these three scenarios against this build (backend live, real signals,
real aggregation, real economics -- not hard-coded):

| Scenario | Score | Tier | Action | Exposure | Avoidable loss | Review cost | Net savings | ROI |
|---|---|---|---|---|---|---|---|---|
| LOW | 82/100 | LOW | AUTO APPROVE | ₹2,000 | ₹40 | ₹0 | ₹0 | Not available |
| MEDIUM | 77/100 | MEDIUM | MANUAL REVIEW | ₹1,800 | ₹360 | ₹40 | ₹200 | 500% |
| HIGH | 54/100 | HIGH | HOLD / REQUEST ADDITIONAL EVIDENCE | ₹5,000 | ₹2,500 | ₹40 | ₹2,385 | 5,963% |

These three combinations are deterministic (same demo-catalog fixtures every time, no dependency on
upload order or prior claims) and were verified this session both via a direct API smoke test and a
live headless-browser run of the exact steps above.

## What this build deliberately does NOT do

- It does not make or recommend an auto-deny decision — the risk aggregator's most aggressive
  recommended action is HOLD / REQUEST ADDITIONAL EVIDENCE, never an automated denial.
- Its merchant-economics layer (`economics-v1`) uses DEMO ASSUMPTION parameters (manual review cost,
  false-positive cost, per-tier avoidable-loss rates) — none calibrated against real merchant
  operations or real fraud-outcome data, neither of which exists for this project. It is a
  decision-support estimate, explicitly not a guarantee of savings.
- Its risk aggregator's weights and thresholds (`aggregation-v1`) are qualitatively sanity-checked
  against 16 development scenarios, not statistically fit against real fraud outcomes — no such
  dataset exists for this project. Its confusion of `claim_evidence_consistency` and
  `sku_consistency` for WRONG_PRODUCT/INCORRECT_ITEM claims (the former derives its result from the
  latter) is mitigated by weight, not by structural de-duplication.
- Its digital-evidence-integrity signal is a classical forensic/metadata baseline, not a generic
  AI-image classifier: it cannot detect a cleanly, wholly AI-generated image with no local splice
  seam, is prone to false positives on flat-color/hard-edge synthetic images that lack natural
  photographic noise, and its thresholds are an engineering baseline from this project's own small
  test-fixture set — no pretrained manipulation-detection model is wired up in this build.
- Its evidence-reuse signal does not use embeddings or a vector database (pHash baseline only), and
  is not robust to cropping, rotation, or heavy filters — only resize and recompression are covered.
- Its SKU-consistency signal does not use a learned embedding or VLM (classical color/shape
  descriptor only), is not robust to full-frame rotation or cluttered backgrounds, cannot reliably
  distinguish two visually-similar-but-different products, and compares against a 5-item
  programmatically-generated demo catalog — never real merchant photography.
- Its claim/evidence-consistency signal does not detect damage, defects, missing parts, or empty
  packaging from pixels — no semantic/VLM layer is wired up in this build, so `DAMAGED_PRODUCT`,
  `DEFECTIVE_PRODUCT`, `MISSING_PART`, and `EMPTY_PACKAGE` claims honestly resolve to `CLAIM_REVIEW`
  (legible evidence) or `INSUFFICIENT_EVIDENCE` (illegible evidence) rather than a fabricated
  verdict, and its `MISSING_PART`/`EMPTY_PACKAGE` classification depends on a small, English-only
  keyword list applied to free-text claim reasons.
- Its evaluation protocol (`backend/evaluation/`) is 26 hand-authored, demo/synthetic scenarios —
  enough to sanity-check each signal's and the aggregator's own documented design claim, not a
  statistically powered benchmark and not real-world fraud ground truth (no such dataset exists for
  this project).

All of the above are later-phase work per `ARCHITECTURE.md` and `IMPLEMENTATION_PLAN.md`. The five
signals that exist (`baseline_evidence_quality`, `digital_evidence_integrity`, `evidence_reuse`,
`sku_consistency`, `claim_evidence_consistency`) each answer one narrow, literally-true question
about the evidence — never "is this claim fraudulent" — and say so explicitly in every result they
return.
