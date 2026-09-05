# Return Evidence Integrity Engine

A defensive merchant risk system for evaluating return/refund evidence. See `ARCHITECTURE.md` for
the full design, `PROJECT_STATE.md` for the current build status, `IMPLEMENTATION_PLAN.md` for the
phased build order, and `RISK_REGISTER.md` for tracked risks.

**Current status: Phase 1 (Minimum MVP).** One real signal is implemented end-to-end — a baseline
evidence-quality check (sharpness + resolution, computed from actual pixel data). The full
four-signal Evidence Integrity Score (manipulation, reuse, SKU consistency, claim/evidence
consistency) described in `ARCHITECTURE.md` is **not yet built**. Nothing in this codebase claims
to detect fraud yet — see `TODO.md` for exactly what remains.

## What works right now

Merchant → create/select a return claim → upload an evidence photo → backend validates and
preprocesses it → runs one real baseline evidence-quality signal → frontend displays the
structured result. This is a real, working vertical slice, not a mock.

## Repository layout

```
backend/    FastAPI application (Phase 1 API + baseline signal + tests)
frontend/   React + Vite dashboard (Phase 1 UI + tests)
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
store. Phase 1 uses SQLite through the same SQLAlchemy layer so the project runs with zero external
setup; switching `DATABASE_URL` to a Postgres DSN later requires no application code changes. This
is documented as a deliberate Phase 1 implementation choice in `PROJECT_STATE.md`.

## Running the frontend

Requires Node.js 18+.

```bash
cd frontend
npm install
npm run dev
```

Opens at `http://localhost:5173` and talks to the backend at `http://localhost:8000` by default
(override via `frontend/.env`, see `frontend/.env.example`). Start the backend first.

Note on frontend framework: `ARCHITECTURE.md` names Next.js. Phase 1 uses Vite + React instead —
this is a pure client-rendered SPA calling a separate API, so Next.js's server-rendering/routing
features aren't needed yet, and Vite keeps local setup and test tooling simpler. Documented as a
Phase 1 implementation choice, not an architecture change; revisit if/when server-side rendering or
file-based routing actually becomes useful.

## Running tests

Backend (40 tests: unit + API):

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

## What this MVP deliberately does NOT do

- It does not detect AI-generated or manipulated images.
- It does not detect reused/recycled evidence across claims.
- It does not check evidence against the purchased SKU.
- It does not check evidence against the claimed damage description.
- It does not compute an Evidence Integrity Score, a risk tier, or a ₹ exposure estimate.
- It does not make or recommend an approve/deny decision.

All of the above are Phase 2+ per `ARCHITECTURE.md` and `IMPLEMENTATION_PLAN.md`. The one signal
that exists (`baseline_evidence_quality`) only answers "is this photo sharp and high-resolution
enough to be usable evidence at all" — and says so explicitly in every result it returns.
