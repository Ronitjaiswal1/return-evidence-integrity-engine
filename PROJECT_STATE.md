# PROJECT_STATE.md — Repository Audit

**Date:** 2026-09-05
**Auditor role:** Lead engineer (pre-implementation audit only — no code written in this pass)
**Scope:** Full repository inspection of `Ronitjaiswal30/ai_risk`, branch `claude/return-evidence-integrity-arch-f7h9kh`.

---

## Phase 1 update (post-audit)

Everything below this notice describes the repository **as it was before Phase 1 implementation**
(useful history — it's the baseline this build started from). Phase 1 (Minimum MVP) has since been
implemented on top of it. Current status, in brief:

- **Backend** (`backend/`): FastAPI app implementing claim creation/retrieval, evidence upload,
  untrusted-image validation (MIME/size/decode/decompression-bomb/EXIF/SHA-256), preprocessing, one
  real baseline signal (`baseline_evidence_quality` — Laplacian-variance sharpness + resolution
  adequacy), analysis run/retrieve endpoints, structured error handling, and logging. 40 backend
  tests pass (unit + API).
- **Frontend** (`frontend/`): React + Vite dashboard covering claim creation/selection, evidence
  upload, analyze action, loading/error states, and a result view that explicitly separates the
  current baseline signal from the not-yet-built manipulation/reuse/SKU/consistency signals. 6
  frontend tests pass.
- **Verified end-to-end**: backend flow via curl (create claim → upload → analyze → retrieve), and
  the full UI flow via an actual headless-browser run (dashboard → create → upload → analyze →
  result, plus the upload-rejection error path) — screenshotted, not just asserted.
- **Two documented, deliberate deviations from `ARCHITECTURE.md`'s named tech choices** (not
  architecture redesigns — no contradiction was found that required one):
  1. **Database:** SQLite via SQLAlchemy instead of Postgres, for zero-setup local dev. Swapping
     `DATABASE_URL` to a Postgres DSN later needs no application code changes. Postgres+pgvector
     remains the target once a signal actually needs vector search (Phase 2+).
  2. **Frontend framework:** Vite + React instead of Next.js. Phase 1 is a pure client-rendered SPA
     against a separate API; Next.js's SSR/file-routing isn't exercised by anything built yet, and
     Vite keeps local dev/test setup simpler. Revisit if a future phase actually needs SSR.
- **What's NOT built yet**: Signals 2-4 (reuse, SKU consistency, claim/evidence consistency), risk
  aggregation, the LOW/MEDIUM/HIGH tiering, the ₹ financial model, the synthetic dataset + held-out
  split, the evaluation harness, authentication/multi-tenancy, and Postgres/pgvector. See `TODO.md`
  for the itemized list and `IMPLEMENTATION_PLAN.md` for the Phase 2 order.

## Phase 2A update — Evidence Reuse Signal

Second real signal implemented: `evidence_reuse`, a perceptual-hash (pHash) baseline. Current state:

- **What it does:** for each analyzed evidence image, computes a 64-bit perceptual hash (numpy-only
  2D DCT-II, `app/imaging/perceptual_hash.py`) and compares it (via Hamming distance) against every
  previously uploaded evidence image system-wide (excluding itself), returning one of
  `NO_PRIOR_MATCH` / `POSSIBLE_REUSE` / `HIGH_SIMILARITY_REUSE`. A byte-identical (SHA-256 match)
  file is always `HIGH_SIMILARITY_REUSE`. Every result is phrased as "requires verification," never
  as a fraud claim — see `app/signals/evidence_reuse.py`'s module docstring and the explanation text
  it generates.
- **What it explicitly does not do:** it does not detect AI generation/manipulation, does not check
  SKU or claim consistency, and does not produce any combined score, tier, or recommended action.
  It also does not use embeddings or a vector database — that's an explicitly deferred upgrade (see
  `IMPLEMENTATION_PLAN.md` Step 4 and `TODO.md`).
- **Persistence:** the "reuse index" is one new column, `Evidence.perceptual_hash`, computed and
  stored once at upload time (not a new table) — the minimum change consistent with "reuse the
  current persistence architecture." Comparison candidates are fetched by the service layer
  (`app/services/analysis_service._fetch_prior_evidence`) as plain, non-sensitive data
  (`evidence_id`, `claim_id`, `sha256_hash`, `perceptual_hash`, `created_at`) and handed to the
  signal — the signal itself never touches the database or the frontend.
- **A genuine blocking contradiction, resolved:** Phase 1's `AnalysisResult.signal_status` was bound
  to one closed Python enum (`SignalStatus`), implicitly assuming every future signal would share
  one status vocabulary. The reuse signal's statuses (`NO_PRIOR_MATCH`/`POSSIBLE_REUSE`/
  `HIGH_SIMILARITY_REUSE`) have nothing to do with the baseline signal's
  (`BASELINE_ONLY`/`INSUFFICIENT_EVIDENCE`). Rather than force a meaningless shared superset enum,
  `AnalysisResult.signal_status` (DB column), `SignalResult.signal_status` (signal contract), and
  `AnalysisRead.signal_status` (API schema) were all widened from a bound enum to a plain string;
  each signal module still defines and documents its own closed enum (`SignalStatus` for baseline,
  `ReuseStatus` for reuse). This is a type-widening, not a behavior change — every existing Phase 1
  status value and every existing string comparison in tests/frontend is unaffected. Documented in
  `app/models/analysis.py`'s `SignalStatus` docstring.
- **API shape change (the one made, deliberately, this phase):** `POST`/`GET
  .../analysis` now return `AnalysisReport {claim_id, evidence_id, signals: AnalysisRead[]}` instead
  of a single `AnalysisRead` object, since there are now two signals to return. Each individual
  signal object's fields are byte-for-byte unchanged from Phase 1's shape.
- **Thresholds are an engineering baseline, not validated science:** `reuse_high_similarity_max_distance`
  (5 bits) and `reuse_possible_reuse_max_distance` (12 bits), out of 64 total bits, are picked from
  general pHash-literature convention and documented as such in `app/config.py`. They have **not**
  been tuned or validated against any labeled fraud dataset — none exists for this project. Test
  fixtures used to validate the *mechanism* (identical/resized/recompressed/different images) are
  software test fixtures only, not fraud-labeled data and not a claim of measured accuracy.
- **Tests:** 62 backend tests pass (42 from Phase 1, unchanged in behavior, + 20 new: perceptual-hash
  hashing properties, reuse-signal similarity logic including self-match exclusion and best-match
  selection among multiple candidates, service-level first/second/unrelated scenarios, and API-level
  duplicate/near-duplicate/unrelated end-to-end scenarios). 6 frontend tests pass (updated for the
  multi-signal report shape, plus explicit assertions that no accusatory/fraud-claim language
  appears in the rendered result).
- **Verified manually end-to-end**, live, via curl: a first upload (`NO_PRIOR_MATCH`, no score
  fabricated), a JPEG-recompressed near-duplicate uploaded on a different claim
  (`HIGH_SIMILARITY_REUSE`, hash distance 0/64, correctly cites the original claim), a
  byte-identical duplicate (`HIGH_SIMILARITY_REUSE`, `sha256_exact_match: true`), and a genuinely
  unrelated image (`NO_PRIOR_MATCH`, with a real computed 53% similarity reported rather than a
  fabricated one). Full UI flow also verified in a real headless-browser run showing both signal
  cards rendered together.
- **What's still NOT built:** Signals 3-4, risk aggregation, LOW/MEDIUM/HIGH tiering, the ₹
  financial model, the synthetic dataset + held-out split, the evaluation harness,
  authentication/multi-tenancy, embeddings, and pgvector. See `TODO.md`.

## Phase 2B update — Product/SKU Consistency Signal

Third real signal implemented: `sku_consistency`, comparing submitted evidence against a small
demo/development product catalog. Current state:

