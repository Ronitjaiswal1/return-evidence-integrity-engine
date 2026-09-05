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

## Phase 2C (proposed next) — Claim/Evidence Consistency Signal — NOT STARTED

- [ ] Signal 4 (Claim/Evidence Consistency): rule/keyword baseline mapping claim reason category to
      an expected visual signature, then VLM-assisted structured damage-taxonomy classification for
      ambiguous cases (`ARCHITECTURE.md` §5.4) — this is the last of the four named signals
- [ ] SKU-signal upgrade: embedding similarity (CLIP/SigLIP-class model) layered on top of (not
      replacing) the classical descriptor baseline, plus VLM-assist for the ambiguous score band
      (`ARCHITECTURE.md` §5.3) -- deferred from 2B specifically to keep this phase's dependency
      footprint light (see `app/imaging/product_features.py`'s docstring and RISK_REGISTER.md ENG-1)
- [ ] SKU-signal robustness evaluation: this phase's tests cover crop/brightness/recompression
      tolerance and rotation *non*-tolerance on 5 synthetic fixtures only; real product photography
      (varied real backgrounds, real camera angles, real lighting) is untested
- [ ] Multi-reference-image support: the schema (`ProductReferenceImage`) already supports multiple
      images per SKU; only the selection policy (`_lookup_catalog` picks the earliest) is
      single-image. A real policy (best-of-N similarity, or an ensemble) is future work
- [ ] Reuse-signal upgrade: embedding similarity (CLIP/SigLIP-class) + pgvector (or in-memory cosine
      fallback), layered on top of the pHash baseline rather than replacing it
- [ ] Reuse-signal robustness evaluation: test the pHash baseline against a wider range of
      transformations (crop, rotation, watermark/logo overlay, color-filter apps) than this phase's
      test fixtures cover -- current tests only exercise resize and JPEG recompression
- [ ] Signal 1 upgrade: add a pretrained AI-manipulation detector as one additional input (still
      never authoritative alone)
- [ ] False-positive analysis across all signals: systematically check known failure modes (see
      `RISK_REGISTER.md`) once a wider evidence corpus exists, rather than relying on the qualitative
      reasoning used to pick today's thresholds
- [ ] Risk aggregation: confidence-weighted combination of all four signals → Evidence Integrity
      Score + LOW/MEDIUM/HIGH tier → AUTO APPROVE / MANUAL REVIEW / HOLD action mapping
      (`ARCHITECTURE.md` §1.2, §5.5) — still not implemented; three signals now exist but combining
      them into one score stays out of scope until Signal 4 exists too
- [ ] Financial model: ₹ exposure + expected loss/savings formulas (`ARCHITECTURE.md` §12)
- [ ] Synthetic dataset + frozen held-out split (`IMPLEMENTATION_PLAN.md` Step 2) — still does not
      exist; needed before any signal's thresholds can be meaningfully tuned or evaluated
- [ ] Evaluation harness: per-signal precision/recall/false-positive-rate on the held-out set,
      scenario test suite, all provenance-labeled per `ARCHITECTURE.md` §11
- [ ] Decision capture wired to a real label store for future calibration
- [ ] Postgres migration path exercised (still only runs against SQLite)
- [ ] Alembic migrations (still uses `create_all` at startup, fine for a schema that hasn't shipped
      yet, not fine once real data needs to survive a schema change -- now three schema changes
      (`Evidence.perceptual_hash`, `AnalysisResult.signal_status` type, `Claim.product_sku` +
      the two new catalog tables) have gone in this way)

## Explicitly out of scope until further notice

- Any form of automated denial (`ARCHITECTURE.md` §0, §1.2 — permanent, not just Phase 1/2)
- Cross-merchant reuse detection *design* (today's reuse signal already compares across all claims
  system-wide, since there's no merchant/tenant scoping yet -- see limitations below; a real
  cross-*merchant* consortium design with its own privacy review is still deferred), video evidence,
  active learning, merchant-configurable thresholds (`ARCHITECTURE.md` §3, §18C)
- Authentication/multi-tenant merchant accounts (Phase 1/2A/2B has a single implicit demo tenant —
  no merchant_id scoping exists yet; this must land before any real multi-merchant data is stored)
- Production-scale catalog infrastructure (real merchant catalog ingestion, image CDN, catalog
  admin UI) — explicitly out of scope per the Phase 2B task brief

## Known limitations (see PROJECT_STATE.md for full detail)

- No authentication or multi-tenancy — anyone who can reach the API can see all claims, and the
  reuse signal compares evidence across ALL claims/tenants indiscriminately as a result
- No rate limiting on uploads
- SQLite, not Postgres; `create_all`, not Alembic migrations
- Only three signals exist (quality, reuse, SKU consistency) — the "risk result" is not a fraud
  assessment; there is no aggregate score, tier, or recommended action yet
- Reuse signal is pHash-only: robust to resize/recompression, NOT robust to crop, rotation, heavy
  filters, or watermark overlays (see RISK_REGISTER.md, REUSE-1/REUSE-2)
- SKU-consistency signal is a classical color/shape descriptor, not a learned embedding: robust (on
  its own 5-fixture test set) to minor crop/brightness/recompression, NOT robust to full-frame
  rotation, cluttered/non-uniform backgrounds, or discriminating two visually-similar-but-different
  products (see RISK_REGISTER.md, SKU-1 through SKU-8)
- The demo catalog is 5 generated, non-photographic, non-branded placeholder images — nothing about
  its similarity behavior should be assumed to generalize to real product photography
- Reuse and SKU-consistency thresholds are engineering baselines (see `app/config.py`), not
  validated against any real fraud-outcome data or real product photography — no such dataset exists
  for this project
- No pagination on `GET /api/claims` (fine at demo volume, not at real volume)
