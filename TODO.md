# TODO — Return Evidence Integrity Engine

Tracks what's done and what remains, mapped to `IMPLEMENTATION_PLAN.md`. Update this file as each
phase progresses; don't let it drift from what's actually merged.

## Phase 0 — Audit & Planning — DONE

- [x] `PROJECT_STATE.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_PLAN.md`, `RISK_REGISTER.md`

## Phase 1 — Minimum MVP — DONE (this commit)

- [x] Repo scaffolding (`backend/`, `frontend/`), `.gitignore`, `requirements.txt`, `package.json`
- [x] Data contracts: `Claim`, `Evidence`, `AnalysisResult` models + Pydantic schemas
- [x] Untrusted-image validation: MIME check, size limit, decode verification, decompression-bomb
      guard, SHA-256, dimensions, EXIF presence, safe filename handling, safe atomic file writes
- [x] Preprocessing: RGB normalization, bounded-size grayscale array for analysis
- [x] ONE real baseline signal (`baseline_evidence_quality`): Laplacian-variance sharpness +
      resolution-adequacy check, explicit `BASELINE_ONLY` / `INSUFFICIENT_EVIDENCE` / `ERROR`
      states, never a fabricated score
- [x] Claim/evidence/analysis services + FastAPI routes (create claim, list claims, get claim,
      upload evidence, get evidence, get evidence file, run analysis, get analysis)
- [x] Structured error handling (`ValidationError`/`NotFoundError`/`StorageError` → JSON), logging
- [x] Frontend: dashboard, claim creation, claim selection, evidence upload, analyze button,
      loading state, result view (explicitly distinguishing baseline vs. future signals), error state
- [x] Backend tests: 40 passing (unit: validation, preprocessing, claim service, evidence service,
      baseline signal; API: claims, evidence, analysis)
- [x] Frontend tests: 6 passing (dashboard load/empty/error/create flow; upload→analyze→result flow;
      upload validation error flow)
- [x] Verified manually end-to-end: backend via curl, full UI flow via a real headless-browser run
      (dashboard → create claim → upload → analyze → result; and the upload-rejection error path)

## Phase 2A — Evidence Reuse Signal — DONE (this commit)

- [x] Signal 2 (`evidence_reuse`): pHash baseline only, as scoped for this phase — no embeddings, no
      vector database yet (both explicitly deferred to Phase 2B+)
- [x] Perceptual hashing (`app/imaging/perceptual_hash.py`): numpy-only 2D DCT-II over a 32x32
      grayscale downsample, thresholded into a 64-bit fingerprint; Hamming distance as the
      similarity metric
- [x] Reuse index: `Evidence.perceptual_hash`, computed and stored at upload time (extends the
      existing `Evidence` table rather than introducing a new one)
- [x] Similarity search against all previously indexed evidence (system-wide, self-excluded),
      distinguishing `NO_PRIOR_MATCH` / `POSSIBLE_REUSE` / `HIGH_SIMILARITY_REUSE`, with documented
      (not validated) distance thresholds -- see `app/config.py`
- [x] Multi-signal analysis: `run_analysis` now runs a registry of signals
      (`baseline_evidence_quality`, `evidence_reuse`) and persists one row per signal;
      `AnalysisResult.signal_status` widened from a single closed enum to a plain string so each
      signal can own its own status vocabulary (documented in `app/models/analysis.py`)
- [x] API: `POST`/`GET .../analysis` now return an `AnalysisReport` (`{claim_id, evidence_id,
      signals: [...]}`) instead of one bare signal object -- the one deliberate, documented API
      shape change this phase makes; each individual signal's fields are unchanged
- [x] Frontend: "Evidence Integrity Signals" section rendering both signals independently, with
      careful, non-accusatory language ("requires verification", never "fraud detected")
- [x] Backend tests: 62 passing (20 new: hashing identical/resized/recompressed/different images,
      reuse-signal similarity logic incl. self-match exclusion, service-level first/second/unrelated
      scenarios, API duplicate/near-duplicate/unrelated scenarios) -- all 42 Phase 1 tests still pass
- [x] Frontend tests: 6 passing (updated for the multi-signal report shape)
- [x] Verified manually end-to-end: curl scenarios for an original upload (no match), a recompressed
      near-duplicate (`HIGH_SIMILARITY_REUSE`, hash distance 0/64), a byte-identical duplicate
      (`HIGH_SIMILARITY_REUSE`, `sha256_exact_match=true`), and an unrelated image (`NO_PRIOR_MATCH`,
      real computed similarity reported); full UI flow screenshotted showing both signal cards

## Phase 2B — Product/SKU Consistency Signal — DONE (this commit)

- [x] Signal 3 (`sku_consistency`): classical color/shape descriptor baseline only, as scoped for
      this phase — no learned embeddings, no VLM-assist yet (both explicitly deferred to Phase 2C+)
- [x] Demo/development product catalog (`app/catalog/fixtures.py`): 5 generic, non-branded,
      programmatically-drawn products (smartphone, backpack, running shoe, headphones, coffee
      machine) — never real merchant data, explicitly marked `is_demo_catalog=true` in the schema