- **What it does:** for a claim with `product_sku` set, resolves that SKU against the catalog,
  computes a 48-dimensional classical (non-learned) color/shape descriptor for both the claimed
  product's reference image and the submitted evidence, and compares them by cosine similarity.
  Returns `SKU_MATCH`, `SKU_REVIEW`, `SKU_MISMATCH`, or `INSUFFICIENT_EVIDENCE` (no SKU set, SKU not
  in the catalog, or SKU has no reference image). Every result explicitly states it is a visual
  consistency check, not a fraud determination — see `app/signals/sku_consistency.py`'s module
  docstring.
- **The demo catalog** (`app/catalog/fixtures.py`): five generic, non-branded products (smartphone,
  black backpack, running shoe, wireless headphones, coffee machine), each a simple shape drawn
  programmatically with Pillow at seed time — nothing downloaded, scraped, or copied from real
  product photography. Every `Product` row is marked `is_demo_catalog=true`, a queryable fact, not
  just a comment. Seeding is idempotent and runs automatically at app startup (`app/catalog/seed.py`,
  called from `app.db.init_db`).
- **Feature representation — two rejected designs before landing on the one shipped.** This is
  documented in detail because it's a real methodological finding, not just an implementation
  detail: a first version (grid-cell mean RGB + a whole-image hue histogram) produced cross-product
  similarity of 0.93-0.99 between five *clearly different* demo products — useless, because it was
  dominated by the shared, mostly-neutral background common to product photography. A second version
  added background subtraction (a foreground mask via distance from a corner-sampled background
  color) but was then dominated by raw hue magnitude swamping the shape signal, again producing
  near-1.0 cross-product similarity. The shipped version (`catalog-features-v3`) independently
  L2-normalizes three feature groups (per-cell foreground fraction, per-cell foreground hue, global
  foreground hue histogram) before concatenating, so no group's raw scale can dominate. Empirically,
  on the five demo fixtures, this brought cross-product similarity down to 0.30-0.89 while same-image
  perturbation similarity (crop/brightness/recompression) stayed >=0.995. Full method and every
  documented limitation are in `app/imaging/product_features.py`'s module docstring.
- **Persistence:** two new tables, `products` and `product_reference_images` (the latter separate
  specifically so a SKU can have multiple reference images later without a schema change — only the
  *selection policy*, "use the earliest," is single-image for now), plus one new nullable column,
  `Claim.product_sku` — deliberately **not** a foreign key, so an unknown or mistyped SKU is a
  signal-level `INSUFFICIENT_EVIDENCE` result, not a database integrity error.
- **`EvidenceContext` extended** with `CatalogLookup` (claimed SKU resolved by the service layer,
  handed to the signal as plain data), following the exact pattern `PriorEvidenceRecord` established
  for the reuse signal in Phase 2A — signals still never touch SQLAlchemy directly.
- **Thresholds (`sku_match_min_similarity`=0.90, `sku_review_min_similarity`=0.75) are an engineering
  baseline empirically derived only from this project's own 5 demo fixtures** — explicitly not
  validated against real product photography or any fraud-labeled dataset, neither of which exists
  for this project. Documented in `app/config.py` with the specific empirical numbers that motivated
  them (same-product-perturbation floor ~0.94, cross-product ceiling 0.889).
- **API addition:** `GET /api/catalog/products` lists the demo catalog (for the frontend's SKU
  picker); never exposes `stored_path` or any filesystem detail. `ClaimCreate`/`ClaimRead` gained
  `product_sku`.
- **Frontend:** claim-creation form gets an optional SKU dropdown (fetched once by `Dashboard`,
  passed down to `ClaimForm` as a prop rather than each component fetching independently); the
  result view's generic per-signal card rendering (already built in Phase 2A) needed no structural
  change — only new label/status dictionary entries — to display the third signal, plus one small
  SKU-specific addition (a "SKU: ..." line) matching the task brief's example layout.
- **Tests:** 91 backend tests pass (62 from Phase 1+2A, unchanged in behavior, + 29 new covering
  feature-extraction determinism/tolerance/discrimination, all four signal statuses, service-level
  and API-level end-to-end scenarios, and the catalog listing endpoint). 7 frontend tests pass.
- **Verified manually end-to-end**, live: a correct-SKU evidence image (`SKU_MATCH`, 100% similarity
  since it was the same generator output), a wrong-SKU image (`SKU_MISMATCH`, 42.8% similarity), and
  a claim with no SKU set (`INSUFFICIENT_EVIDENCE`, `signal_value: null`) — all via curl against a
  live server — plus a full browser UI run screenshotted showing all three signal cards together.
- **What's still NOT built:** Signal 4 (claim/evidence consistency), risk aggregation, LOW/MEDIUM/
  HIGH tiering, the ₹ financial model, the synthetic dataset + held-out split, the evaluation
  harness, authentication/multi-tenancy, embeddings, pgvector, and VLM-assisted ambiguity resolution
  for the SKU signal. See `TODO.md`.

## Phase 2C update — Claim/Evidence Consistency Signal

Fourth and final named signal implemented: `claim_evidence_consistency`, evaluating whether
submitted evidence is reasonably consistent with the customer's stated return reason. Current state:

- **Claim taxonomy** (`app/claims/taxonomy.py`): 7 categories --
  `DAMAGED_PRODUCT, WRONG_PRODUCT, MISSING_PART, DEFECTIVE_PRODUCT, INCORRECT_ITEM, EMPTY_PACKAGE,
  OTHER`. Mapped from the existing `ClaimReasonCategory` (`DAMAGED`→`DAMAGED_PRODUCT`,
  `WRONG_ITEM`→`WRONG_PRODUCT`, `NOT_AS_DESCRIBED`→`INCORRECT_ITEM`, `DEFECTIVE`→
  `DEFECTIVE_PRODUCT`, `OTHER`→`OTHER`), with `MISSING_PART` and `EMPTY_PACKAGE` reached only
  through a fixed keyword list checked against the claim's free-text `claim_reason_text` (e.g.
  "empty box", "missing charger"), since neither has a direct equivalent in the existing 5-value
  dropdown. `ClaimReasonCategory` itself was deliberately **not** extended for this phase --
  the module docstring explains why: doing so would touch the Claim schema, the claim-creation API,
  and the frontend's reason dropdown, well beyond this signal's scope, for a distinction free-text
  keyword matching already covers. This is a documented, honest limitation (a claim phrased without
  one of the listed keywords falls back to the coarse mapping), not a silent gap.
