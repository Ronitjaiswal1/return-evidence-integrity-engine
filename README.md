# Return Evidence Integrity Engine

A defensive merchant risk system for evaluating return/refund evidence. See `ARCHITECTURE.md` for
the full design, `PROJECT_STATE.md` for the current build status, `IMPLEMENTATION_PLAN.md` for the
phased build order, and `RISK_REGISTER.md` for tracked risks.

**Current status: Phase 2C.** Four real signals are implemented end-to-end — a baseline
evidence-quality check (sharpness + resolution), an evidence-reuse (recycling) check
(perceptual-hash similarity against previously submitted evidence), a product/SKU consistency
check (visual similarity against a small demo product catalog), and a claim/evidence consistency
check (does the evidence support the stated return reason). Risk aggregation, the LOW/MEDIUM/HIGH
tier, and the ₹ financial model described in `ARCHITECTURE.md` are **not yet built**, and
AI-manipulation detection (Signal 1) remains unimplemented. Nothing in this codebase claims to
detect fraud yet — see `TODO.md` for exactly what remains.

## What works right now

Merchant → create/select a return claim (optionally tagging it with a claim reason and a
demo-catalog product SKU) → upload an evidence photo → backend validates and preprocesses it → runs
all four implemented signals (evidence quality, evidence reuse, SKU consistency, claim/evidence
consistency) → frontend displays all four structured results independently. This is a real, working
vertical slice, not a mock.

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

## Repository layout

```
backend/    FastAPI application (Phase 2C API + 4 signals + demo catalog + tests)
frontend/   React + Vite dashboard (Phase 2C UI + tests)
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

Backend (131 tests: unit + API):

```bash
cd backend
source .venv/bin/activate
pytest
```

Frontend (7 tests: component + upload/analyze flow):

```bash
cd frontend
npm test
```

## What this build deliberately does NOT do

- It does not detect AI-generated or manipulated images (Signal 1 — not implemented).
- It does not compute an Evidence Integrity Score, a risk tier, or a ₹ exposure estimate — there is
  no aggregator yet; each signal is reported independently.
- It does not make or recommend an approve/deny decision.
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

All of the above are later-phase work per `ARCHITECTURE.md` and `IMPLEMENTATION_PLAN.md`. The four
signals that exist (`baseline_evidence_quality`, `evidence_reuse`, `sku_consistency`,
`claim_evidence_consistency`) each answer one narrow, literally-true question about the evidence —
never "is this claim fraudulent" — and say so explicitly in every result they return.
