# Return Evidence Integrity Engine

A defensive merchant risk system for evaluating return/refund evidence. See `ARCHITECTURE.md` for
the full design, `PROJECT_STATE.md` for the current build status, `IMPLEMENTATION_PLAN.md` for the
phased build order, and `RISK_REGISTER.md` for tracked risks.

**Current status: Phase 2A.** Two real signals are implemented end-to-end — a baseline
evidence-quality check (sharpness + resolution) and an evidence-reuse (recycling) check
(perceptual-hash similarity against previously submitted evidence). The full four-signal Evidence
Integrity Score (manipulation, reuse, SKU consistency, claim/evidence consistency) plus risk
tiering and the ₹ financial model described in `ARCHITECTURE.md` are **not yet built**. Nothing in
this codebase claims to detect fraud yet — see `TODO.md` for exactly what remains.

## What works right now

Merchant → create/select a return claim → upload an evidence photo → backend validates and
preprocesses it → runs both implemented signals (evidence quality, evidence reuse) → frontend
displays both structured results. This is a real, working vertical slice, not a mock.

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

## Repository layout

```
backend/    FastAPI application (Phase 2A API + 2 signals + tests)
frontend/   React + Vite dashboard (Phase 2A UI + tests)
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
file (`backend/data/app.db`) and stores uploaded evidence under `backend/data/evidence/` — both are
created automatically and git-ignored. See `backend/.env.example` for configurable settings
(all optional; sane defaults are built in).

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

Backend (62 tests: unit + API):

```bash
cd backend
source .venv/bin/activate
pytest
```

Frontend (6 tests: component + upload/analyze flow):

```bash
cd frontend
npm test
```

## What this build deliberately does NOT do

- It does not detect AI-generated or manipulated images (Signal 1 — not implemented).
- It does not check evidence against the purchased SKU (Signal 3 — not implemented).
- It does not check evidence against the claimed damage description (Signal 4 — not implemented).
- It does not compute an Evidence Integrity Score, a risk tier, or a ₹ exposure estimate — there is
  no aggregator yet; each signal is reported independently.
- It does not make or recommend an approve/deny decision.
- Its evidence-reuse signal does not use embeddings or a vector database (pHash baseline only), and
  is not robust to cropping, rotation, or heavy filters — only resize and recompression are covered.

All of the above are later-phase work per `ARCHITECTURE.md` and `IMPLEMENTATION_PLAN.md`. The two
signals that exist (`baseline_evidence_quality`, `evidence_reuse`) each answer one narrow,
literally-true question about the evidence — never "is this claim fraudulent" — and say so
explicitly in every result they return.