- **Evidence expectations per category**, each explicit about whether it's actually checkable:
  only `WRONG_PRODUCT`/`INCORRECT_ITEM` get a real quantitative answer, and it comes entirely from
  the already-computed SKU-consistency result -- **the SKU-similarity algorithm is never
  recomputed or duplicated** inside this signal. Every other category
  (`DAMAGED_PRODUCT`, `DEFECTIVE_PRODUCT`, `MISSING_PART`, `EMPTY_PACKAGE`) is honest that a
  classical baseline cannot verify semantic content (visible damage, a missing part, empty
  packaging) from pixels alone: it checks only whether the evidence is legible (reusing, never
  recomputing, the baseline evidence-quality signal's own result) and returns `CLAIM_REVIEW` if so,
  `INSUFFICIENT_EVIDENCE` if not. `OTHER` always returns `INSUFFICIENT_EVIDENCE` -- the taxonomy
  defines no expectation for it at all.
- **Two-layer design, exactly as scoped in the task brief.** Layer 1 (the taxonomy + rule baseline
  described above) always runs and needs no model -- this is the only layer with real, shipped
  behavior. Layer 2 (`ClaimEvidenceSemanticAnalyzer`, an abstract interface accepting structured
  observations -- `visible_damage`, `visible_product_type`, `package_state`,
  `missing_component_evidence`) is optional ambiguity-resolution assistance; its interpretation
  logic is real and tested (via a fake stub analyzer in the test suite), but the shipped default,
  `NullSemanticAnalyzer`, always reports itself unavailable. **No VLM/LLM client, API key, or paid
  external dependency was added this phase** -- there was no existing model-client infrastructure
  in this project to build on cleanly, and the task brief explicitly said not to introduce one by
  default. Disabling/removing Layer 2 entirely would not change this signal's behavior today.
- **Cross-signal data flow, extended from Phase 2A/2B's pattern.** `EvidenceContext` gained
  `baseline_quality_result` and `sku_consistency_result` (both `UpstreamSignalSummary`, a minimal
  `{signal_name, signal_status, signal_value}` struct). `run_analysis` now computes the baseline
  and SKU signals once, up front, before the main registry loop, and threads their results into the
  context every other signal sees -- so Signal 4 can reference both without recomputing either,
  extending the same "service resolves cross-signal data, signals stay pure functions" principle
  `PriorEvidenceRecord` and `CatalogLookup` already established.
- **Never states fraud outright.** Every status/explanation combination is tested against
  forbidden phrases ("fraud detected", "customer is fraudulent", etc.); a mismatch is always framed
  as "does not by itself establish... anything improper occurred," and a Layer-2 observation is
  always framed as "one input... not a standalone determination."
- **No schema changes this phase** -- Signal 4 uses the existing `AnalysisResult` table and the
  `EvidenceContext`/`CatalogLookup` machinery already in place; only new Python modules and one
  dataclass addition (`UpstreamSignalSummary`) were needed.
- **Tests:** 131 backend tests pass (105 from Phase 1/2A/2B, unchanged in behavior, + 26 new
  covering taxonomy mapping, all four signal statuses including the SKU-deferral path, the optional
  Layer-2 interface via a stub analyzer, and end-to-end service/API scenarios). 7 frontend tests
  pass.
- **Verified manually end-to-end**, live: a `WRONG_ITEM` claim with matching-SKU evidence
  (`CLAIM_CONSISTENT`), a `DAMAGED` claim with legible-but-ambiguous evidence (`CLAIM_REVIEW`,
  signal_value `null` -- no fabricated number), a `WRONG_ITEM` claim with unrelated evidence
  (`CLAIM_EVIDENCE_MISMATCH`, via a real `SKU_MISMATCH` underneath), and an `OTHER` claim
  (`INSUFFICIENT_EVIDENCE`) — all via curl against a live server — plus a full browser UI run
  screenshotted showing all four signal cards together, in the order the task brief specified.
- **What's still NOT built:** Signal 1 (AI-manipulation detection -- `baseline_evidence_quality`
  is explicitly not a substitute), risk aggregation, LOW/MEDIUM/HIGH tiering, the ₹ financial model,
  the synthetic dataset + held-out split, the evaluation harness, authentication/multi-tenancy,
  embeddings, pgvector, and any real Layer-2 semantic-analyzer implementation. See `TODO.md`.

## Phase 2D update — Digital Evidence Integrity Signal

Fourth and final named signal implemented: `digital_evidence_integrity` ("Signal 1" in
`ARCHITECTURE.md`'s numbering), reporting measurable digital-manipulation / synthetic-generation /
metadata / image-integrity indicators. Current state:

- **This is NOT a generic "AI image detector" and NOT a fraud detector.** No status or explanation
  string this signal can produce ever states or implies "customer fraud," "fraudulent return,"
  "malicious customer," or "fabricated claim" -- tested explicitly (see
  `test_digital_evidence_integrity_signal.py::test_manipulation_indicators_explanation_never_states_fraud_outright`).
  Its strongest status, `MANIPULATION_INDICATORS`, means "the image contains measurable
  characteristics associated with possible digital editing or image-integrity anomalies," not "the
  customer fabricated the evidence."
- **Multiple defensible, genuinely-computed indicators, never one mysterious classifier.** Four
  indicator groups, each documented with exactly what it measures and its known limitations:
  - **Error-Level-Analysis (ELA) local-anomaly indicator** (`app/imaging/forensic_features.py`):
    resaves the image at a fixed reference JPEG quality and measures how far the most extreme grid
    cell's mean re-compression error deviates from the image's overall mean error. A single,
    uniformly-compressed photograph produces a spatially uniform error map (low deviation); a region
    that was compressed independently before being composited in (a spliced patch) typically
    attenuates differently under resave, producing a local outlier. Empirically calibrated on this
    project's own controlled fixtures: a normal single-generation photo and a globally,
    uniformly-recompressed copy of it both produce a deviation ratio of roughly 0.09-0.15; a photo
    with a genuinely spliced, independently-precompressed patch produces roughly 0.87 -- a clean,
    large separation on these fixtures. This is the strongest, most discriminative indicator this
    phase can genuinely compute.
  - **Per-cell noise/texture-consistency indicator**: the coefficient of variation of per-cell
    Laplacian-variance texture estimates across an 8x8 grid (the same classical texture estimator
    `baseline_evidence_quality` already uses whole-image, applied per-cell here). A photo with
    uniform texture throughout has a low coefficient; one containing a region with a distinctly
    different noise character (e.g. a denoised/smoothed patch pasted into a noisier photo) has a
    higher one. A second, independent, corroborating signal -- also empirically separates the same
    fixtures (~0.09-0.14 normal/recompressed vs. ~0.27 spliced).
  - **JPEG quantization-table descriptive indicator**: purely diagnostic (mean quantization step for
    luminance/chrominance, their ratio) -- does NOT attempt to reverse-engineer a "JPEG quality"
    percentage or detect double-compression from table shape (that needs a much larger reference
    corpus this project does not have). Its only real contribution is flagging the unusual case of a
    JPEG-format image with no quantization table at all.
  - **EXIF metadata-anomaly indicators** (`app/imaging/metadata_forensics.py`): an editing-software
    name marker in the EXIF `Software` tag (a small, named list -- Photoshop, GIMP, Lightroom, etc.),
    and a logically inconsistent timestamp pair (the "last modified" timestamp predates the
    "originally created" timestamp). **Missing EXIF alone NEVER contributes to the concern score** --
    most legitimate upload pipelines (WhatsApp, browser re-uploads, screenshots, many e-commerce
    upload widgets) strip EXIF entirely from perfectly legitimate photos.
- **Blending and thresholds, deliberately calibrated so no single weak indicator can reach the
  strongest status alone.** The four indicator groups are combined into one concern score in [0, 1]
  via a documented, non-validated weighted sum (`app/config.py`: ELA 0.5, noise 0.3, quantization
  0.1, metadata 0.1). Two thresholds (`review`=0.30, `manipulation`=0.55) map the score to
  `NO_INTEGRITY_CONCERN` / `INTEGRITY_REVIEW` / `MANIPULATION_INDICATORS`. Because no single
  indicator's own weight reaches the manipulation threshold alone, `MANIPULATION_INDICATORS` can only
  be reached by multiple corroborating indicators together -- verified explicitly in
  `test_single_weak_indicator_alone_cannot_reach_manipulation_indicators`. `INSUFFICIENT_EVIDENCE` is
  returned for images below a minimum size (64px per side) the grid-based indicators need to compute
  a reliable per-region comparison, rather than a degenerate/unreliable number.
- **Optional Layer 2, following the exact pattern Phase 2C established.**
  `DigitalIntegrityModelAnalyzer` (an `ABC` with `is_available()`/`analyze()`) is the pluggable
  interface for a future local, pretrained manipulation-detection model; `NullModelAnalyzer` (always
  unavailable) is the only implementation shipped. **No ML framework or pretrained model dependency
  was added this phase** -- this project's dependencies remain Pillow + numpy only (see
  `requirements.txt`); a real model was judged not practical to add cleanly without a heavy download,
  a paid API, or a credential-handling surface this phase's brief explicitly said to avoid. Disabling
  Layer 2 changes nothing about Layer 1's behavior (verified via
  `test_unavailable_model_analyzer_is_never_called`).
- **No schema changes this phase** -- `digital_evidence_integrity` uses the existing
  `AnalysisResult` table exactly like every other signal; only new Python modules were needed.
- **Validation status: engineering baseline, not yet validated.** Every threshold and weight is
  derived only from this project's own small, controlled, synthetic test fixtures (see
  `tests/unit/test_forensic_features.py` and `tests/unit/test_digital_evidence_integrity_signal.py`)
  -- never from a real manipulated-evidence dataset, which does not exist for this project. No
  precision/recall/accuracy figure is reported anywhere for this signal.
