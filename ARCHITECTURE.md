# Return Evidence Integrity Engine — Architecture Specification

**Status:** Pre-implementation spec (no application code written yet)
**Audience:** Hackathon team, judges, future contributors
**Author role:** Lead engineer / Principal ML Architect / Product Architect / ML Evaluation Lead
**Supersedes:** the earlier 6-stage draft of this file (commit `f1063a2`). That version is preserved in git history; this rewrite aligns the document with the current, narrower brief — 4 named signals, ₹-denominated exposure, three named decision outcomes. Nothing in the earlier draft's *engineering discipline* (data provenance, fail-safe defaults, human-in-the-loop) has changed — only the pipeline's shape and terminology have been tightened.

---

## 0. Framing and Non-Negotiables

**The business claim is "Evidence Integrity / Risk Assessment," not "AI-image detection."**
This is a **strictly defensive** merchant risk system: it flags, explains, and estimates exposure. It never autonomously denies a claim.

Constraints that shape every section below, carried directly from the brief:

1. **We are not building a generic AI-image detector.** AI/digital-manipulation detection is one of four signals, never the sole basis for a decision.
2. **GenImage-style public datasets validate only image-generation/manipulation detection.** They say nothing about whether a return claim is fraudulent, and must never be cited as if they did.
3. **Never fabricate metrics.** No number is reported anywhere (docs, demo, UI) unless it was actually computed on a dataset we built and can show.
4. **Never hard-code model results.** Every score shown in a demo must come from the pipeline actually running on the input shown — no canned/mocked outputs presented as live results.
5. **Never claim synthetic data is real-world ground truth.** Synthetic labels are "true by construction," not "true because it reflects real customer behavior." This distinction is preserved in every doc, log, and report.
6. **Never leak test data into training or threshold selection.** The held-out split is decided and frozen before any signal is tuned, and nothing built during development is allowed to touch it.
7. **False positives are a first-class concern**, not a footnote — every evaluation and every UI surface treats "flagged a legitimate customer" as a tracked failure mode, not just missed fraud.
8. **Do not use an LLM for every task.** Only two of the four signals (SKU consistency, claim/evidence consistency) benefit from vision-language reasoning, and only in a constrained, structured-output form. The other two signals, aggregation, and the financial model are deterministic/classical.

---

## 1. Product Requirements

**Primary user:** Merchant returns/fraud-ops reviewer (B2B, not the end shopper).

**Core job to be done:** given a return/refund claim with photo evidence, tell the reviewer how much to trust the evidence, why, and what it's likely to cost the business either way — then let *them* decide.

### 1.1 Required outputs (per claim)

1. **Evidence Integrity Score** (0–100).
2. **Individual risk signals** — the four sub-scores below, each shown with its own confidence and flags, never collapsed into the aggregate without a drill-down path.
3. **Explanation** — structured, evidence-grounded reasons behind the score (which signal, which flag, which evidence).
4. **Recommended action** — one of three tiers (Section 1.2).
5. **Potential merchant exposure in ₹** — the ₹ value at risk on this specific claim if the evidence turns out to be fraudulent.
6. **Expected loss/savings analysis** — the expected-value comparison between acting on the recommendation vs. not, under explicitly stated assumptions (never presented as a measured historical fact).

### 1.2 Decision outcomes

| Tier | Meaning | Action |
|---|---|---|
| **LOW** | Evidence integrity signals show no material concern | **AUTO APPROVE** |
| **MEDIUM** | One or more signals are ambiguous/indeterminate or moderately concerning | **MANUAL REVIEW** |
| **HIGH** | Strong or multiple concerning signals | **HOLD / REQUEST ADDITIONAL EVIDENCE** |

Note what's deliberately absent: there is no "AUTO DENY." The system's most aggressive action is to hold the claim and ask the customer for more evidence, or route it to a human. This is the strictly-defensive posture applied concretely, not just as a slogan.

### 1.3 The four signals

1. **AI/digital manipulation signal** — is this evidence AI-generated, AI-inpainted, or otherwise digitally manipulated?
2. **Evidence reuse signal** — has this same (or near-identical) evidence appeared on a prior claim?
3. **Product/SKU consistency signal** — does the evidence actually depict the product the customer purchased?
4. **Claim/evidence consistency signal** — does the evidence support the specific damage/defect the customer described?

