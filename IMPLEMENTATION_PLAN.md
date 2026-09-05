# IMPLEMENTATION_PLAN.md — Return Evidence Integrity Engine

**Status:** Planning only — no code exists yet, and none is written by this document. This is the ordered task list to execute once implementation is authorized.

Each step lists: what it produces, why it's positioned here (dependency reasoning), and the gate that must be true before moving to the next step. Steps are ordered so that **no signal is tuned before the dataset and split it depends on are frozen**, and so that **the aggregator and evaluation harness exist before any metric is quoted to anyone**.

---

## Step 0 — Repository scaffolding & tooling

**Produces:** `backend/`, `frontend/`, `data/`, `infra/`, `docs/` directories; `.gitignore`; `LICENSE`; `README.md`; Python dependency manifest (`pyproject.toml` or `requirements.txt`) pinned and lock-filed; Node `package.json` + lockfile (once frontend work starts, not necessarily now); `.env.example` documenting required secrets without values.

**Why first:** every later step assumes these exist; retrofitting a `.gitignore` after secrets have been committed is a real, not hypothetical, risk.

**Gate to proceed:** `pip install` / `npm install` reproduce a clean environment from the committed lockfiles alone.

---

## Step 1 — Data contracts (schemas before code that depends on them)

**Produces:**
- `SignalResult` schema (score, confidence, flags, status, raw_signals) as an actual typed definition (e.g. Pydantic model), matching `ARCHITECTURE.md` §4.
- Database schema/migrations for the entities in `ARCHITECTURE.md` §8, including `merchant_id` scoping on every table from the first migration (not retrofitted).
- API request/response schemas for the endpoints in `ARCHITECTURE.md` §9.

**Why here:** every signal, the aggregator, the API, and the eval harness all read/write these shapes. Writing them once, up front, avoids four inconsistent ad-hoc versions appearing across four signal modules built by different people under time pressure.

**Gate to proceed:** schemas reviewed against the architecture doc for consistency (field names, units — e.g. ₹ fields explicitly suffixed `_inr`); migrations apply cleanly to an empty Postgres instance.

---

## Step 2 — Synthetic dataset + frozen held-out split