- **Known limitations** (full list in `RISK_REGISTER.md`'s "Digital Evidence Integrity Signal"
  section): cannot detect a cleanly, wholly AI-generated image that was never independently
  compressed/composited (there is no local splice seam for ELA/noise-consistency to find -- this
  baseline detects *local inconsistency*, not *generation*); prone to false positives on flat-color,
  hard-edge synthetic images (screenshots, simple vector-style graphics) that lack natural
  photographic noise -- this project's own perceptual-hash/product-feature test fixtures (flat
  shapes on flat backgrounds) trigger `MANIPULATION_INDICATORS` under this signal for exactly this
  reason, which is why this signal's own tests use a separate, deliberately photo-like synthetic
  fixture (`make_natural_photo_bytes` / `make_spliced_photo_bytes` in `tests/conftest.py`); uniform,
  whole-image transformations (a single global recompression, resize, or filter) are deliberately
  NOT flagged, by design, since they are not evidence of local editing; JPEG-specific (ELA and
  quantization indicators degrade for PNG/WEBP source images, which have no JPEG quantization
  structure to compare against); adversarial editing aware of these specific techniques could likely
  evade them.
- **Tests:** 174 backend tests pass (131 from Phase 1/2A/2B/2C, unchanged in behavior, + 43 new
  covering metadata-indicator extraction, forensic-feature computation on controlled
  normal/recompressed/spliced fixtures, signal-level status classification, the optional-analyzer
  interface via a stub, and end-to-end service/API scenarios). 7 frontend tests pass.
- **Verified manually end-to-end**, live: a normal photograph (`NO_INTEGRITY_CONCERN`, concern score
  0.0), a uniformly recompressed copy of it (still `NO_INTEGRITY_CONCERN` -- ordinary recompression
  alone is never flagged as manipulation), a controlled spliced-patch fixture
  (`MANIPULATION_INDICATORS`, concern score 0.68), and an undersized image
  (`INSUFFICIENT_EVIDENCE`, value `null`) -- all via curl against a live server -- plus a full browser
  UI run screenshotted showing all five signal cards together.
- **What's still NOT built:** risk aggregation, LOW/MEDIUM/HIGH tiering, the ₹ financial model, the
  synthetic dataset + held-out split, the evaluation harness, authentication/multi-tenancy,
  embeddings, pgvector, any real Layer-2 semantic-analyzer implementation for claim/evidence
  consistency, and any real pretrained model for digital evidence integrity. See `TODO.md`.

## Phase 2E-A update — Evaluation Protocol & Frozen Holdout

Established the project's evaluation FOUNDATION -- a hand-curated scenario dataset, a frozen
held-out split, a reusable measurement harness, and a metrics/report layer -- deliberately BEFORE
any risk-aggregation or decision threshold gets tuned. No aggregator, Evidence Integrity Score,
LOW/MEDIUM/HIGH tier, or financial model was implemented this phase; see "What's still NOT built"
below and `TODO.md` Phase 2E-B.

- **New top-level package, `backend/evaluation/`** (sibling to `app/` and `tests/`, run as
  `python -m evaluation.run` from `backend/`), deliberately NOT inside `app/` -- this is
  measurement tooling that consumes the application's service layer, not application code itself.
- **Data provenance is explicit and enforced by the schema, not just prose.** `evaluation/schema.py`
  defines `DataSource` (`DEMO_SYNTHETIC` / `REAL_EXTERNAL` / `HELD_OUT_EVALUATION`) and every one of
  this project's 26 evaluation cases is tagged `DEMO_SYNTHETIC` -- there is no real, labeled
  return-fraud dataset for this project (see `ARCHITECTURE.md` Section 11), and this phase does not
  pretend otherwise anywhere in code, docs, or the generated report.
- **Dataset (`evaluation/dataset.py`): 26 hand-authored scenarios -- 16 development, 10 frozen
  holdout.** Every category from the task brief is represented (clean legitimate, reused evidence
  [exact + recompressed], SKU mismatch, claim/evidence mismatch, digital-integrity anomaly,
  insufficient evidence), plus explicit hard negatives (legitimate uniform recompression, different
  lighting, minor crop, EXIF-free legitimate photos, a legitimately-repeated reference image,
  visually similar different products, a screenshot-like image, an EXIF-only metadata modification).
  Every case's evidence is deterministically RENDERED from a small parameter set
  (`EvidenceFixtureSpec` -- a seed, a JPEG quality, a SKU, or a reference to another case), never
  stored as a raw binary file, so the dataset is fully reproducible from source.
- **Labels describe evidence conditions, never customer intent.** No case, field, or enum value
  anywhere in `evaluation/schema.py` says "fraudulent_customer," "malicious_customer," or
  "criminal" -- tested explicitly (`test_no_case_uses_a_customer_intent_label`).
- **Freeze mechanism (`evaluation/manifest.py` + `evaluation/frozen_holdout_manifest.json`):** the
  frozen-holdout split's canonical JSON manifest is committed to the repo, and its SHA-256
  (`d866c993652f124988147a8470e94cb49a25951a236b5d7d90e2929dbc9af02d`, computed from the actual
  manifest content, never invented) is recorded as `FROZEN_HOLDOUT_MANIFEST_SHA256`. A dedicated
  test suite (`tests/evaluation/test_manifest_freeze.py`) recomputes the hash from the live
  `FROZEN_HOLDOUT_CASES` Python source on every test run and asserts it matches both the recorded
  constant and the committed file byte-for-byte -- any future edit to a frozen case, even one field,
  fails CI until a deliberate re-freeze (`python -m evaluation.manifest --write`, review the diff,
  paste in the new hash, bump `DATASET_VERSION`) is performed. A tamper-detection test
  (`test_manifest_hash_changes_if_a_case_field_is_tampered_with`) proves the mechanism actually
  detects change rather than trivially always matching.
- **Harness (`evaluation/harness.py`) runs the real pipeline, nothing mocked.** Every case goes
  through the exact same `claim_service.create_claim` -> `evidence_service.upload_evidence` ->
  `analysis_service.run_analysis` path the live API uses. Each case runs in its OWN fresh, isolated
  in-memory database (a deliberate design choice, documented in the module docstring): since the
  evidence-reuse signal is intentionally tolerant of resize/recompression/lighting/crop, running
  every case in one shared database would make cases silently cross-contaminate each other's reuse
  results depending on list order. Cases that need genuine reuse-history context declare it
  explicitly via `EvaluationCase.prior_case_ids`, replayed into that case's own isolated database
  before its own evidence is uploaded.
- **Metrics (`evaluation/metrics.py`) are scoped to what each signal actually claims.** Two
  complementary measures per signal: a broad "scenario match rate" (does the actual status fall
  within the case's documented expected condition, including cases where the design itself accepts
  more than one status as correct) and, only for cases with an unambiguous single-status
  expectation, binary precision/recall/false-positive-rate/specificity via a documented per-signal
  flag/no-flag/abstain classification (`SIGNAL_FLAG_RULES`). `baseline_evidence_quality` has no
  binary metrics (it is a usability score, not a risk flag) -- reported via coverage/insufficient
  -rate only. Every ratio with a zero denominator reports the literal string `"NOT_AVAILABLE"`,
  never a fabricated 0.0 or 1.0 (verified in `tests/evaluation/test_metrics.py`).
- **A real, honest finding the evaluation immediately surfaced:** every one of this project's 5 demo
  catalog reference images (flat colors, hard geometric edges -- see `app/catalog/fixtures.py`)
  triggers `MANIPULATION_INDICATORS` under `digital_evidence_integrity` (confirmed empirically while
  building this dataset -- see RISK_REGISTER.md DEI-2). This is not a fair test of that signal (it
  was built and calibrated against photographic evidence), so catalog-derived cases leave that
  signal's expectation unset (excluded from its coverage) rather than being forced into a metric the
  fixture type cannot fairly support -- except one deliberate case (`DEV-015`, a screenshot-like
  fixture) kept with a real "should be clean" expectation specifically so the report surfaces this
  limitation as an observed mismatch rather than hiding it. The development-split report shows
  exactly this: `digital_evidence_integrity` scenario match rate 7/8 (87.5%), with `DEV-015` named
  as the one mismatch.
