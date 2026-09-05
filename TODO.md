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

## Phase 2 — Strong MVP — NOT STARTED

- [ ] Signal 2 (Evidence Reuse): perceptual hash (pHash) first, then embedding similarity + pgvector
- [ ] Signal 3 (Product/SKU Consistency): small product catalog + embedding similarity, VLM-assist
      for ambiguous cases
- [ ] Signal 4 (Claim/Evidence Consistency): rule/keyword baseline, then VLM-assisted structured
      damage-taxonomy classification
- [ ] Signal 1 upgrade: add a pretrained AI-manipulation detector as one additional input (still
      never authoritative alone)
- [ ] Risk aggregation: confidence-weighted combination of all four signals → Evidence Integrity
      Score + LOW/MEDIUM/HIGH tier → AUTO APPROVE / MANUAL REVIEW / HOLD action mapping
      (`ARCHITECTURE.md` §1.2, §5.5) — not implemented at all yet; Phase 1 has no aggregator because
      it would be aggregating a single signal, which isn't a real aggregation
- [ ] Financial model: ₹ exposure + expected loss/savings formulas (`ARCHITECTURE.md` §12)
- [ ] Synthetic dataset + frozen held-out split (`IMPLEMENTATION_PLAN.md` Step 2) — still does not
      exist; needed before Signals 2-4 can be meaningfully tuned or evaluated
- [ ] Evaluation harness: per-signal precision/recall/false-positive-rate on the held-out set,
      scenario test suite, all provenance-labeled per `ARCHITECTURE.md` §11
- [ ] Decision capture wired to a real label store for future calibration
- [ ] pgvector-backed vector search (Phase 1 has no vector search at all — not needed with one signal)
- [ ] Postgres migration path exercised (Phase 1 only runs against SQLite)
- [ ] Alembic migrations (Phase 1 uses `create_all` at startup, fine for a schema that hasn't
      shipped yet, not fine once real data needs to survive a schema change)

## Explicitly out of scope until further notice

- Any form of automated denial (`ARCHITECTURE.md` §0, §1.2 — permanent, not just Phase 1/2)
- Cross-merchant reuse detection, video evidence, active learning, merchant-configurable thresholds
  (`ARCHITECTURE.md` §3, §18C)
- Authentication/multi-tenant merchant accounts (Phase 1 has a single implicit demo tenant — no
  merchant_id scoping exists yet; this must land before any real multi-merchant data is stored)

## Known Phase 1 limitations (see PROJECT_STATE.md for full detail)

- No authentication or multi-tenancy — anyone who can reach the API can see all claims
- No rate limiting on uploads
- SQLite, not Postgres; `create_all`, not Alembic migrations
- Single baseline signal only — the "risk result" is a quality check, not a fraud assessment
- No pagination on `GET /api/claims` (fine at demo volume, not at real volume)