**Produces:**
- A small product catalog (canonical images + category/color metadata) to anchor Signal 3.
- A synthetic evidence corpus built from real catalog photos: undamaged originals, edited/inpainted "damage," fully AI-generated images, deliberately reused images across synthetic claims, deliberately mismatched SKU/claim pairs — each labeled with the *construction* ground truth (how it was made), not a claim about real-world fraud.
- A documented, versioned train/dev/**held-out** split, frozen before Step 3 begins.
- A manifest recording exactly how each item was generated (so provenance is auditable later).

**Why here, before any signal code:** this is the step most likely to be shortcut under hackathon time pressure, and doing so is exactly how test-set leakage and fabricated metrics happen. Building and freezing the split *before* any signal exists removes the temptation (and the possibility) of tuning against it later, because there is nothing yet to tune.

**Gate to proceed:** the held-out split file is committed and treated as read-only from this point forward — no script in Steps 3–9 is allowed to write to it, and any change to it requires an explicit, reviewed decision, not a routine edit.

---

## Step 3 — Signal 1: AI/Digital Manipulation

**Produces:** ELA + metadata-consistency checks (Minimum MVP); optional pretrained-detector integration as an additional input (Strong MVP) — never the sole basis for the score.

**Why here:** lowest external-dependency signal (no catalog, no historical-claim data needed beyond the image itself), and the one public-benchmark sanity check (GenImage-style, generic AI-image data) is scoped to validating *this component alone* — done in isolation before it's wired into the pipeline, so its limitations are understood going in.

**Gate to proceed:** the signal returns `indeterminate` (not a false "clean") when its inputs are ambiguous or a sub-check fails; this is unit-tested explicitly, not just implemented and assumed correct.

---

## Step 4 — Signal 2: Evidence Reuse

**Produces:** perceptual hashing (pHash/dHash) first; embedding similarity + pgvector (or in-memory cosine fallback) second.

**Why here:** depends on the synthetic corpus's deliberately-reused image pairs from Step 2 to have anything meaningful to test against.

**Gate to proceed:** hash-only path works standalone (Minimum MVP requirement) before the embedding path is added on top of it.

---

## Step 5 — Signal 3: Product/SKU Consistency

**Produces:** embedding similarity against the Step 2 product catalog; VLM-assisted attribute extraction only in the ambiguous score band.

**Why here:** depends on the catalog and the mismatched-SKU pairs from Step 2.

**Gate to proceed:** works with the catalog-embedding path alone (no VLM key present) before the VLM-assist path is layered on — the fallback must be built, not just documented.

---

## Step 6 — Signal 4: Claim/Evidence Consistency

**Produces:** rule/keyword baseline mapping claim category → expected visual signature; VLM-assisted structured damage-taxonomy classification layered on top.

**Why last of the four:** the hardest signal to get right (requires the most semantic judgment), and benefits from the team's VLM-integration pattern already existing from Step 5.

**Gate to proceed:** returns `not_applicable` (not a guessed "consistent") for claim categories with no visual signature (e.g. "doesn't power on") — unit-tested explicitly.

---

## Step 7 — Risk Aggregation + Tiering

**Produces:** confidence-weighted rule-based aggregator producing `evidence_integrity_score` and `tier ∈ {LOW, MEDIUM, HIGH}`, with documented, human-readable weights; the LOW→AUTO APPROVE / MEDIUM→MANUAL REVIEW / HIGH→HOLD mapping.

**Why here:** needs all four signals emitting real (not placeholder) results to be meaningfully tuned, even at the "documented constants" level.

**Gate to proceed:** an aggregation error hard-routes to MEDIUM, verified by a test that deliberately breaks a signal and checks the outcome — not just asserted in prose.

---

## Step 8 — Explanation Generator

**Produces:** template-based explanation object citing the specific flags/evidence that drove the score (e.g., "reused in claim #4821," "claimed damage: cracked; no crack visible").

**Why here:** needs real signal flags to template against; building it earlier would mean building against placeholder data and re-doing it.

**Gate to proceed:** every flag type produced by any signal has a corresponding template — no flag silently produces an empty explanation.

---

## Step 9 — Financial Model (₹ exposure + expected loss/savings)

**Produces:** the deterministic formulas from `ARCHITECTURE.md` §12, wired to real claim values and tiers.

**Why here:** depends on the tier from Step 7 to select `P(fraud | tier)`.

**Gate to proceed:** every ₹ figure the API/UI can render is accompanied by the assumption it rests on (visible, not buried) — checked in the API response schema, not just the frontend.

---

## Step 10 — API wiring

**Produces:** the FastAPI routes in `ARCHITECTURE.md` §9, wiring ingestion → four signals → aggregation → explanation → financial model → decision capture end-to-end.

**Gate to proceed:** a full claim can be created, evidence uploaded, and a report fetched, purely through the API, with no manual pipeline invocation required — this is the point at which "the pipeline exists" becomes true rather than "the pieces exist."

---

## Step 11 — Evaluation harness run

**Produces:** the first real evaluation report — per-signal precision/recall/false-positive-rate on the **held-out** split from Step 2 (untouched until now), plus the scenario test suite's pass/fail against author-intended tiers. Every number labeled by its data-provenance row from `ARCHITECTURE.md` §11.

**Why here, not earlier:** this is the first point where quoting a number is honest — everything before this step is either untested or tested only against training/dev data, which must never be reported as a result.

**Gate to proceed:** the report explicitly states the false-positive rate alongside recall, and explicitly states "synthetic data, not validated against real fraud" wherever a number appears — this phrasing is checked as part of the deliverable, not left implicit.

---

## Step 12 — Minimal frontend

**Produces:** claim queue, claim detail (score + per-signal breakdown + explanation + ₹ exposure + decision control), basic dashboard rollup.

**Why last:** the backend/API is the part that has to be scientifically defensible; the frontend is a presentation layer over an already-correct pipeline, not a place where correctness gets decided.

**Gate to proceed:** every score in the UI has its per-signal decomposition reachable in one click — enforced as a UI review checklist item.

---

## Step 13 — Documentation & demo pass

**Produces:** updated README with run instructions, a demo script that narrates the honest scope (what's synthetic, what's a sanity check vs. a validated result, what's deferred), and a final pass over all four planning docs to reconcile anything that drifted during implementation.

**Gate:** none — this is the closing step before presenting.

---

## Explicit non-negotiables carried through every step

- No step is allowed to touch the held-out split from Step 2 except Step 11.
- No step reports a number without saying which dataset row (public / synthetic / held-out / real) it came from.
- No step hard-codes a "demo" result — everything shown must be the pipeline's actual live output on the input shown.
- Any signal returning low confidence must be visible as such in every layer (API response, explanation, UI) — never quietly smoothed over.