- **Two real dataset bugs caught and fixed by this phase's own leakage tests, before commit:** (1)
  a frozen-holdout case (`HOLD-002`) and a development case (`DEV-014`) both rendered
  byte-identical catalog-image evidence (same SKU, same default JPEG quality) -- fixed by giving
  each catalog-derived case an explicit, distinct quality value; (2) two `TINY` (20x20px)
  fixtures in different splits were byte-identical since the fixture took no parameters -- fixed by
  giving `TINY` an optional seed that varies its fill shade. Both are exactly the kind of accidental
  cross-split leakage `tests/evaluation/test_dataset_split.py`'s
  `test_no_duplicate_rendered_evidence_bytes_across_splits_except_declared_hard_negatives` exists to
  catch, and did catch, on the first run.
- **Reproducibility verified, not assumed:** running `python -m evaluation.run` twice in two
  completely separate temporary databases produces byte-identical JSON output (aside from the
  generation timestamp) -- verified in
  `tests/evaluation/test_harness_determinism.py::test_evaluation_run_is_deterministic_across_two_runs`.
- **Report (`evaluation/results/latest.json` + `latest.md`):** dataset version, per-split scenario
  -label counts, per-signal coverage/scenario-match-rate/confusion-matrix/insufficient-evidence-rate
  /abstention-rate/binary-flag-metrics, an illustrative (explicitly labeled ASSUMPTION-based, not
  validated) false-positive claim-value figure per signal, a methodology statement, and a
  limitations list -- regenerated by every `python -m evaluation.run` invocation, committed as the
  latest known-good run.
- **No frontend changes this phase** -- evaluation reporting is backend/CLI-only, per the task
  brief; the frontend's existing 5-signal display is untouched and its full test suite still passes
  unchanged.
- **Tests:** 224 backend tests pass (174 from Phase 1-2D, unchanged in behavior, + 50 new covering
  dataset schema validation, split separation and leakage detection, manifest freeze integrity and
  tamper detection, metrics edge cases including `NOT_AVAILABLE`, and harness determinism). 7
  frontend tests pass (unchanged).
- **What's still NOT built:** risk aggregation, an Evidence Integrity Score, LOW/MEDIUM/HIGH
  tiering, the ₹ financial model, authentication/multi-tenancy, embeddings, pgvector, any real
  Layer-2 semantic-analyzer or manipulation-detection model. This phase's evaluation dataset
  (26 cases) is explicitly a foundation, not a statistically powered benchmark -- see
  `evaluation/report.py`'s `LIMITATIONS_STATEMENT` and `TODO.md` Phase 2E-B.

## Phase 2E-B update — Multi-Signal Risk Aggregation

Combined the five independent signals into one transparent `evidence_integrity_score` (0-100), a
`RiskTier` (LOW/MEDIUM/HIGH), and a `RecommendedAction` (AUTO_APPROVE/MANUAL_REVIEW/HOLD). No signal
implementation was rewritten or duplicated -- the aggregator is a new, additive layer
(`backend/app/aggregation/`) that consumes each signal's already-persisted output.

- **Score convention (fixed everywhere):** 100 = strong evidence integrity, 0 = serious integrity
  concerns. `score = round(100 * (1 - weighted_risk))`, where `weighted_risk` is a confidence
  -weighted average of each signal's normalized risk in [0, 1].