- [x] Product feature representation (`app/imaging/product_features.py`): a 48-dim
      background-subtracted descriptor (foreground shape via a 4x4 grid + per-cell hue + a global
      foreground hue histogram, each block independently L2-normalized), computed with Pillow +
      numpy only — no new dependency. Two earlier, simpler designs were tried and empirically
      rejected before this one (see the module docstring and PROJECT_STATE.md) because they were
      either dominated by shared background color or by raw hue magnitude
- [x] Catalog persistence: `Product` + `ProductReferenceImage` tables (new), `Claim.product_sku`
      column (new, no FK constraint -- an unknown SKU is a signal-level `INSUFFICIENT_EVIDENCE`
      result, not a database error), reusing the existing SQLAlchemy/SQLite persistence layer
- [x] Similarity: cosine similarity between evidence and reference feature vectors, thresholds
      (`SKU_MATCH` >=0.90, `SKU_REVIEW` >=0.75, else `SKU_MISMATCH`) empirically derived only from
      this project's own 5 demo fixtures — explicitly NOT validated against real product photography
      or any fraud-labeled dataset (see `app/config.py`)
- [x] `EvidenceContext` extended with `CatalogLookup` (claimed SKU resolved against the catalog by
      the service layer, handed to the signal as plain data -- same pattern as the reuse signal's
      `PriorEvidenceRecord`, so signals never touch SQLAlchemy directly)
- [x] `GET /api/catalog/products` — lists the demo catalog for the frontend's SKU picker; never
      exposes `stored_path` or any filesystem detail
- [x] Frontend: claim-creation form gets an optional SKU dropdown populated from the catalog; result
      view adds a "Product / SKU Consistency" card showing the claimed SKU, similarity, and status
- [x] Backend tests: 91 passing (29 new: feature-extraction determinism/tolerance/discrimination,
      signal logic for all four statuses incl. missing-SKU/unknown-SKU/no-reference-image, service-
      level correct/similar/different/unknown-SKU scenarios, API end-to-end scenarios, catalog
      listing) -- all 62 Phase 1+2A tests still pass unchanged
- [x] Frontend tests: 7 passing (SKU picker population, three-signal result rendering)
- [x] Verified manually end-to-end: curl scenarios for a correct-SKU image (`SKU_MATCH`, similarity
      100%), a wrong-SKU image (`SKU_MISMATCH`, similarity 42.8%), and a claim with no SKU set
      (`INSUFFICIENT_EVIDENCE`, value `null`); full UI flow screenshotted showing all three signal
      cards together, including the SKU card's `SKU: DEMO-SHOE-001` / similarity / status display

## Phase 2C — Claim/Evidence Consistency Signal — DONE (this commit)

- [x] Signal 4 (`claim_evidence_consistency`), the last of the four named signals from
      `ARCHITECTURE.md` — a two-layer design where Layer 1 (deterministic taxonomy/rule baseline)
      always runs and works completely independently; Layer 2 (optional semantic-analyzer
      assistance) is an interface only, shipped disabled (see "VLM support status" below)
- [x] Claim taxonomy (`app/claims/taxonomy.py`): 7 categories (DAMAGED_PRODUCT, WRONG_PRODUCT,
      MISSING_PART, DEFECTIVE_PRODUCT, INCORRECT_ITEM, EMPTY_PACKAGE, OTHER), mapped from the
      existing `ClaimReasonCategory` (5 values) plus a fixed keyword list against free-text
      `claim_reason_text` for the two categories the coarse dropdown can't represent
      (MISSING_PART, EMPTY_PACKAGE) — `ClaimReasonCategory` itself deliberately NOT extended this
      phase (see the module docstring for why)
- [x] Evidence expectations per category, each honest about whether it's checkable at all: only
      WRONG_PRODUCT/INCORRECT_ITEM get a real quantitative answer (deferred to the already-computed
      SKU-consistency result, never recomputed); DAMAGED_PRODUCT/DEFECTIVE_PRODUCT/MISSING_PART/
      EMPTY_PACKAGE land at `CLAIM_REVIEW` (evidence legible, semantics not verifiable from pixels
      alone) or `INSUFFICIENT_EVIDENCE` (evidence illegible); OTHER always
      `INSUFFICIENT_EVIDENCE` (no taxonomy expectation defined)
- [x] `EvidenceContext` extended with `UpstreamSignalSummary` for both `baseline_quality_result` and
      `sku_consistency_result` -- both signals are computed once in `run_analysis`, before the
      registry loop, specifically so Signal 4 never recomputes either algorithm
- [x] Optional Layer 2 interface (`ClaimEvidenceSemanticAnalyzer`, `SemanticObservation`) with a
      `NullSemanticAnalyzer` default that always reports itself unavailable -- no VLM/LLM client, no
      API key, no paid dependency added this phase; tested via a fake stub analyzer to prove the
      interpretation logic is real, not vaporware, without claiming any production model exists
