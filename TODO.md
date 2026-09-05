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

## Phase 2B — Strong MVP (remaining) — NOT STARTED

- [ ] Signal 2 upgrade: embedding similarity (CLIP/SigLIP-class) + pgvector (or in-memory cosine
      fallback), layered on top of the pHash baseline rather than replacing it
- [ ] Signal 3 (Product/SKU Consistency): small product catalog + embedding similarity, VLM-assist
      for ambiguous cases
- [ ] Signal 4 (Claim/Evidence Consistency): rule/keyword baseline, then VLM-assisted structured
      damage-taxonomy classification
- [ ] Signal 1 upgrade: add a pretrained AI-manipulation detector as one additional input (still
      never authoritative alone)
- [ ] Reuse-signal robustness evaluation: test the pHash baseline against a wider range of
      transformations (crop, rotation, watermark/logo overlay, color-filter apps) than this phase's
      test fixtures cover -- current tests only exercise resize and JPEG recompression
- [ ] Reuse-signal false-positive analysis: systematically check the "legitimate repeated product
      photos" failure mode (see `RISK_REGISTER.md`) once a wider evidence corpus exists, rather than
      relying on the qualitative reasoning used to pick today's thresholds
- [ ] Risk aggregation: confidence-weighted combination of all four signals → Evidence Integrity
      Score + LOW/MEDIUM/HIGH tier → AUTO APPROVE / MANUAL REVIEW / HOLD action mapping
      (`ARCHITECTURE.md` §1.2, §5.5) — still not implemented; two signals now exist but combining
      them into one score is explicitly out of scope for Phase 2A
- [ ] Financial model: ₹ exposure + expected loss/savings formulas (`ARCHITECTURE.md` §12)
- [ ] Synthetic dataset + frozen held-out split (`IMPLEMENTATION_PLAN.md` Step 2) — still does not
      exist; needed before any signal's thresholds can be meaningfully tuned or evaluated
- [ ] Evaluation harness: per-signal precision/recall/false-positive-rate on the held-out set,
      scenario test suite, all provenance-labeled per `ARCHITECTURE.md` §11
- [ ] Decision capture wired to a real label store for future calibration
- [ ] Postgres migration path exercised (still only runs against SQLite)
- [ ] Alembic migrations (still uses `create_all` at startup, fine for a schema that hasn't shipped
      yet, not fine once real data needs to survive a schema change -- now two schema changes
      (`Evidence.perceptual_hash`, `AnalysisResult.signal_status` type) have gone in this way)

## Explicitly out of scope until further notice

- Any form of automated denial (`ARCHITECTURE.md` §0, §1.2 — permanent, not just Phase 1/2)
- Cross-merchant reuse detection *design* (today's reuse signal already compares across all claims
  system-wide, since there's no merchant/tenant scoping yet -- see limitations below; a real
  cross-*merchant* consortium design with its own privacy review is still deferred), video evidence,
  active learning, merchant-configurable thresholds (`ARCHITECTURE.md` §3, §18C)
- Authentication/multi-tenant merchant accounts (Phase 1/2A has a single implicit demo tenant — no
  merchant_id scoping exists yet; this must land before any real multi-merchant data is stored)

## Known limitations (see PROJECT_STATE.md for full detail)

- No authentication or multi-tenancy — anyone who can reach the API can see all claims, and the
  reuse signal compares evidence across ALL claims/tenants indiscriminately as a result
- No rate limiting on uploads
- SQLite, not Postgres; `create_all`, not Alembic migrations
- Only two signals exist (quality, reuse) — the "risk result" is not a fraud assessment; there is no
  aggregate score, tier, or recommended action yet
- Reuse signal is pHash-only: robust to resize/recompression, NOT robust to crop, rotation, heavy
  filters, or watermark overlays (see RISK_REGISTER.md, REUSE-1/REUSE-2)
- Reuse thresholds are an engineering baseline (see `app/config.py`), not validated against any real
  fraud-outcome data — no such dataset exists for this project
- No pagination on `GET /api/claims` (fine at demo volume, not at real volume)