- **Normalization (`app/aggregation/normalization.py`)** converts each signal's own status
  vocabulary into `{normalized_risk, confidence, availability}`. Wherever a signal already computed
  a genuine graded value (evidence_reuse's similarity, sku_consistency's similarity,
  digital_evidence_integrity's concern score), normalization uses that real number directly rather
  than inventing a new constant per status. One real bug caught during this: evidence_reuse's
  `NO_PRIOR_MATCH` status can still carry a non-None "closest match" similarity even when nothing
  was close enough to flag (e.g. 0.53 similarity between two genuinely unrelated 64-bit perceptual
  hashes, which is near chance level) -- using that residual number as risk would have punished a
  "no reuse" result for hash noise. Fixed: `NO_PRIOR_MATCH` is always risk=0, confidence=1.0,
  regardless of any residual value. `INSUFFICIENT_EVIDENCE` and `ERROR` are always confidence=0
  (excluded from the weighted average, never converted into risk) -- the task brief's explicit
  requirement that an inability to verify is not evidence of a problem.
- **Missing-evidence handling:** a `coverage` fraction (usable signal weight / total possible
  weight) is computed alongside the score. If coverage falls below `min_coverage_for_low_tier`
  (0.5), the tier is floored at MEDIUM regardless of how clean the few available signals looked --
  "we don't know" can widen the review band but can never silently become an auto-approve. If
  literally no signal produced usable information (coverage 0 -- e.g. every signal errored), the
  score is a fixed neutral midpoint (50), never a guess in either direction.
- **Weights and thresholds, every one documented with a rationale and calibration basis
  (`app/aggregation/config.py`, `AGGREGATION_V1`):**
  - `baseline_evidence_quality`: 0.10 (engineering assumption -- a usability check, not a risk
    signal in itself)
  - `evidence_reuse`: 0.30, `sku_consistency`: 0.30 (development-calibrated -- see below)
  - `claim_evidence_consistency`: 0.20 (engineering assumption -- deliberately capped because for
    WRONG_PRODUCT/INCORRECT_ITEM claims this signal's result is derived from sku_consistency's own
    output, so full independent weight would double-count the same comparison)
  - `digital_evidence_integrity`: 0.10 (development-calibrated -- see below)
  - Tier thresholds: LOW >= 80, MEDIUM >= 55, else HIGH.
- **Development-only calibration (`backend/evaluation/calibrate_aggregation.py`), run and
  documented, never touching the frozen holdout:** every `EvaluationCase.expected_risk_tier` label
  was pre-registered in `evaluation/dataset.py` by scenario category (e.g. CLEAN_LEGITIMATE -> LOW,
  a multi-signal-concern scenario -> MEDIUM/HIGH, a hard negative -> LOW/MEDIUM) BEFORE the
  aggregator was implemented or run against a single case -- three documented exceptions
  (`DEV-015`, `DEV-016`, `HOLD-010`) are left unscored because they exist specifically to
  demonstrate an already-known signal limitation (DEI-2, REUSE-2), not to test the aggregator.
  Two candidate weight sets were tried and both printed by the calibration script:
  - Candidate A (initial guess: `digital_evidence_integrity`=0.20, `evidence_reuse`=0.25,
    `sku_consistency`=0.25) scored **13/14** labeled development cases correctly. The one miss: a
    CLEAN_LEGITIMATE case (correct SKU, no reuse, legible evidence) landed MEDIUM instead of LOW,
    because its evidence was a demo-catalog reference image -- confirmed to falsely trigger
    `digital_evidence_integrity`'s `MANIPULATION_INDICATORS` (RISK_REGISTER.md DEI-2) -- and at a
    0.20 weight this was enough to pull an otherwise-clean case out of LOW.
  - Candidate B (`digital_evidence_integrity` lowered to 0.10, the freed weight moved to
    `evidence_reuse`/`sku_consistency` at 0.30 each) scored **14/14**. Locked as `aggregation-v1`.
  - The tier thresholds (80/55) were confirmed, not invented, against these same 14 cases: the
    weakest hard-negative case that must stay out of HIGH scored exactly 80 (right at the LOW
    boundary), and a genuine two-signal-concern case (SKU mismatch AND claim mismatch on the same
    evidence) scored 54 (just below 55, landing HIGH) -- both threshold placements are recorded
    with these exact numbers in `config.py`.
- **Frozen holdout evaluation, run exactly once, after the configuration above was locked:** 10
  scenarios, **9/10 carry an `expected_risk_tier` label** (`HOLD-010` is the documented reuse
  -limitation exception). Result: **9/9 (100%) tier-scenario match rate**, zero false-auto-approval
  cases, zero false-high-risk cases. This is reported as "scenario decision performance," never
  "fraud detection accuracy" -- see `evaluation/tier_metrics.py`'s module docstring for why that
  distinction is enforced in code, not just in prose.
- **Explanations (`app/aggregation/aggregator.py`)** always include the score, tier, recommended
  action, up to 3 ranked key factors (concerns first, reassuring factors when the case is
  genuinely clean), and a fixed closing disclaimer: "This assessment identifies evidence that may
  require verification. It does not establish that the customer committed fraud or that the claim
  is fraudulent." Every explanation and API response is tested against forbidden affirmative fraud
  -claim phrases (never a naive "fraud" substring ban, which would also catch the hedge itself).
- **Merchant exposure:** additive `Claim.claim_value_inr` (nullable -- no fabricated placeholder
  when absent). `potential_exposure_inr = claim_value_inr` when set, `None` (not a guessed number)
  otherwise. Explicitly labeled "potential merchant exposure," never "guaranteed loss" -- the full
  expected-loss/savings model is Phase 2F.
- **API:** new `GET /api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment`, computed fresh
  on every request from already-persisted signal results (nothing new is persisted; no client input
  can influence the score -- verified in `test_client_cannot_submit_its_own_score`). Individual
  signal results remain fully accessible in the response's `signals` array, never hidden behind the
  aggregate.
- **Frontend:** a `RiskAssessmentView` panel (score, tier, action, exposure, key factors, and an
  explicit "this is an evidence-risk assessment, not a fraud determination" banner) renders above
  the existing five signal cards on the claim-detail page. `ClaimForm` gained an optional "Claim
  value in INR" input.
- **Tests:** 290 backend tests pass (224 from Phase 1-2E-A, unchanged in behavior, + 66 new covering
  normalization, aggregation formula/bounds/tiers/actions, conflicting-signal handling, missing
  -/insufficient-evidence handling, explanation generation, exposure calculation, the calibration
  process itself, tier metrics, and low/medium/high/insufficient API scenarios). 7 frontend tests
  pass (unchanged count, extended for the new risk-assessment panel).
- **What's still NOT built:** the ₹ expected-loss/savings financial model, production
  authentication/multi-tenancy, an evaluation dashboard, real merchant data, and any additional ML
  signal. See `TODO.md` Phase 2F.

## Phase 2F update — Merchant Economics

Added a decision-support merchant-economics layer (`backend/app/economics/`) translating the
risk-aggregation output (Phase 2E-B) into an estimate of financial impact. No signal or aggregation
code was modified -- economics is a new, additive layer composed at the service/API layer only, kept
deliberately separate from risk calibration (see RISK_REGISTER.md's economics entries for why).

- **What it computes, per already-computed risk assessment:** `estimated_avoidable_loss_inr`,
  `estimated_review_cost_inr`, `estimated_false_positive_cost_inr`, `expected_net_savings_inr`, and
  `roi` (or the literal string `"NOT_AVAILABLE"` when no review cost was incurred to compute a return
  against). All money fields are `null`, never a fabricated placeholder, when `claim_value_inr` was
  never recorded.
- **The Evidence Integrity Score is NOT a fraud probability, and this layer never treats it as one.**
  No code path computes or exposes a `fraud_probability`. Where a probability-like factor is needed
  for economic modeling, it is a separately-labeled economic assumption
  (`avoidable_loss_rate_by_tier`) -- about how much of a *tier's* exposure a review/hold action is
  modeled to catch, never a statement about any individual customer's likelihood of fraud. See
  `app/economics/__init__.py` and `config.py`'s module docstrings.
- **Every parameter is categorized OBSERVED / ASSUMPTION / CALCULATED** (`app/economics/config.py`'s
  `ParameterCategory`). This project has no real merchant operations-cost data and no real
  fraud-outcome ground truth, so every parameter in the locked `economics-v1` configuration is an
  ASSUMPTION, explicitly marked "DEMO ASSUMPTION" in its own rationale string:
  - `manual_review_cost_inr` = ₹40 (DEMO ASSUMPTION -- a placeholder reviewer-time cost).
  - `false_positive_cost_inr` = ₹150 (DEMO ASSUMPTION -- cost of unnecessarily escalating a
    legitimate claim: delayed refund, support contact, relationship friction).
  - `avoidable_loss_rate_by_tier`: LOW = 0.02, MEDIUM = 0.20, HIGH = 0.50 (all DEMO ASSUMPTION, not
    measured fraud rates -- HIGH's rate reproduces this phase's own worked example: ₹5,000 exposure
    -> ₹2,500 expected avoidable loss).
- **Formula (`app/economics/calculator.py`), deterministic, no learned/opaque model:**
  ```
  estimated_avoidable_loss_inr = potential_exposure_inr * avoidable_loss_rate[tier]
  ```
  reported for **every** tier as an informational figure ("what this tier's assumption implies is at
  stake"), regardless of the recommended action. Review cost, false-positive cost, net savings, and
  ROI, by contrast, are only ever nonzero when the recommended action actually performs a review step
  (`MANUAL_REVIEW` or `HOLD_REQUEST_ADDITIONAL_EVIDENCE`) -- `AUTO_APPROVE` performs no verification
  step, so attributing "savings" to it would fabricate a benefit that never occurred. This is a
  documented design decision (see the module docstring), not an oversight.
  ```
  estimated_review_cost_inr = manual_review_cost_inr if action requires review else 0
  estimated_false_positive_cost_inr = (1 - avoidable_loss_rate[tier]) * false_positive_cost_inr if action requires review else 0
  expected_net_savings_inr = (avoidable_loss - review_cost - false_positive_cost) if action requires review else 0
  roi = expected_net_savings_inr / estimated_review_cost_inr, or "NOT_AVAILABLE" if review cost is 0
  ```
  `(1 - avoidable_loss_rate[tier])` is used as the modeled share of a tier's claims that are
  legitimate -- a direct, documented derivation of the same declared assumption used for avoidable
  loss, not a newly invented figure.
- **Edge cases, all directly tested:** missing claim value -> every money field `null`, never a
  fabricated number; ₹0 claim -> zero exposure/loss, but review cost is still charged (reviewing
  isn't free just because the claim happens to be worth nothing) -- net savings can legitimately be
  negative, which is an honest model output, not a bug; a negative claim value is rejected at API
  intake (`ClaimCreate.claim_value_inr`'s `ge=0`) and additionally clamped to zero inside the
  calculator itself as defense-in-depth, since the evaluation dataset has no Pydantic validation on
  this field; unusually large claims scale without special-casing.
- **API:** `GET /api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment` now also returns an
  `economics` object (`claim_value_inr`, `potential_exposure_inr`, `estimated_avoidable_loss_inr`,
  `estimated_review_cost_inr`, `estimated_false_positive_cost_inr`, `expected_net_savings_inr`,
  `roi`, `assumptions_version`), computed fresh on every request from the already-computed risk
  assessment -- nothing new is persisted, and no client input (this remains a GET endpoint with no
  accepted request body) can influence any of these figures, including `expected_net_savings`,
  `risk_score`, or a fabricated `loss_probability`.
- **Evaluation:** the harness (`evaluation/harness.py`) computes economics for every scenario using
  the exact same function the live API uses; `evaluation/economics_metrics.py` rolls these up into a
  per-split total (total exposure/avoidable loss/review cost/false-positive cost/net savings),
  reported in `evaluation/results/latest.md`'s new "Merchant economics rollup" section --
  illustrative only, built from `economics-v1`'s DEMO ASSUMPTION parameters over the synthetic
  dataset, never used to tune any risk threshold or weight (verified by
  `test_calibration_module_never_imports_economics`, mirroring the same import-boundary check already
  applied to the frozen holdout).
- **Frontend:** the risk-assessment panel gained a "Merchant Impact" section (estimated avoidable
  loss, estimated review cost, expected net savings, ROI) plus an explicit assumption notice ("Economic
  estimates use configurable demo assumptions... not measured merchant savings... not a guarantee of
  savings"), rendered inside the existing `RiskAssessmentView` panel, above the five signal cards.
- **Tests:** 322 backend tests pass (290 from Phase 1-2E-B, unchanged in behavior, + 32 new covering
  the calculator's formulas/edge cases/tier-specific assumptions, the API's LOW/MEDIUM/HIGH economics
  scenarios and security guarantees, and the evaluation rollup). 7 frontend tests pass (unchanged
  count, extended for the new Merchant Impact section).
- **Verified manually end-to-end**, live: a LOW-tier claim (₹2,000 exposure, ₹0 review cost, ROI
  `NOT_AVAILABLE`) and a HIGH-tier claim (₹5,000 exposure -> ₹2,500 avoidable loss, ₹40 review cost,
  ₹75 false-positive cost, ₹2,385 net savings) via a live API smoke test, plus a full browser UI run
  screenshotted showing the Merchant Impact panel rendering the exact same HIGH-tier figures above the
  five signal cards.
- **What's still NOT built:** a real merchant-calibrated cost/loss-rate dataset, historical
  refund-outcome validation of any parameter, segment-level (per-category or per-merchant) economics,
  production authentication/multi-tenancy, an evaluation dashboard, and any additional ML signal. See
  `TODO.md` Phase 3+.

## Phase 2G update — Final Red-Team & Submission Hardening

No new features, signals, models, or infrastructure added this phase, per its own explicit scope --
this phase found and fixed genuine issues, added adversarial test coverage, and verified the
already-complete system, nothing more.

- **System audit:** full repository scan for dead code, duplicate logic, broken imports, secrets,
  and generated artifacts -- none tracked. Found and fixed two genuine stale-text bugs:
  `app/signals/baseline_quality.py`'s explanation and `AnalysisResultView.tsx`'s banner both still
  claimed other signals or the combined score were "not yet implemented," which had been false since
  Phase 2D/2E-B; the same stale claim was also removed from `evaluation/report.py`'s
  `LIMITATIONS_STATEMENT`.
- **Red-team test suite** (`backend/tests/redteam/`, 13 new tests, all empirically verified against
  the real running code before being written): per-signal adversarial scenarios (mirrored reuse
  image, legitimate same-claim repeated photo, unusual aspect ratios, a drastic SKU background
  change, flat-color/screenshot digital-integrity false positives) and the five named aggregator
  combination cases (isolated strong-weight concern, multiple independent concerns, mostly/entirely
  insufficient evidence, strong evidence plus one weak anomaly, multiple simultaneous ambiguous hard
  negatives).
- **Genuine finding, documented not "fixed" by changing the model:** a true zero-coverage case
  (every signal unavailable) resolves to HIGH/HOLD, not MEDIUM -- `zero_coverage_score` (50) already
  falls below `medium_tier_min_score` (55), and the coverage floor only ever promotes a raw LOW tier
  to MEDIUM. This is arguably the correct conservative outcome (verifying nothing means asking for
  more evidence), but was previously mis-described in `config.py`'s own comment as "forced to at
  least MEDIUM" -- corrected, and recorded in RISK_REGISTER.md's AGG-5 entry.
- **Economics red-team:** confirmed the existing 20 `tests/economics/test_calculator.py` tests
  already cover every scenario this phase asked for -- no duplication added.
- **Frozen-holdout integrity re-verified**, unchanged: manifest hash intact, development/holdout
  disjoint, no duplicate rendered bytes across splits, calibration code still proven to import
  neither the frozen holdout nor economics figures.
- **Security review:** upload validation, path-traversal resistance (server-generated storage paths
  only), generic error responses (no internal path/traceback ever reaches a client), no PII beyond
  product need, and confirmation that no client input can influence the risk-assessment/economics
  response. Noted one minor API-hygiene nuance (request schemas don't set `extra="forbid"`, so
  unknown POST fields are silently ignored rather than rejected -- not exploitable, since service
  code builds ORM objects from named fields only). The known Phase 2A limitation (evidence-reuse
  comparison is system-wide, not per-merchant, since no auth/multi-tenancy exists) remains
  unresolved and remains documented, not silently claimed fixed.
- **Full live browser UX walkthrough** for all three risk tiers -- clear wording, no stale text, no
  fraud-claim language, visible assumption disclaimers, clear manual-review/hold language.
- **Three deterministic demo scenarios**, verified via both an API smoke test and a live
  headless-browser run (not fabricated): LOW (score 82, AUTO_APPROVE), MEDIUM (score 77,
  MANUAL_REVIEW), HIGH (score 54, HOLD_REQUEST_ADDITIONAL_EVIDENCE) -- documented in README.md's new
  "Demo" section, built entirely from the existing demo catalog (no new binary files).
- **Final evaluation re-run:** development 14/14 and frozen-holdout 9/9 labeled scenario-tier
  matches (both 100%, unchanged from Phase 2E-B/2F), zero false-auto-approvals, zero
  false-high-risk cases, manifest INTACT.
- **Tests:** 335 backend passing (322 from Phase 1-2F, unchanged in behavior, + 13 new). 7 frontend
  tests passing, `tsc` clean, `vite build` succeeds.
- **Performance sanity check:** one full local analysis request (upload + all five signals +
  risk-assessment) measured at ~65ms end-to-end -- no bottleneck, nothing optimized because nothing
  needed it.

The original audit content follows unchanged, as the historical record of the pre-Phase-1 state.

---

## Audit method

Checked, in order: git log/branches/remotes across the whole repo (not just the working tree), full recursive file listing, hidden files, package/dependency manifests, test directories, dataset directories, documentation files, and the sandbox's available runtimes (Python/Node/Docker/Postgres) since none of that is pinned in-repo yet.

## 1. What already exists

The repository is **effectively empty**. Git history is a single commit:

```
f1063a2  Add architecture spec for Return Evidence Integrity Engine
```

There is exactly one file in the entire repo (besides `.git/`):

- `ARCHITECTURE.md` — a 327-line architecture specification written in a prior session, covering a broader 6-stage pipeline design (ingestion → manipulation → reuse → SKU → consistency → contextual → aggregation → explanation → decision → financial impact). It contains no code, only prose/diagrams/tables.

No other branch on `origin` carries different or additional content — `origin/claude/return-evidence-integrity-arch-f7h9kh` is the only remote branch, and it matches local HEAD exactly.

There is:
- No source code (backend or frontend), in any language.
- No package manifest (`requirements.txt`, `pyproject.toml`, `package.json`, `poetry.lock`, etc.).
- No `.gitignore`, `LICENSE`, `README.md`, or CI configuration (`.github/workflows`, etc.).
- No tests of any kind.
- No datasets, synthetic or otherwise, and no dataset-generation scripts.
- No configuration files (`.env.example`, Docker Compose, infra-as-code).
- No database schema/migrations (only described in prose in `ARCHITECTURE.md`).

## 2. What works

Nothing is executable yet, so "works" doesn't apply to application code. What is confirmed available in the **execution environment** (not committed to the repo, but usable once we start building) is:

| Tool | Version confirmed |
|---|---|
| Python | 3.11.15 |
| pip | 24.0 |
| Node.js | 22.22.2 |
| npm | 10.9.7 |
| Docker | 29.3.1 |
| PostgreSQL client | 16.13 |

None of these are pinned or declared in the repo — they're just what happens to be present in this sandbox. A fresh dev/CI environment has no guarantee of matching this, so pinning (Python version file, lockfiles, Docker base images) is a Day-0 task, not optional polish.

## 3. What is broken

Nothing — there is no application to be broken. The only thing worth flagging as a gap rather than a defect: the existing `ARCHITECTURE.md` describes a **6-stage** pipeline (including a "contextual consistency" stage and a generic "financial impact" section in USD-agnostic terms), while the current brief specifies a **4-signal** model with ₹-denominated exposure and three named decision outcomes (LOW/MEDIUM/HIGH → AUTO APPROVE/MANUAL REVIEW/HOLD). These two documents are no longer in agreement. That's addressed in this pass by rewriting `ARCHITECTURE.md` to be the single authoritative, current-scope document (see Section 4/5 below) rather than maintaining two competing specs.

## 4. What can be reused

From the prior `ARCHITECTURE.md`, the following thinking carries forward unchanged into the rewritten version, because it's scope-independent and still correct:

- The **stage-as-pure-function contract** (`(claim, evidence, context) → {score, confidence, flags[]}`), including the rule that a failed/uncertain signal must reduce aggregate confidence rather than silently default to "clean."
- The **data-provenance discipline**: public benchmark data / custom real data / synthetic data / held-out test data kept strictly separate, with every reported metric labeled by which bucket it came from.
- The **decision-support, not decision-making** posture (human-in-the-loop, no autonomous denial) — this is *reinforced*, not weakened, by the new brief's explicit "strictly defensive" constraint.
- The general system diagram shape (ingestion → signals → aggregation → explanation → decision → financial impact), reduced to the four named signals.

Nothing else exists to reuse (no code).

## 5. What should be removed

Nothing needs deletion — there's no dead code, no unused dependency, no stale config. The one cleanup action taken in this pass is **superseding** the old `ARCHITECTURE.md` content (6 stages, generic currency, no named decision tiers) with a rewritten version matching the current brief (4 signals, ₹ exposure, LOW/MEDIUM/HIGH → AUTO APPROVE/MANUAL REVIEW/HOLD). The prior version remains recoverable from git history (`f1063a2`) if anything from it is needed later — it is not being force-deleted, just replaced as the live spec.

## 6. Missing components (everything, itemized)

Since the repo is a blank slate, this is the full build list, not a diff:

- Repo scaffolding: `backend/`, `frontend/`, `data/`, `infra/`, `docs/` directories; `.gitignore`; `LICENSE`; `README.md`.
- Dependency manifests: Python (`pyproject.toml` or `requirements.txt` + pinned lockfile), Node (`package.json` + lockfile).
- Stage I/O schema/contract definitions (the `StageResult` shape referenced in the architecture doc doesn't exist as code yet).
- Database schema (Postgres DDL/migrations for the entities listed in the architecture doc — none exist).
- Synthetic dataset: no images, no generation script, no manifest, no train/held-out split.
- All four signal implementations (manipulation, reuse, SKU consistency, claim/evidence consistency).
- Aggregation logic (weighted-sum scorer, tier thresholds, action mapping).
- Explanation generator.
- Financial exposure model (₹ formulas).
- API layer (FastAPI or otherwise) and its routes.
- Frontend/dashboard (or even a minimal CLI/JSON demo harness).
- Evaluation harness and scenario test suite.
- CI configuration, test suite (unit + evaluation).
- `.env.example` / secrets-handling convention.
- Docker Compose or other local-run configuration.

## 7. Proposed final architecture

Full detail lives in the rewritten `ARCHITECTURE.md`. Summary: a FastAPI backend runs four independent, individually-fallback-capable signal modules (manipulation, reuse, SKU consistency, claim/evidence consistency) over evidence tied to a claim; a transparent rule-based aggregator combines their scores (confidence-weighted, never silently dropping a failed signal) into an Evidence Integrity Score mapped to LOW/MEDIUM/HIGH; a template-based explainer cites the specific flags that drove the score; a deterministic financial model estimates ₹ exposure and expected loss/savings under stated, non-fabricated assumptions; a reviewer-facing decision endpoint captures the human outcome, which becomes the only real label source going forward. Postgres (+pgvector for embedding similarity) is the store; object storage holds raw evidence files; a React/Next.js dashboard is the reviewer UI, built after the pipeline is provable via API/CLI.

## 8. Dependency concerns

Since no manifest exists yet, this is about decisions to make, not problems to fix:

- **ML library weight vs. hackathon time budget:** a full `torch` + CLIP install is heavy and slow to set up under time pressure. Recommend `open_clip` or a small ONNX-exported embedding model, decided before Signal 3/2 implementation starts, not mid-build.
- **pgvector availability:** Postgres 16 client is present in the sandbox, but the `pgvector` *extension* must be confirmed installable in whatever Postgres instance actually runs the app (local Docker image `pgvector/pgvector:pg16` is the safe choice) — this needs verifying before the DB schema is written, with a documented in-memory-cosine-similarity fallback if it can't be installed in time.
- **VLM/API dependency:** Signals 3 and 4's VLM-assisted paths require an external API key. This must go through environment variables and `.env.example`, never committed, and the whole pipeline must work (in reduced-confidence mode) with that key absent, per the fallback design already specified.
- **No lockfiles yet:** once dependencies are chosen, both Python and Node lockfiles must be committed immediately — with a small team on a deadline, dependency drift between two people's machines is a realistic time-sink risk, not a hypothetical.

## 9. Dataset concerns

- **No dataset exists at all** — not even a synthetic one. This is the single largest actual gap, larger than any code gap, because every downstream signal and every evaluation claim depends on it.
- **GenImage-style public sets are scoped correctly only as a manipulation-detector sanity check.** They must never be cited as evidence that the reuse, SKU-consistency, claim-consistency, or aggregate fraud signals work — those have no public dataset and won't get one in this project. Any documentation or demo material that blurs this line is a scientific-integrity failure, not a nuance.
- **The synthetic corpus must be built with the held-out split decided and frozen before any threshold tuning happens.** Because there's no code yet, there's also no risk yet of having *already* leaked test data into training/thresholds — but this is the top implementation-order risk once building starts (see `IMPLEMENTATION_PLAN.md` — dataset + split precede every signal that needs tuning).
- **Synthetic ≠ ground truth.** Every synthetic label is "true by construction of how we generated it," not "true because it reflects real customer fraud behavior." All documentation, demo narration, and code comments must preserve this distinction; it must not get flattened to "accuracy: X%" anywhere.

## 10. Evaluation concerns

- No evaluation harness, no metrics, no scenario suite exist yet — which is the correct starting state (nothing has been fabricated because nothing has been measured).
- The implementation plan must build the held-out split and the scenario test suite *before* or *alongside* the first signal, not after — evaluation-as-afterthought is how leakage and unfalsifiable claims happen under hackathon time pressure.
- No single end-to-end "accuracy" number should ever be produced, because there is no real fraud-label ground truth to compute it against — only per-signal metrics on synthetic/held-out data (labeled as such) and scenario-suite pass/fail against author-intended tiers.
- False positives need an explicit metric slot (false-positive rate on synthetic legitimate claims), not just true-positive/recall — the brief requires this to be a first-class concern, not an afterthought bullet.

## 11. Security concerns

Nothing is exploitable yet (no running code), but these must be designed in from the first commit, not retrofitted:

- Evidence images can contain private customer environments — access control and retention policy need to exist before any real upload path is built, even in a demo.
- Multi-tenant isolation (merchant-scoped data) needs to be in the DB schema from the first migration, not added later — retrofitting row-level isolation onto an existing schema is the kind of task that gets skipped under deadline pressure.
- Aggregation weights/thresholds must never be returned in any API response — this is a fraud-detection system, and exposing the scoring boundary is a direct gaming vector.
- File upload validation (type, size limits) must exist from the first ingestion endpoint — unvalidated upload handling is the most common concrete vulnerability in exactly this kind of feature.
- Any VLM/API key must go through env vars and `.gitignore`d secrets, never inline or committed — worth stating explicitly given how easy this is to get wrong in a rushed hackathon commit.

## 12. Recommended implementation order

Full detail in `IMPLEMENTATION_PLAN.md`. Top-level sequence and *why* this order: scaffolding/tooling → data contracts (schemas before code that depends on them) → synthetic dataset + frozen held-out split (before any tunable signal) → Signal 1 (manipulation, no dataset dependency beyond generic images) → Signal 2 (reuse, needs the synthetic corpus's duplicate/edited pairs) → Signal 3 (SKU consistency, needs a small product catalog) → Signal 4 (claim/evidence consistency, hardest signal, benefits from the other three being stable first) → aggregation + tiering → explanation → financial model → API wiring → evaluation harness run on the frozen held-out set → minimal frontend → documentation/demo pass. Dataset-and-split work is deliberately pulled forward, ahead of most signal code, because every later evaluation claim depends on it being done first and done honestly.