- [x] Backend tests: 131 passing (105 unchanged + 26 new: taxonomy mapping, signal logic for all
      four statuses including the SKU-deferral path and both illegible/unknown-category insufficient
      paths, the optional-analyzer interface with a stub, service-level and API-level end-to-end
      scenarios) -- all Phase 1/2A/2B tests unchanged in behavior
- [x] Frontend tests: 7 passing (updated for the four-signal report; asserts no fabricated value is
      shown when the signal genuinely has none)
- [x] Verified manually end-to-end: curl scenarios for a WRONG_ITEM claim with matching-SKU evidence
      (`CLAIM_CONSISTENT`), a DAMAGED claim with legible-but-ambiguous evidence (`CLAIM_REVIEW`), a
      WRONG_ITEM claim with unrelated evidence (`CLAIM_EVIDENCE_MISMATCH`, via a real `SKU_MISMATCH`
      underneath), and an OTHER claim (`INSUFFICIENT_EVIDENCE`); full UI flow screenshotted showing
      all four signal cards together in the requested order

## Phase 2D — Digital Evidence Integrity Signal — DONE (this commit)

- [x] Signal 1 (`digital_evidence_integrity`) implemented, the fourth and last named signal from
      `ARCHITECTURE.md` — NOT a generic AI-image detector and NOT a fraud detector; reports
      digital-manipulation/synthetic-generation/metadata/image-integrity INDICATORS only, never a
      "customer is fraudulent" conclusion