Each signal is an independent, individually-fallible module. None of them, alone, determines the outcome — the aggregator (Section 5.5) combines all four, confidence-weighted.

### 1.4 Non-functional requirements

- Explainability over raw score: every number must decompose to signal-level flags a non-ML reviewer can read.
- Merchant data isolation (multi-tenant from the first schema migration).
- Graceful degradation: a failed/uncertain signal reduces the aggregate's *confidence*, never silently defaults to "clean" or gets dropped.
- No autonomous denial, ever, in any phase of this project.

**Permanently out of scope for the product** (not just MVP): replacing the human reviewer, cross-merchant data pooling without explicit consent, real-time payment-network/chargeback integration.

---

## 2. MVP Scope

The MVP proves the pipeline shape — four signals feeding one transparent, confidence-weighted aggregator, producing a real explanation and a ₹ exposure estimate — on a synthetic corpus we construct ourselves, because no real fraudulent-return dataset exists or is assumed to exist. See `IMPLEMENTATION_PLAN.md` for the build-order detail.

## 3. Non-MVP Scope (explicitly deferred)

- Contextual/behavioral risk features (return velocity, account age) — the current brief scopes the product to the four evidence-based signals; behavioral scoring is a plausible future fifth signal but is **not** part of this build.
- Cross-merchant/consortium reuse detection (privacy-preserving hashing) — needs a legal/privacy design out of scope for a hackathon.
- Video evidence forensics.
- Any form of automated denial.
- A trained meta-aggregation model (needs outcome labels that don't exist yet; starts and stays rule-based until reviewer decisions accumulate).
- Real merchant-platform integrations (Shopify/etc. webhooks) beyond a demo API.
- Adversarial-robustness hardening of the manipulation detector.
- Active learning / continuous retraining.

---

## 4. System Architecture

```
                    ┌───────────────────────────────┐
                    │        Merchant Frontend        │
                    │ (claim queue, score detail,     │
                    │  ₹ exposure, decision actions)  │
                    └────────────────┬─────────────────┘
                                     │ REST/JSON
                    ┌────────────────▼─────────────────┐
                    │             API Layer              │
                    │ (FastAPI: claims, evidence,        │
                    │  decisions, reports)               │
                    └────────────────┬─────────────────┘
                                     │
                    ┌────────────────▼─────────────────┐
                    │        Pipeline Orchestrator        │
                    └──┬─────────┬─────────┬─────────┬──┘
                       │         │         │         │
              Signal 1 │Signal 2 │Signal 3 │Signal 4 │
           Manipulation│  Reuse  │   SKU   │  Claim/  │
                       │         │Consist. │ Evidence │
                       │         │         │Consist.  │
                       └────┬────┴────┬────┴────┬────┘
                            │         │         │
                    ┌───────▼─────────▼─────────▼───────┐
                    │   Risk Aggregation (confidence-     │
                    │   weighted, rule-based, MVP)        │
                    └───────────────┬─────────────────────┘
                                    │
                     ┌──────────────┼──────────────┐
                     ▼              ▼              ▼
               Explanation   Financial Model   Tier + Action
               (template)    (₹ exposure,      (LOW/MED/HIGH →
                              expected loss/     approve/review/
                              savings)           hold)
                                    │
                    ┌───────────────▼─────────────────┐
                    │        Merchant Decision          │
                    │  (human action captured → label)  │
                    └───────────────┬─────────────────┘
                    ┌───────────────▼─────────────────┐
                    │  Postgres (+pgvector) + object     │
                    │  storage for raw evidence files    │
                    └────────────────────────────────────┘
```

**Design principle (unchanged from the prior draft, still load-bearing):** every signal is a pure function `(claim, evidence, context) → SignalResult{score, confidence, flags[], raw_signals}`. A signal that errors or is genuinely uncertain returns low confidence, not a default "safe" score — the aggregator is what turns "we don't know" into a wider MEDIUM band, never into an implicit LOW.

---

## 5. ML Architecture

| Component | Uses ML/AI? | Method class | Why this class, not an LLM |
|---|---|---|---|
| Ingestion | No | Deterministic parsing/hashing | Pure I/O and metadata extraction |
| Signal 1 — Manipulation | Yes, narrow | Forensic-signal ensemble + one pretrained classifier, used as one input among several | Forensic artifacts (recompression, frequency-domain fingerprints) aren't language tasks; an LLM adds cost/hallucination risk with no benefit |
| Signal 2 — Reuse | Yes | Perceptual hashing + embedding similarity search | A nearest-neighbor problem; embeddings + a vector index are the correct tool, not a generative model |
| Signal 3 — SKU consistency | Yes, VLM-assisted | Embedding similarity primary; VLM only for ambiguous cases, constrained to a fixed attribute schema | Needs open-set visual/semantic matching against a catalog; VLM used narrowly, never asked to "decide fraud" |
| Signal 4 — Claim/evidence consistency | Yes, VLM-assisted | Structured VLM prompt → constrained classification against a fixed damage taxonomy | Comparing free-text claim reason to visible damage needs semantic judgment a rule table can't fully cover; output is still constrained, not open generation |
| Risk aggregation | Rule-based (MVP) | Confidence-weighted sum, documented weights | Interpretability required for merchant trust; a trained aggregator is deferred until real outcome labels exist to justify one |
| Explanation | No | Template generation from structured flags | Grounding first — no free-generation of new claims about the evidence |
| Financial model | No | Deterministic expected-value formula | Arithmetic on stated assumptions, not a prediction task |

### 5.1 Signal 1 — AI/Digital Manipulation

- **Input:** evidence image (bytes + metadata).
- **Output:** `manipulation_score ∈ [0,1]`, `confidence`, flags (`possible_recompression`, `possible_ai_generation`, `metadata_stripped`, `screenshot_of_screenshot`).
- **Purpose:** detect AI generation, AI inpainting, or other digital manipulation of the submitted evidence.
- **Technology:** Error Level Analysis (JPEG recompression artifacts), frequency-domain (DCT/FFT) analysis, EXIF/software-tag consistency checks, plus (optionally) one pretrained AI-image-detector model as **one input among several** — never authoritative alone.
- **Fallback:** if the pretrained detector is unavailable or low-confidence, the signal returns `indeterminate` — treated by the aggregator as reduced confidence, never as "clean."
- **Failure modes:** adversarial recompression defeats ELA; screenshotting an AI image strips generation metadata; heavy phone-camera HDR/filtering produces false positives on legitimate photos. This is exactly why manipulation detection is 1 of 4 signals, not the product.
- **Scientific note:** GenImage-style public benchmarks are used **only** to sanity-check this component in isolation (does our detector distinguish known-AI from known-real images at all) — never to validate the fraud pipeline as a whole, and never cited as if they were fraud-labeled data.

### 5.2 Signal 2 — Evidence Reuse

- **Input:** evidence image.
- **Output:** `reuse_score`, matched historical claim IDs + similarity, flags (`exact_duplicate`, `near_duplicate_edited`).
- **Purpose:** catch evidence recycled from a prior claim (same or edited image reused for a new refund attempt).
- **Technology:** perceptual hash (pHash/dHash) for cheap exact/near-dup matching; embedding similarity (frozen CLIP/SigLIP-class model) + a vector index (pgvector) for cropped/edited/re-lit reuse.
- **Fallback:** hash-only matching if the embedding/vector-search path is unavailable.
- **Failure modes:** cannot detect reuse across merchants without a shared network (out of scope — privacy-sensitive); generic/stock-like product photos cause embedding false positives, mitigated by requiring hash+embedding agreement before flagging high-confidence reuse.

### 5.3 Signal 3 — Product/SKU Consistency

- **Input:** evidence image + the order's SKU/catalog reference (canonical images, category, color).
- **Output:** `sku_match_score`, flags (`wrong_category`, `wrong_color`, `wrong_product`).
- **Purpose:** catch evidence that doesn't depict the product actually purchased.
- **Technology:** embedding similarity between evidence and canonical catalog images as the default path; a VLM call only in the ambiguous score band, constrained to extracting fixed attributes (category/color/brand).
- **Fallback:** rule-based category check if no catalog image exists for the SKU.
- **Failure modes:** generic products (a plain black T-shirt) look similar across SKUs; poor catalog photos; unmodeled product variants.

### 5.4 Signal 4 — Claim/Evidence Consistency

- **Input:** evidence image(s) + the claim's stated reason (free text or fixed category, e.g. "arrived broken").
- **Output:** `consistency_score`, flags (`damage_type_mismatch`, `no_visible_defect`, `consistent`, `not_applicable`).
- **Purpose:** catch a stated damage/defect that the evidence doesn't actually show.
- **Technology:** structured VLM prompt constrained to a fixed damage taxonomy, compared against the claim's category; keyword/rule fallback matching category to expected visual signatures when the VLM path is unavailable.
- **Fallback:** rule/keyword match; low-confidence results are marked `indeterminate`, never defaulted to `consistent`.
- **Failure modes:** VLM hallucination (mitigated by the constrained schema); claims with no visual signature at all (e.g. "doesn't power on") are structurally unverifiable by this signal and must return `not_applicable`, not a guess.

### 5.5 Risk Aggregation

- **Input:** all four `SignalResult{score, confidence, flags}`.
- **Output:** `evidence_integrity_score (0–100)`, `tier ∈ {LOW, MEDIUM, HIGH}`, ranked contributing factors.
- **Technology (MVP):** a documented, human-auditable confidence-weighted sum. A signal that returned `indeterminate` contributes little to the score but *widens* the uncertainty band (pushing toward MEDIUM rather than being ignored).
- **Technology (post-labels, non-MVP):** a calibrated logistic regression over the four sub-scores, still fully inspectable, once reviewer-decision data exists to fit it against.
- **Fallback:** if aggregation itself errors, the claim is hard-routed to MEDIUM (manual review) — never silently scored LOW.
- **Failure modes:** one compromised signal dominating the sum (mitigated by capping any single signal's weight); weight mis-calibration in the absence of ground truth (mitigated by keeping weights documented and reviewable, not hidden inside an unearned trained model).

---

## 6. Backend Architecture

- **Language/framework:** Python + FastAPI — hackathon velocity, native fit with the CV/ML ecosystem, simple async support for pipeline orchestration.
- **Orchestration:** four signals run per claim; MVP runs them in-process (sequential or `asyncio.gather`), no task queue until real throughput demands one.
- **Storage split:** Postgres for structured state; object storage (S3-compatible, or local disk for the demo) for raw evidence files — never raw images in Postgres.
- **Vector search:** pgvector inside the same Postgres instance; if unavailable in the runtime, an in-memory brute-force cosine-similarity fallback is acceptable at demo data volumes.
- **Failure handling:** each signal call is wrapped; an exception produces `SignalResult{status: "error", confidence: 0}`, never a pipeline crash — one bad signal must never block a claim from getting *a* score with visibly reduced confidence.

## 7. Frontend Architecture

- **Framework:** React (Next.js) merchant dashboard.
- **Core views:**
  - **Claim queue** — sortable/filterable by tier, claim value, age.
  - **Claim detail** — evidence image(s), Evidence Integrity Score, all four signal scores with flags, explanation panel, ₹ exposure, recommended action, and the human decision control.
  - **Exposure/impact widget** — per-claim ₹ estimate and account-level rollup (estimated fraud ₹ avoided vs. estimated false-decline cost), with the underlying assumptions always visible next to the number.
- **Design principle:** the score is never shown without its per-signal decomposition one click away.

## 8. Database Schema (entities, not DDL)

- `merchants(id, name, config/thresholds)`
- `orders(id, merchant_id, sku, product_catalog_ref, order_value_inr, purchased_at)`
- `claims(id, order_id, claim_reason_text, claim_reason_category, status, created_at)`
- `evidence(id, claim_id, file_ref, file_hash, phash, exif_json, uploaded_at)`
- `evidence_embeddings(evidence_id, embedding vector, model_version)`
- `signal_results(id, claim_id, signal_name, score, confidence, flags_json, status, ran_at)`
- `risk_scores(claim_id, evidence_integrity_score, tier, weights_version, contributing_factors_json)`
- `decisions(id, claim_id, reviewer_id, action, rationale_text, decided_at)` — **the label store for all future calibration.**
- `financial_impact(claim_id, claim_value_inr, estimated_fraud_probability, estimated_exposure_inr, expected_loss_savings_inr)`
- `product_catalog(sku, merchant_id, canonical_images, category, color, attributes_json)`

Multi-tenancy: every table scoped by `merchant_id` (directly or via `order_id`/`claim_id`), enforced with row-level security, not just application-layer filtering.

## 9. API Design (representative, not exhaustive)

- `POST /claims` — create claim (order ref, reason, category).
- `POST /claims/{id}/evidence` — upload evidence file(s); triggers the pipeline.
- `GET /claims/{id}` — status + current signal results.
- `GET /claims/{id}/report` — full integrity report: score, tier, per-signal breakdown, explanation, ₹ exposure, expected loss/savings.
- `POST /claims/{id}/decision` — reviewer submits action + rationale (writes the label).
- `GET /merchants/{id}/dashboard` — aggregate exposure/volume stats.

All endpoints scoped by merchant auth token. Signal weights/thresholds are never included in any response body. Evidence upload is rate-limited per claim.

## 10. Data Pipeline

Ingestion → validation (type/size) → EXIF/metadata extraction → perceptual hash → embedding generation → persisted evidence record → four-signal fan-out → aggregation → explanation + financial model → persisted risk score → decision capture (feeds back as a label) → periodic export of `decisions` + `signal_results` for offline evaluation.

## 11. Evaluation Architecture — Data Provenance Is Explicit Everywhere

| Data type | What it is | Used for | Never used for |
|---|---|---|---|
| **Public benchmark data** | Existing AI-image/deepfake detection benchmarks (GenImage-style) | Sanity-checking Signal 1's manipulation-detection component in isolation | Validating reuse, SKU, or claim-consistency signals; validating the fraud pipeline end-to-end |
| **Custom (real) data** | Anonymized historical merchant claims with known outcomes, *if a merchant partner ever provides them* | Future calibration of the aggregator | Assumed to exist now — it does not; treated as a later-phase input only |
| **Synthetic data** | Team-constructed corpus: catalog photos plus (a) undamaged originals, (b) edited/inpainted "damage," (c) fully AI-generated images, (d) deliberately reused images across synthetic claims, (e) deliberately mismatched SKU/claim pairs | Primary dataset for all development, demo, and reported metrics | Never described as representative of real-world fraud rates |
| **Held-out test data** | A synthetic subset frozen **before** any threshold/weight tuning begins | Final reported numbers only | Never touched during development or tuning — this boundary is enforced procedurally (see `IMPLEMENTATION_PLAN.md`), not just documented |

**Reporting rule:** every metric shown anywhere is labeled with which row above it came from. No single end-to-end "accuracy" figure is ever produced — there is no real fraud-label ground truth to compute one against. Instead:
- Per-signal precision/recall/false-positive-rate on the held-out synthetic set.
- A hand-authored **scenario test suite** (e.g., "same photo submitted on two claims three weeks apart" with a known intended tier) checking whether the pipeline's tier matches the scenario author's intent — this tests "does the pipeline do what we built it to do," explicitly not "does it generalize to real-world fraud."
- **False positives tracked explicitly**: false-positive rate on synthetic *legitimate* claims is reported alongside recall, not omitted.

**Feedback loop (post-MVP):** the `decisions` table accumulates reviewer-confirmed outcomes; once there's enough volume, this becomes the first real label source for calibrating the aggregator, with drift monitoring before any retraining is trusted.

## 12. Financial Model

Deterministic, not learned, denominated in ₹, and presented as a methodology with visible assumptions — never a bare claimed number:

```
estimated_exposure_inr(claim)        = claim_value_inr × P(fraud | tier)
estimated_false_decline_cost_inr(claim) = claim_value_inr × P(legitimate | tier) × customer_relationship_weight
expected_loss_savings_inr(claim)     = estimated_exposure_inr(claim) − estimated_false_decline_cost_inr(claim)
```

`P(fraud | tier)` starts as a merchant-configurable *assumption* (no validated base rate exists) and is only ever replaced by an empirical estimate once `decisions` data exists to calibrate it. Every UI surface shows this is an estimate range under stated assumptions, never a bare fact.

## 13. Security / Privacy

- Evidence images may capture private customer environments — encrypt at rest, restrict access by role, define a retention/deletion policy.
- Strict merchant data isolation (row-level security); no cross-merchant data pooling without a separately-designed consent flow (out of scope for this build).
- Signal weights/thresholds never exposed via any API response — a direct gaming vector for a fraud-detection system.
- Rate-limit evidence resubmission per claim/customer.
- VLM calls: send only the minimum necessary image crop/context, log prompts/responses for audit, never send more customer data than the structured task requires.
- File upload validation (type, size limits) on every ingestion endpoint.

## 14. Deployment Architecture

- **Hackathon demo:** Docker Compose — API container, Postgres+pgvector container, frontend container, object storage as a local volume or MinIO container.
- **Future path (documented, not built now):** managed Postgres + managed object storage, a task queue for signal fan-out at real volume, model-serving separated from the API for the embedding/VLM paths. Deliberately not built for the hackathon — it would cost implementation time better spent on the four signals themselves.

## 15. Repository Structure

```
/backend
  /api            - FastAPI routes (claims, evidence, decisions, reports)
  /pipeline       - orchestrator + one module per signal (1-4) + aggregation
  /ml             - model wrappers (embeddings, forensic checks, VLM client)
  /finance        - ₹ exposure / expected loss-savings formulas
  /db             - schema/migrations
/frontend
  /app            - queue, claim detail, dashboard views
/data
  /synthetic_generation  - scripts/notes for building the synthetic corpus
  /eval                  - scenario test suite, held-out set, eval reports
  /schemas               - signal I/O contracts (SignalResult, etc.)
/infra
  docker-compose.yml
/docs
  PROJECT_STATE.md, ARCHITECTURE.md, IMPLEMENTATION_PLAN.md, RISK_REGISTER.md
```

## 16. Implementation Phases

See `IMPLEMENTATION_PLAN.md` for the concrete, ordered task list. In summary:
- **Phase 0 (this audit):** state/architecture/plan/risk docs.
- **Phase 1 — Minimum MVP:** scaffolding, data contracts, synthetic corpus + frozen held-out split, Signals 1–2 in their cheapest form (ELA+metadata; pHash), rule-based Signals 3–4 placeholders, rule-based aggregation, template explanation, ₹ exposure formula, CLI/API demo path.
- **Phase 2 — Strong MVP:** embedding-based Signals 2–3 (pgvector), VLM-assisted Signal 4, decision capture wired to a label store, first evaluation report on the held-out set (per-signal metrics + scenario suite + false-positive rate), minimal frontend.
- **Phase 3 — Stretch:** calibrated aggregator from accumulated decisions, video evidence, cross-merchant reuse detection, adversarial robustness testing, merchant-configurable thresholds, real merchant data pilot.

## 17. Risks and Mitigations

Full register in `RISK_REGISTER.md`. Top-level summary:

| Risk | Mitigation |
|---|---|
| No real fraud dataset available | Synthetic corpus with construction-known labels + honest, provenance-labeled reporting |
| Manipulation detection is an adversarial, decaying signal | Never the sole signal; ensemble + explicit `indeterminate` state |
| False positives harm legitimate customers | Human-in-the-loop by design; no auto-deny in any phase; HIGH tier requests more evidence rather than denying |
| Legal/liability exposure | Product framed strictly as decision support with a full audit trail |
| VLM cost/latency at scale | Used on only 2 of 4 signals, only in ambiguous score bands, with caching and constrained schemas |
| Overclaiming metrics | Every reported number is dataset-labeled (Section 11); no single "accuracy" claim ever produced |
| Threshold/weight gaming by fraudsters | Never exposed via API; resubmission rate-limited |

---

## 18. MVP Tiers

### A. MINIMUM MVP
- Evidence ingestion + EXIF/metadata extraction
- Signal 1: ELA + metadata-consistency checks only
- Signal 2: perceptual hash (pHash) only
- Signal 3 & 4: rule-based placeholders, explicitly documented as such (not modeled)
- Aggregation: transparent confidence-weighted sum, weights shown in the UI
- Explanation: template-based, no LLM
- Tier + action mapping (LOW/MEDIUM/HIGH → approve/review/hold) surfaced in a basic reviewer queue
- ₹ exposure formula with a clearly labeled assumed fraud-probability range
- Synthetic demo dataset (~50–100 images: originals, recycled, mismatched-SKU cases)

### B. STRONG MVP
- Adds embedding similarity (pgvector) for Signals 2 and 3
- Adds VLM-assisted Signal 4 with a constrained damage taxonomy
- Adds decision capture wired to a real label store
- Adds a first evaluation report — per-signal precision/recall/false-positive-rate on the held-out synthetic set, plus scenario-suite pass rate, each explicitly dataset-labeled
- Adds a fuller explanation object citing specific evidence (matched historical claim ID, specific mismatch)

### C. STRETCH FEATURES
- Video evidence support
- Cross-merchant/privacy-preserving reuse detection
- Calibrated meta-aggregation model trained on accumulated reviewer decisions
- Adversarial robustness test suite for Signal 1
- Merchant-configurable policy/threshold UI
- Real merchant data pilot with a live decision-outcome feedback loop