- [x] Multiple defensible, genuinely-computed low-level indicators, never one mysterious binary
      classifier and never a fabricated proxy (no "if entropy > X: AI_GENERATED", no "if EXIF
      missing: manipulated"):
      - Error-Level-Analysis (ELA) local-anomaly indicator (`app/imaging/forensic_features.py`):
        resaves the image at a fixed reference JPEG quality and measures how far the most extreme
        grid cell's error deviates from the image's overall error — a genuinely spliced,
        independently-precompressed patch produces a large local deviation; a uniform, whole-image
        recompression does not (by design)
      - Per-cell noise/texture-consistency indicator: coefficient of variation of per-cell
        Laplacian-variance texture estimates, a second, independent corroborating signal
      - JPEG quantization-table descriptive indicator: purely diagnostic (mean quantization step,
        chroma/luma ratio); flags only the unusual case of a JPEG with no quantization table at all
      - EXIF metadata-anomaly indicators (`app/imaging/metadata_forensics.py`): an editing-software
        name marker in the `Software` tag, and a logically inconsistent timestamp pair (modified
        before originally created) — missing EXIF alone NEVER contributes, since most legitimate
        upload pipelines (WhatsApp, browsers, screenshots) strip it entirely
- [x] All four indicator groups blended into one concern score via documented, non-validated
      weights (`app/config.py`); two thresholds map the score to
      `NO_INTEGRITY_CONCERN`/`INTEGRITY_REVIEW`/`MANIPULATION_INDICATORS`, calibrated so a single
      weak indicator alone can never reach the strongest status — only multiple corroborating
      indicators together can
- [x] Optional Layer 2 (`DigitalIntegrityModelAnalyzer`, following the exact pattern
      `ClaimEvidenceSemanticAnalyzer` established in Phase 2C) — interface + `NullModelAnalyzer`
      default only; no real pretrained model ships this phase (this project has no ML framework
      dependency beyond Pillow + numpy, and adding one was judged not practical within scope)
- [x] `INSUFFICIENT_EVIDENCE` for images below a minimum size the grid-based indicators need to
      compute a reliable per-region comparison, rather than a degenerate/unreliable score
- [x] Backend tests: 174 passing (131 unchanged + 43 new: metadata-indicator extraction, ELA/noise/
      quantization forensic-feature computation on controlled normal/recompressed/spliced fixtures,
      signal-level status classification incl. the "single weak indicator cannot reach the strongest
      status" guard, an optional-analyzer interface with a stub, service-level and API-level
      end-to-end scenarios) -- all Phase 1/2A/2B/2C tests unchanged in behavior
- [x] Frontend tests: 7 passing (updated for the five-signal report)
- [x] Verified manually end-to-end: curl scenarios for a normal photograph (`NO_INTEGRITY_CONCERN`),
      a uniformly (globally) recompressed copy of it (still not `MANIPULATION_INDICATORS` -- ordinary
      recompression alone is never flagged), a controlled spliced-patch fixture
      (`MANIPULATION_INDICATORS`, concern score 0.68), and an undersized image
      (`INSUFFICIENT_EVIDENCE`); full UI flow screenshotted showing all five signal cards together

## Phase 2E-A — Evaluation Protocol Foundation — DONE (this commit)

- [x] `backend/evaluation/` package: dataset schema (`schema.py`), deterministic fixture rendering
      (`fixtures.py`), the dataset itself (`dataset.py` -- 16 development + 10 frozen holdout
      scenarios), the freeze mechanism (`manifest.py` + committed `frozen_holdout_manifest.json`),
      the harness (`harness.py`, running the real service-layer pipeline against an isolated
      in-memory DB per case), metrics (`metrics.py`), the report builder (`report.py`), and the
      `python -m evaluation.run` CLI entrypoint
- [x] Every case explicitly tagged `DataSource.DEMO_SYNTHETIC` -- no real return-fraud dataset
      exists for this project, and nothing in this phase claims otherwise
- [x] Frozen-holdout split hash-verified: `FROZEN_HOLDOUT_MANIFEST_SHA256` in `evaluation/manifest.py`
      is computed from the actual committed manifest, re-checked on every test run
      (`tests/evaluation/test_manifest_freeze.py`), with a tamper-detection test proving the check
      is real
- [x] Leakage protections: no duplicate case_id across splits, no cross-split `prior_case_ids`/
      `source_case_id` references, no accidental byte-identical evidence across splits -- this last
      check caught two real dataset bugs (a catalog-image case and a tiny-image case each
      colliding across splits) before commit; both fixed, re-frozen, and now covered by regression
      tests (`tests/evaluation/test_dataset_split.py`)
- [x] Metrics scoped to what each signal actually claims: scenario match rate (broad, accepts
      design-documented multi-status expectations) plus binary precision/recall/false-positive-rate/
      specificity (narrow, only from unambiguous single-status expectations) per signal, with
      confusion matrices, coverage, insufficient-evidence rate, and abstention rate. Every
      zero-denominator ratio reports `"NOT_AVAILABLE"`, never a fabricated number
      (`tests/evaluation/test_metrics.py`)
- [x] An illustrative, explicitly-labeled-as-ASSUMPTION false-positive claim-value aggregation per
      signal (`claim_value_inr` on each case) -- schema support only, not a validated financial
      model (that remains Phase 2E-B)
- [x] A real, honest finding surfaced on the very first run: the demo catalog's flat-color,
      hard-edge reference images trigger `digital_evidence_integrity`'s `MANIPULATION_INDICATORS`
      100% of the time (see RISK_REGISTER.md DEI-2) -- catalog-derived cases are excluded from that
      signal's scored coverage for this reason, except one deliberate case kept in to surface the
      limitation as an observed mismatch rather than hide it
- [x] Reproducibility verified: two independent `python -m evaluation.run` invocations (separate
      temp databases) produce byte-identical JSON output aside from the timestamp
      (`tests/evaluation/test_harness_determinism.py`)
- [x] Backend tests: 224 passing (174 from Phase 1-2D, unchanged in behavior, + 50 new). 7 frontend
      tests passing (unchanged -- no frontend changes this phase, per the task brief)
- [x] Explicitly did NOT implement: risk aggregation, an Evidence Integrity Score, LOW/MEDIUM/HIGH
      tiering, the ₹ financial model, or an evaluation dashboard -- see Phase 2E-B below

## Phase 2E-B — Risk Aggregation & Evidence Integrity Score — DONE (this commit)

- [x] Risk aggregation (`backend/app/aggregation/`): confidence-weighted combination of all five
      signals → `evidence_integrity_score` (0-100, 100=strong integrity) → LOW/MEDIUM/HIGH tier →
      AUTO_APPROVE/MANUAL_REVIEW/HOLD_REQUEST_ADDITIONAL_EVIDENCE action mapping
      (`ARCHITECTURE.md` §1.2, §5.5) — a documented, deterministic weighted average, never an opaque
      or learned model; no signal implementation rewritten or duplicated
- [x] Per-signal normalization (`normalization.py`) reuses each signal's own real computed value
      where one exists (evidence_reuse/sku_consistency similarity, digital_evidence_integrity
      concern score) rather than inventing new constants; `INSUFFICIENT_EVIDENCE`/`ERROR` always
      excluded from the weighted average (confidence=0), never converted into risk
- [x] Coverage floor: tier is floored at MEDIUM whenever less than half the total signal weight
      produced usable information, regardless of how clean the available signals looked -- "we
      don't know" can never silently become an auto-approve; zero-coverage cases get a fixed
      neutral score (50), never a guessed one
- [x] Every weight and threshold recorded in `app/aggregation/config.py` with a value, a rationale,
      and whether it's an engineering assumption or development-calibrated
- [x] Development-only calibration (`evaluation/calibrate_aggregation.py`): pre-registered
      `expected_risk_tier` labels per scenario (before the aggregator existed), two candidate
      weight sets tried and printed, 14/14 labeled development cases matched by the locked
      `aggregation-v1` config -- never touching the frozen holdout during selection
- [x] Frozen-holdout evaluation, run once after locking the config: 9/9 labeled cases (100%)
      matched their expected tier, zero false-auto-approvals, zero false-high-risk cases -- reported
      as "scenario decision performance," never "fraud detection accuracy"
- [x] Merchant exposure: additive `Claim.claim_value_inr` (nullable, no fabricated placeholder);
      `potential_exposure_inr = claim_value_inr` when set, `None` otherwise -- explicitly labeled
      "potential merchant exposure," not guaranteed loss. Full expected-loss/savings model deferred
      to Phase 2F
- [x] API: `GET /api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment`, computed fresh from
      persisted signal results on every request; individual signal results remain fully visible in
      the response, never hidden behind the aggregate score; no client input can influence the score
- [x] Frontend: `RiskAssessmentView` panel (score/tier/action/exposure/key factors + an explicit
      "not a fraud determination" banner) above the five signal cards; optional claim-value input
      added to the claim-creation form
- [x] Backend tests: 290 passing (224 from Phase 1-2E-A, unchanged in behavior, + 66 new covering
      normalization, the aggregation formula/bounds/tiers/actions, conflicting-signal handling,
      missing-/insufficient-evidence handling, explanation generation, ₹ exposure, the calibration
      process, tier metrics, and low/medium/high/insufficient-evidence API scenarios). 7 frontend
      tests passing (extended for the new panel)
- [x] Explicitly did NOT implement: the ₹ expected-loss/savings financial model, production
      authentication, an evaluation dashboard, real merchant data, or any additional ML signal --
      see Phase 2F below

## Phase 2F — Merchant Economics — DONE (this commit)

- [x] Merchant-economics layer (`backend/app/economics/`): translates the Phase 2E-B risk assessment
      (tier, recommended action, `potential_exposure_inr`) into `estimated_avoidable_loss_inr`,
      `estimated_review_cost_inr`, `estimated_false_positive_cost_inr`, `expected_net_savings_inr`,
      and `roi` (or `"NOT_AVAILABLE"`) -- a deterministic, documented formula, never a learned model;
      no signal or aggregation code modified, composed additively at the service/API layer
- [x] Every parameter categorized OBSERVED / ASSUMPTION / CALCULATED (`app/economics/config.py`'s
      `ParameterCategory`); the locked `economics-v1` config's three parameter groups (manual review
      cost ₹40, false-positive cost ₹150, per-tier avoidable-loss rates 0.02/0.20/0.50) are all
      ASSUMPTION, explicitly labeled "DEMO ASSUMPTION" -- no real merchant operations-cost or
      fraud-outcome data exists for this project
- [x] The Evidence Integrity Score is explicitly NOT treated as a fraud probability anywhere in this
      layer -- `avoidable_loss_rate_by_tier` is a separately-labeled economic modeling assumption
      about a *tier's* exposure, never a customer-level fraud-probability claim (see
      `app/economics/__init__.py`)
- [x] Review cost, false-positive cost, net savings, and ROI are only nonzero when the recommended
      action actually performs a review step (`MANUAL_REVIEW`/`HOLD_REQUEST_ADDITIONAL_EVIDENCE`) --
      `AUTO_APPROVE` never fabricates a "savings" figure for a review that didn't happen; avoidable
      loss is still reported for every tier as an informational "what's at stake" figure
- [x] Edge cases handled and tested: missing claim value → all-null economics; ₹0 claim → zero
      exposure but review cost still charged (net savings can legitimately go negative); negative
      claim value rejected at intake and clamped defensively in the calculator; unusually large
      claims scale without special-casing
- [x] API: `GET .../risk-assessment` extended with an `economics` object; computed fresh from
      already-persisted signal results on every request -- no client input (query param or body) can
      influence any economics figure, including `expected_net_savings`/`risk_score`/`loss_probability`
- [x] Evaluation: the harness tracks economics per scenario using the same function the live API
      uses; a new per-split "merchant economics rollup" in `evaluation/results/latest.md` is
      illustrative only and never used to tune any risk threshold or weight (risk calibration and
      economic assumptions are kept in separate, non-importing modules -- verified by
      `test_calibration_module_never_imports_economics`)
- [x] Frontend: a "Merchant Impact" section (avoidable loss, review cost, net savings, ROI) added to
      the existing risk-assessment panel, with an explicit "demo assumptions... not measured merchant
      savings... not a guarantee of savings" notice
- [x] Backend tests: 322 passing (290 from Phase 1-2E-B, unchanged in behavior, + 32 new covering the
      calculator's formulas/edge cases/tier assumptions, LOW/MEDIUM/HIGH API economics scenarios and
      security guarantees, and the evaluation rollup). 7 frontend tests passing (extended for the new
      Merchant Impact section)
- [x] Explicitly did NOT implement: a real merchant-calibrated cost/loss-rate dataset, historical
      refund-outcome validation, segment-level (per-category/per-merchant) economics, production
      authentication, an advanced evaluation dashboard, or any additional ML signal -- see Phase 3+
      below (Phase 2G, done, was a hardening/red-team pass only, adding no new features)

## Phase 2G — Final Red-Team & Submission Hardening — DONE (this commit)

- [x] Full-repository audit for dead code, duplicate logic, debug artifacts, hard-coded results,
      secrets, and generated junk -- none found tracked; two genuine stale-text bugs found and fixed
      (`app/signals/baseline_quality.py`'s and `AnalysisResultView.tsx`'s explanation/banner text
      both still claimed other signals/the combined score "not yet implemented," false since Phase
      2D/2E-B; `evaluation/report.py`'s `LIMITATIONS_STATEMENT` had the same stale claim, removed)
- [x] Red-team test suite added (`backend/tests/redteam/`, 13 new tests) covering adversarial
      scenarios per signal (mirrored reuse image, legitimate same-claim repeat, unusual aspect
      ratios, a drastic SKU background change, flat-color/screenshot digital-integrity false
      positives -- all empirically verified against the real running code, not guessed) and the five
      named aggregator combination cases (isolated strong-weight concern, multiple independent
      concerns, mostly/entirely insufficient evidence, strong evidence plus one weak anomaly,
      multiple simultaneous ambiguous hard negatives)
- [x] Red-team finding on the aggregator (documented, NOT fixed by changing thresholds/weights per
      this phase's explicit constraint): a true zero-coverage case (every signal unavailable)
      resolves to HIGH/HOLD, not MEDIUM, because `zero_coverage_score` (50) already falls below
      `medium_tier_min_score` (55) -- the coverage floor only ever promotes a raw LOW tier to MEDIUM.
      Arguably the correct conservative outcome ("verify nothing" -> "ask for more evidence"), but
      previously undocumented; now recorded in `app/aggregation/config.py`'s `zero_coverage_score`
      comment and RISK_REGISTER.md's AGG-5 entry, with a test asserting it can never become
      AUTO_APPROVE (the one guarantee that scenario actually needs)
- [x] Economics red-team: confirmed the existing 20 `tests/economics/test_calculator.py` tests
      already cover every scenario this phase's brief asked for (LOW/MEDIUM/HIGH, missing/zero/
      negative/unusually-large claim values, review-required vs. auto-approve savings gating) --
      no new tests needed, none duplicated
- [x] Frozen-holdout integrity re-verified: manifest hash unchanged, development/holdout still
      disjoint, no duplicate rendered evidence bytes across splits, calibration code still proven
      (by test) to import neither the frozen holdout nor economics figures -- nothing in the frozen
      data was modified
- [x] Final security review: upload validation (empty/garbage/oversized/too-small/unsupported-format
      files, decompression-bomb guard), path-traversal resistance (storage paths are always built
      server-side from a generated id + allow-listed extension, client filenames are sanitized and
      never used in a path), generic error responses (no traceback/internal path ever reaches a
      client, only server logs), no PII fields collected beyond what the product needs, and
      confirmation that the risk-assessment/economics endpoints accept no client input that could
      influence their output -- all verified by reading the actual code and by existing/new tests,
      not assumed. One noted nuance: request schemas don't set `extra="forbid"`, so an unknown field
      in a POST body is silently ignored rather than rejected with a 422 -- not a security hole
      (service code builds ORM objects from named fields only, never a raw payload dict), but a minor
      API-hygiene gap worth knowing about. The known Phase 2A limitation (evidence-reuse comparison
      is system-wide, not scoped per merchant, since no authentication/multi-tenancy exists yet)
      remains unresolved and remains documented -- not silently claimed fixed
- [x] Full live browser UX walkthrough (dashboard -> create claim -> select SKU -> upload -> analyze
      -> signals -> score -> tier -> action -> merchant impact) for all three tiers -- confirmed clear
      wording, no stale text, no fraud-claim language, visible assumption disclaimers, and clear
      manual-review/hold language throughout
- [x] Three deterministic demo scenarios created and verified against the real running application
      (API smoke test AND live headless-browser run, not fabricated): LOW (score 82, AUTO_APPROVE),
      MEDIUM (score 77, MANUAL_REVIEW), HIGH (score 54, HOLD_REQUEST_ADDITIONAL_EVIDENCE) -- all
      built only from the existing demo catalog fixtures, no new binary files added. Documented in
      README.md's new "Demo" section
- [x] Final evaluation re-run: development 14/14 and frozen-holdout 9/9 labeled scenario-tier
      matches (both 100%, unchanged from Phase 2E-B/2F), zero false-auto-approvals, zero
      false-high-risk cases in either split, manifest reported INTACT
- [x] Backend tests: 335 passing (322 from Phase 1-2F, unchanged in behavior, + 13 new red-team
      tests). 7 frontend tests passing, `tsc` clean, `vite build` succeeds. One end-to-end
      analysis request (upload + all five signals + risk-assessment) measured at ~65ms locally --
      no performance bottleneck for a demo, nothing optimized (nothing needed it)
- [x] Documentation consistency pass across all six docs -- no remaining stale claims that
      aggregation, economics, any signal, or the frozen holdout is missing, and no claim that Phase
      2F is incomplete

## Phase 3+ (future work, beyond this submission) — NOT STARTED

- [ ] Merchant-calibrated economic parameters: replace `economics-v1`'s DEMO ASSUMPTION values
      (manual review cost, false-positive cost, per-tier avoidable-loss rates) with real merchant
      operations data once available -- no such data exists for this project yet
- [ ] Historical refund-outcome validation: connect `expected_net_savings_inr`/`roi` projections to
      actual reviewer decisions and real refund outcomes once a label store exists (see the
      `decisions` table design in `ARCHITECTURE.md` §8) -- today's figures are unvalidated estimates
- [ ] Segment-level economics: today's `avoidable_loss_rate_by_tier` is one flat rate per tier,
      system-wide; a real deployment would likely need per-category or per-merchant rates
- [ ] A final evaluation/reporting layer aggregating signal-level (Phase 2E-A), tier-level
      (Phase 2E-B), and economics-level (Phase 2F) results into one merchant-facing report, plus a
      rollup dashboard view (`ARCHITECTURE.md` §7's "exposure/impact widget")
- [ ] Expand the evaluation dataset (still just 26 hand-authored scenarios) with more cases once
      real usage patterns or additional hard negatives are identified — always adding to
      `DEVELOPMENT_CASES` first; any addition to `FROZEN_HOLDOUT_CASES` requires the deliberate
      re-freeze procedure in `evaluation/manifest.py`, not a routine edit
- [ ] Re-calibrate aggregation weights/thresholds if the evaluation dataset grows meaningfully --
      today's 14/16 labeled development cases and 9/10 labeled holdout cases are a small-sample
      sanity check, not a statistically powered fit
- [ ] Digital-evidence-integrity signal upgrade: a real Layer 2 model implementing
      `DigitalIntegrityModelAnalyzer` (see `app/signals/digital_evidence_integrity.py`) — the
      interface exists and is tested; no real pretrained detector is wired up yet. Also: evaluate
      against a real manipulated-evidence dataset (none exists for this project yet), and
      re-calibrate the ELA/noise-consistency thresholds beyond this project's own small fixture set
- [ ] SKU-signal upgrade: embedding similarity (CLIP/SigLIP-class model) layered on top of (not
      replacing) the classical descriptor baseline, plus VLM-assist for the ambiguous score band
      (`ARCHITECTURE.md` §5.3) -- deferred to keep dependency footprint light (see
      `app/imaging/product_features.py`'s docstring and RISK_REGISTER.md ENG-1)
- [ ] Claim/evidence-signal Layer 2: a real semantic analyzer implementing
      `ClaimEvidenceSemanticAnalyzer` (see `app/signals/claim_evidence_consistency.py`) — the
      interface and interpretation logic exist and are tested; no model is wired up yet
- [ ] SKU-signal and reuse-signal robustness evaluation: current tests cover
      crop/brightness/recompression tolerance and rotation *non*-tolerance on synthetic fixtures
      only; real product photography (varied real backgrounds, real camera angles, real lighting)
      is untested for both signals
- [ ] Multi-reference-image support: the schema (`ProductReferenceImage`) already supports multiple
      images per SKU; only the selection policy (`_lookup_catalog` picks the earliest) is
      single-image. A real policy (best-of-N similarity, or an ensemble) is future work
- [ ] Richer claim-consistency taxonomy: today's 7 categories and fixed keyword lists are a
      documented starting point, not an exhaustive real-world taxonomy; multi-language support,
      broader keyword coverage, and multi-image reasoning (today's signal looks at one evidence
      image at a time) are all future work
- [ ] Human reviewer labels: the `decisions`/label-store design from `ARCHITECTURE.md` is still not
      implemented; every signal's thresholds remain engineering baselines until real reviewer
      outcomes exist to calibrate against
- [ ] False-positive analysis across all signals: systematically check known failure modes (see
      `RISK_REGISTER.md`) once a wider evidence corpus exists, rather than relying on the qualitative
      reasoning used to pick today's thresholds
- [ ] Postgres migration path exercised (still only runs against SQLite)
- [ ] Alembic migrations (still uses `create_all` at startup, fine for a schema that hasn't shipped
      yet, not fine once real data needs to survive a schema change -- three schema changes have
      gone in this way so far: `Evidence.perceptual_hash`, `AnalysisResult.signal_status` type,
      `Claim.product_sku` + the two catalog tables; Phase 2C added no schema changes)

## Explicitly out of scope until further notice

- Any form of automated denial (`ARCHITECTURE.md` §0, §1.2 — permanent, not just Phase 1/2)
- Cross-merchant reuse detection *design* (today's reuse signal already compares across all claims
  system-wide, since there's no merchant/tenant scoping yet -- see limitations below; a real
  cross-*merchant* consortium design with its own privacy review is still deferred), video evidence,
  active learning, merchant-configurable thresholds (`ARCHITECTURE.md` §3, §18C)
- Authentication/multi-tenant merchant accounts (Phase 1/2A/2B/2C has a single implicit demo tenant
  — no merchant_id scoping exists yet; this must land before any real multi-merchant data is stored)
- Production-scale catalog infrastructure (real merchant catalog ingestion, image CDN, catalog
  admin UI) — explicitly out of scope per the Phase 2B task brief
- Any production VLM/LLM infrastructure (real API integration, credentials, model hosting) for the
  claim/evidence-consistency signal — explicitly out of scope per the Phase 2C task brief; only the
  interface and a no-op default are shipped
- Any production pretrained manipulation/AI-image-detection model, paid API, or heavy model download
  for the digital-evidence-integrity signal — explicitly out of scope per the Phase 2D task brief;
  only the classical forensic/metadata baseline and an unused optional-model interface are shipped
- Any learned/opaque aggregation model, or tuning aggregation weights/thresholds on the frozen
  holdout — explicitly out of scope per the Phase 2E-B task brief; `aggregation-v1` is a documented
  weighted average, calibrated on development scenarios only
- Any learned/opaque economics model, or deriving a "fraud_probability" from the Evidence Integrity
  Score — explicitly out of scope per the Phase 2F task brief; `economics-v1` is a documented,
  deterministic formula over explicitly-labeled DEMO ASSUMPTION parameters
- A real merchant-calibrated cost/loss-rate dataset, historical refund-outcome validation, an
  advanced evaluation/analytics dashboard, and any additional ML signal — explicitly deferred to
  Phase 3+ (Phase 2G, done, was a hardening/red-team pass only, adding no new features)

## Known limitations (see PROJECT_STATE.md for full detail)

- No authentication or multi-tenancy — anyone who can reach the API can see all claims, and the
  reuse signal compares evidence across ALL claims/tenants indiscriminately as a result
- No rate limiting on uploads
- SQLite, not Postgres; `create_all`, not Alembic migrations
- All five signals feed a risk aggregator (`aggregation-v1`) that produces a score, tier, and
  recommended action -- but this is still an evidence-risk assessment, never a fraud assessment,
  and its weights/thresholds are engineering-baseline-plus-qualitative-development-calibration, not
  a statistically fit model (only 14 development + 9 frozen-holdout labeled scenarios exist)
- Digital-evidence-integrity signal is a classical forensic/metadata baseline, not a generic
  AI-image classifier: it cannot detect AI-generated images that were never independently
  compressed/composited (a single, clean, whole-image AI generation has no local splice seam for
  ELA/noise-consistency to find), is prone to false positives on flat-color/hard-edge synthetic
  images (screenshots, simple graphics) that lack natural photographic noise, and its thresholds are
  an engineering baseline from this project's own small fixture set only (see RISK_REGISTER.md,
  DEI-1 through DEI-8)
- Reuse signal is pHash-only: robust to resize/recompression, NOT robust to crop, rotation, heavy
  filters, or watermark overlays (see RISK_REGISTER.md, REUSE-1/REUSE-2)
- SKU-consistency signal is a classical color/shape descriptor, not a learned embedding: robust (on
  its own 5-fixture test set) to minor crop/brightness/recompression, NOT robust to full-frame
  rotation, cluttered/non-uniform backgrounds, or discriminating two visually-similar-but-different
  products (see RISK_REGISTER.md, SKU-1 through SKU-8)
- Claim/evidence-consistency signal's deterministic layer cannot verify semantic content (visible
  damage, missing parts, empty packaging) from pixels at all -- it honestly returns `CLAIM_REVIEW`
  rather than guessing, for every category except WRONG_PRODUCT/INCORRECT_ITEM (which defer to SKU
  consistency). No semantic model is wired up in this phase (see RISK_REGISTER.md, CEC-1 through
  CEC-8)
- The demo catalog is 5 generated, non-photographic, non-branded placeholder images — nothing about
  its similarity behavior should be assumed to generalize to real product photography
- Reuse and SKU-consistency thresholds are engineering baselines (see `app/config.py`), not
  validated against any real fraud-outcome data or real product photography — no such dataset exists
  for this project
- The claim taxonomy's keyword matching (MISSING_PART, EMPTY_PACKAGE) is a fixed English keyword
  list, not general free-text understanding — claims phrased differently fall back to the coarse
  category mapping
- No pagination on `GET /api/claims` (fine at demo volume, not at real volume)
- The evaluation dataset (`backend/evaluation/`) is 26 hand-authored, demo/synthetic scenarios --
  enough to sanity-check each signal's and the aggregator's designed behavior, not a statistically
  powered benchmark and not real-world fraud ground truth (no such dataset exists for this project)
- Risk-aggregation weights encode a known signal correlation between `sku_consistency` and
  `claim_evidence_consistency` (the latter derives its result from the former for WRONG_PRODUCT/
  INCORRECT_ITEM claims) via a deliberately capped weight, not a statistical decorrelation --
  documented in `app/aggregation/config.py` and RISK_REGISTER.md
- The merchant-economics layer (`economics-v1`, Phase 2F) is a decision-support estimate, not a
  guarantee of savings: every parameter (manual review cost, false-positive cost, per-tier
  avoidable-loss rates) is an explicitly-labeled DEMO ASSUMPTION, not measured from real merchant
  operations data or real fraud outcomes, neither of which exists for this project -- see
  RISK_REGISTER.md's economics entries
