# Return Evidence Integrity Engine — Architecture Specification

**Status:** Pre-implementation spec (no application code written yet)
**Audience:** Hackathon team, judges, future contributors
**Author role:** Principal ML Architect / Product Architect / ML Evaluation Lead / Hackathon Technical Lead

---

## 0. Framing and Non-Negotiables

**The business claim is "Evidence Integrity / Risk Assessment," not "AI-image detection."**
AI-generation detection is one weak, adversarial, decaying signal among six. The product sells a *decision-support score with an audit trail*, not a binary "this is fake" verdict.

Four constraints shape every section below:

1. **Do not use an LLM for every task.** LLMs/VLMs are used only where semantic/visual judgment is genuinely required (SKU matching assist, claim/evidence consistency, optional prose phrasing of explanations). Forensic analysis, reuse detection, contextual risk, and aggregation are classical/deterministic methods.
2. **Do not invent metrics.** No accuracy/precision number appears anywhere in this document or in demo materials unless it is measured on a dataset we built and can show. Every number in the Evaluation and Financial Model sections is either a placeholder formula or explicitly labeled "measured on synthetic data only."
3. **No public dataset of fraudulent e-commerce return claims exists.** We do not pretend otherwise. Public data is used only to validate the generic manipulation-detection *sub-component*, never as a stand-in for fraud labels.
4. **Human stays in the loop.** The system recommends; a merchant reviewer decides. This is a liability, trust, and — not incidentally — a labeling-strategy decision (reviewer decisions become our only real ground truth over time).

---

## 1. Product Requirements

**Primary user:** Merchant returns/fraud-ops reviewer (B2B, not the end shopper).

**Core job to be done:** When a return/refund claim comes in with photo evidence, tell the reviewer *how much to trust this evidence*, *why*, and *what it's likely to cost the business either way*.

Functional requirements:
- Ingest evidence (image now, video as stretch) attached to a claim tied to an order/SKU.
- Produce a single Evidence Integrity Score (0–100) plus a risk tier (Low / Medium / High).
- Produce a structured, evidence-grounded explanation (not a black-box number).
- Surface the claim in a reviewer queue with an approve/deny/manual-review action.
- Capture the reviewer's decision (this is our label supply for future training).
- Report an estimated financial impact (fraud $ likely prevented, and the cost of false declines) per claim and in aggregate.

Non-functional requirements:
- Explainability over raw accuracy — every score must decompose into stage-level flags a non-ML reviewer can read.
- Merchant data isolation (multi-tenant).
- Degrade gracefully: a missing/failing signal should reduce confidence, never silently drop out and inflate/deflate the score.
- No automated denial without a human decision in the MVP — the system's ceiling action is "recommend deny," not "deny."

**Out of scope for the product entirely (not just MVP):** replacing the reviewer, cross-merchant data pooling without explicit consent, real-time chargeback/payment-network integration.

---

## 2. MVP Scope

See Section 18 (A/B/C tiers) for the exact cut lines. In prose: the MVP proves the *pipeline shape* — six analysis stages feeding one transparent aggregator with a real explanation — on a synthetic-but-realistic dataset we construct ourselves, because no real fraud dataset is available in a hackathon timeframe.

## 3. Non-MVP Scope (explicitly deferred)

- Cross-merchant/consortium reuse detection (privacy-preserving hashing, federated matching) — needs legal/privacy design we can't do justice to in a hackathon.
- Video evidence forensics.
- Automated/unassisted denial.
- Trained meta-aggregation model (needs outcome labels we don't have yet — starts as weighted rules, upgrades once reviewer-decision data accumulates).
- Real-time merchant platform integrations (Shopify/etc. webhooks) beyond a demo API.
- Adversarial-robustness hardening of the manipulation detector.
- Active learning / continuous retraining loop.

---

## 4. System Architecture

```
                         ┌─────────────────────────────┐
                         │        Merchant Frontend      │
                         │  (claim queue, score detail,  │
                         │   decision actions, $ impact) │
                         └───────────────┬───────────────┘
                                          │ REST/JSON
                         ┌───────────────▼───────────────┐
                         │           API Layer            │
                         │  (FastAPI: claims, evidence,   │
                         │   decisions, reports)          │
                         └───────────────┬───────────────┘
                                          │ enqueue
                         ┌───────────────▼───────────────┐
                         │      Pipeline Orchestrator      │
                         │  (sequential/async stage runner)│
                         └──┬───┬───┬───┬───┬───┬───┬────┘
                            │   │   │   │   │   │   │
      1.Ingestion───────────┘   │   │   │   │   │   │
      2.Manipulation────────────┘   │   │   │   │   │
      3.Reuse──────────────────────┘   │   │   │   │
      4.SKU Verification──────────────┘   │   │   │
      5.Claim/Evidence Consistency───────┘   │   │
      6.Contextual Consistency───────────────┘   │
      7.Risk Aggregation ◄───(all above)─────────┘
      8.Explanation ◄──(7)
      9.Merchant Decision ◄──(7,8) ──► writes back to DB (label!)
      10.Financial Impact ◄──(7,9)

                         ┌───────────────▼───────────────┐
                         │   Postgres (+ pgvector)         │
                         │  claims/evidence/scores/decisions│
                         └───────────────┬───────────────┘
                         ┌───────────────▼───────────────┐
                         │  Object Storage (S3-compatible) │
                         │        raw evidence files       │
                         └────────────────────────────────┘
```

**Design principle:** every stage is a pure function `(claim, evidence, context) → StageResult{score, confidence, flags[], raw_signals}`. This makes stages independently testable, independently disable-able (a missing/erroring stage just lowers aggregate confidence), and keeps the aggregator swappable (rules today, a calibrated model later) without touching stage code.

---

## 5. ML Architecture

| Stage | Uses ML? | Method class | Why this class, not an LLM |
|---|---|---|---|
| 1. Ingestion | No | Deterministic parsing/hashing | Pure I/O and metadata extraction |
| 2. Manipulation analysis | Yes, narrow | Ensemble of forensic signals + one pretrained classifier | Forensic artifacts (JPEG recompression, frequency-domain fingerprints, PRNU noise) are not language tasks; an LLM adds cost and hallucination risk with no accuracy benefit here |
| 3. Reuse analysis | Yes | Perceptual hashing + embedding similarity search | Nearest-neighbor search problem; embeddings (CLIP/SigLIP, frozen) + vector index is the correct tool |
| 4. SKU verification | Yes (VLM-assisted) | Embedding similarity primary; VLM as a secondary structured-attribute extractor for ambiguous cases | Needs open-set visual/semantic matching against a catalog — genuinely benefits from vision-language reasoning, but constrained to a fixed output schema (category/color/brand), not free text |
| 5. Claim/evidence consistency | Yes (VLM-assisted) | Structured VLM prompt → constrained classification against a damage taxonomy | Comparing free-text claim reason to visual damage requires semantic judgment a rule table can't fully cover; still constrained output, not open generation |
| 6. Contextual consistency | Yes | Classical tabular model (gradient boosting) or rules pre-data | This is a structured-features problem (return velocity, account age, price tier) — an LLM is the wrong tool and would obscure feature importance |
| 7. Risk aggregation | Yes, later | Weighted rules (MVP) → calibrated logistic regression over sub-scores (once labels exist) | Interpretability required for merchant trust and dispute defense; black-box stacking is deferred until there's real outcome data to justify it |
| 8. Explanation | No (mostly) | Template generation from structured flags; optional LLM *rephrasing* of already-decided facts | Grounding first: the LLM, if used, restates facts it's given — it never originates a claim about the evidence |
| 9. Merchant decision | No | UI + configurable thresholds | Human decision, not a model |
| 10. Financial impact | No | Deterministic expected-value formula | Arithmetic on inputs, not a prediction task |

### 5.1 Stage detail: Manipulation analysis
- **Input:** evidence image (bytes + metadata).
- **Output:** `manipulation_score ∈ [0,1]`, `confidence`, flags (e.g. `possible_recompression`, `possible_ai_generation`, `metadata_stripped`, `screenshot_of_screenshot`).
- **Technology:** Error Level Analysis (JPEG recompression artifacts), frequency-domain (DCT/FFT) analysis for GAN/diffusion fingerprinting, EXIF/software-tag consistency checks, one pretrained AI-image-detector model used as **one input among several**, never authoritative alone.
- **Fallback:** if the pretrained detector is unavailable or its confidence is low, the stage returns `indeterminate`, which the aggregator treats as *reduced confidence*, not as *clean*. This distinction is load-bearing — treating "we don't know" as "it's fine" is the single biggest correctness bug this design guards against.
- **Failure modes:** adversarial recompression defeats ELA; screenshotted AI images strip generation metadata; heavy phone-camera HDR/filtering produces false positives on legitimate photos. Mitigation is ensemble + explicit "indeterminate" state, not chasing a single stronger detector.

### 5.2 Stage detail: Reuse analysis
- **Input:** evidence image.
- **Output:** `reuse_score`, matched historical `claim_id`s + similarity, flags (`exact_duplicate`, `near_duplicate_cropped_or_edited`).
- **Technology:** perceptual hash (pHash/dHash) for cheap exact/near-dup pass; CLIP/SigLIP embedding + vector index (pgvector) for edited/cropped/re-lit reuse.
- **Fallback:** hash-only matching if embedding infra is down.
- **Failure modes:** cannot detect cross-merchant reuse without a shared network (explicitly out of MVP scope, privacy-sensitive); generic stock-like product photos produce embedding false positives — mitigated by requiring hash+embedding agreement for high-confidence flags.

### 5.3 Stage detail: SKU verification
- **Input:** evidence image + order's SKU/catalog reference (canonical images, category, color).
- **Output:** `sku_match_score`, flags (`wrong_category`, `wrong_color`, `wrong_product`).
- **Technology:** embedding similarity between evidence and canonical catalog images as the default path; a VLM call only when similarity is ambiguous (borderline score band), asked to extract structured attributes (category/color/brand) against a fixed schema — never asked to "decide fraud."
- **Fallback:** rule-based category check if no catalog image exists for the SKU.
- **Failure modes:** generic products (plain black t-shirt) look similar across SKUs; poor catalog photos; product variants not modeled in the catalog.

### 5.4 Stage detail: Claim/evidence consistency
- **Input:** evidence image(s) + claim reason (free text or fixed category, e.g. "arrived broken").
- **Output:** `consistency_score`, structured flag (`damage_type_mismatch`, `no_visible_defect`, `consistent`).
- **Technology:** structured VLM prompt constrained to a fixed damage taxonomy → compare to claim category; keyword/rule fallback matching claim category to expected visual signatures.
- **Fallback:** rule/keyword match if VLM unavailable or low-confidence; result marked `indeterminate` rather than defaulted to "consistent."
- **Failure modes:** VLM hallucination (mitigated by constrained schema, not open text); claims with no visual signature at all (e.g., "doesn't power on") are structurally unverifiable by this stage and must return `not_applicable`, not a guess.

### 5.5 Stage detail: Contextual consistency
- **Input:** order + customer claim history + claim metadata (time-to-return, price tier, account age, shipping route).
- **Output:** `contextual_risk_score`.
- **Technology:** feature engineering + gradient-boosted tree model once labels exist; rule-based thresholds (e.g., return filed at hour 1 of a 30-day window, brand-new account + high-value item) before that.
- **Fallback:** rules-only, always available (no cold-start dependency on a trained model).
- **Failure modes:** cold start for new customers; fairness risk if features proxy protected classes — feature list must be reviewed for this before any model training, not after.

### 5.6 Risk aggregation
- **Input:** all stage `{score, confidence, flags}`.
- **Output:** `final_score (0-100)`, `tier`, ranked contributing factors.
- **Technology (MVP):** documented, tunable weighted sum, where each stage's *confidence* down-weights its contribution — a stage that returned `indeterminate` contributes little rather than being silently omitted or defaulted.
- **Technology (post-labels):** calibrated logistic regression over sub-scores, still inspectable (coefficients map back to stages).
- **Fallback:** if aggregation itself fails, the claim is routed to manual review with a hard flag — never silently scored as low-risk.
- **Failure modes:** one compromised signal dominating; weight mis-calibration with no ground truth yet (mitigated by keeping weights human-auditable and documented, not hidden inside a trained black box until real labels justify one).

---

## 6. Backend Architecture

- **Language/framework:** Python + FastAPI. Chosen for hackathon velocity, native fit with the ML/CV ecosystem (Pillow, OpenCV, CLIP, XGBoost), and simple async support for the pipeline orchestrator.
- **Orchestration:** stages run as an async pipeline per claim; MVP runs them in-process sequentially (simplicity > throughput at hackathon scale); a task queue (Celery/RQ) is a documented upgrade path, not built until scale requires it.
- **Storage split:** Postgres for structured state, S3-compatible object storage (or local disk for the demo) for raw evidence files — never store raw images in Postgres.
- **Vector search:** pgvector extension inside the same Postgres instance, avoiding a separate vector DB service for the hackathon (explicit fallback: if pgvector isn't available in the demo environment, fall back to brute-force cosine similarity over an in-memory numpy array — fine at demo data volumes).
- **Failure handling:** each stage call is wrapped; a stage exception produces `StageResult{status: "error", confidence: 0}` rather than crashing the pipeline — one bad stage must never block the whole claim from getting *a* score with reduced confidence and a visible "this stage failed" flag.

## 7. Frontend Architecture

- **Framework:** React (Next.js) merchant dashboard.
- **Core views:**
  - **Claim queue:** sortable/filterable list by risk tier, claim value, age.
  - **Claim detail:** evidence image(s), Evidence Integrity Score, per-stage flag breakdown, explanation panel, approve/deny/manual-review buttons.
  - **Financial impact widget:** per-claim estimated exposure; account-level rollup (est. fraud $ prevented vs. est. false-decline cost) with the underlying assumptions shown, not hidden.
- **Design principle:** the score is never shown without its decomposition one click away — this is a trust/dispute-defense requirement, not a nice-to-have.

## 8. Database Schema (entities, not DDL)

- `merchants(id, name, config/thresholds)`
- `orders(id, merchant_id, sku, product_catalog_ref, order_value, purchased_at)`
- `claims(id, order_id, claim_reason_text, claim_reason_category, status, created_at)`
- `evidence(id, claim_id, file_ref, file_hash, phash, exif_json, uploaded_at)`
- `evidence_embeddings(evidence_id, embedding vector, model_version)`
- `stage_results(id, claim_id, stage_name, score, confidence, flags_json, status, ran_at)`
- `risk_scores(claim_id, final_score, tier, weights_version, contributing_factors_json)`
- `decisions(id, claim_id, reviewer_id, action, rationale_text, decided_at)` — **this table is the label store for all future training.**
- `financial_impact(claim_id, claim_value, estimated_fraud_probability, estimated_savings_range)`
- `product_catalog(sku, merchant_id, canonical_images, category, color, attributes_json)`

Multi-tenancy: every table scoped by `merchant_id` (directly or via `order_id`/`claim_id`), enforced with row-level security, not just application-layer filtering.

## 9. API Design (representative, not exhaustive)

- `POST /claims` — create claim (order ref, reason, reason category).
- `POST /claims/{id}/evidence` — upload evidence file(s); triggers pipeline.
- `GET /claims/{id}` — status + current stage results.
- `GET /claims/{id}/report` — full integrity report: score, tier, explanation, flags.
- `POST /claims/{id}/decision` — reviewer submits action + rationale (writes the label).
- `GET /merchants/{id}/dashboard` — aggregate financial-impact and volume stats.
- (Future) `POST /webhooks/order-platform` — ingest orders from a merchant's e-commerce platform.

All endpoints scoped by merchant auth token; evidence upload endpoints rate-limited per claim to blunt trial-and-error probing of the scoring system.

## 10. Data Pipeline

Ingestion → validation (file type/size) → EXIF/metadata extraction → perceptual hash → embedding generation → persisted evidence record → stage fan-out → aggregation → persisted risk score → decision capture (feeds back as label) → periodic export of `decisions` + `stage_results` for offline evaluation/retraining.

## 11. Evaluation Architecture — Data Provenance Is Explicit Everywhere

This is the section most vulnerable to overclaiming, so it is deliberately strict.

| Data type | What it is | What it's used for | What it must never be used for |
|---|---|---|---|
| **Public benchmark data** | Existing general-purpose AI-image/deepfake detection benchmarks | Validating/selecting the *manipulation-detection sub-component only* | Standing in for fraud labels, or for any claim about end-to-end system accuracy |
| **Custom (real) data** | Anonymized historical merchant return claims with known outcomes, *if and when a merchant partner provides them* | Eventually calibrating the aggregator and contextual model | Assumed to exist for this hackathon — treat as Phase 3, not available now |
| **Synthetic data** | Team-constructed corpus: real catalog product photos + (a) undamaged originals, (b) manually/programmatically edited "damage," (c) AI-inpainted edits, (d) fully AI-generated images, (e) deliberately reused images across synthetic "claims," (f) deliberately mismatched SKU/claim pairs | **Primary dataset for all development, demo, and reported metrics** | Never described as representative of real-world fraud rates |
| **Held-out test data** | A synthetic subset (and any hand-built adversarial edge cases) frozen before threshold-tuning begins | Final reported numbers only | Never touched during development/tuning |

**How we report results:** every metric we show judges is labeled with its dataset column above (e.g., "reuse-detection recall@k, measured on our held-out synthetic set, n=X"). We do not report a single end-to-end "accuracy" number, because there is no ground-truth fraud rate to measure it against.

**End-to-end evaluation without real labels:** a hand-authored **scenario test suite** — e.g., "Scenario 7: same photo submitted for two different claims 3 weeks apart" with a known intended tier — checks whether the system's tier matches the scenario author's intent. This is honest: it tests "does the pipeline do what we designed it to do," not "does it generalize to real fraud," and we say so explicitly in any demo.

**Feedback loop (post-MVP):** `decisions` table accumulates reviewer-confirmed outcomes over time; once enough volume exists, this becomes the first real label source for calibrating the aggregator and the contextual-risk model, with drift monitoring before any retraining is trusted.

## 12. Financial Model

Deterministic, not learned, and explicitly presented as a *methodology* with adjustable inputs rather than a fixed claimed number:

```
estimated_fraud_exposure(claim) = claim_value × P(fraud | risk_tier)
estimated_false_decline_cost(claim) = claim_value × P(legitimate | risk_tier) × customer_lifetime_value_weight
```

`P(fraud | risk_tier)` starts as a merchant-configurable assumption (we do not have a validated base rate) and is replaced by an empirical estimate only once `decisions` data exists to calibrate it. Every dashboard figure shows this is an *estimate range under stated assumptions*, never a bare number presented as fact.

## 13. Security / Privacy

- Evidence images may capture private environments (a customer's home) — encrypt at rest, restrict access by role, define a retention/deletion policy.
- Strict merchant data isolation (row-level security); no cross-merchant data pooling without explicit, separately-designed consent flow (kept out of MVP entirely).
- Do not expose scoring weights/thresholds externally — prevents fraudsters from probing the boundary.
- Rate-limit evidence resubmission per claim/customer to blunt trial-and-error gaming.
- VLM calls: send only the minimum necessary crop/context, log prompts/responses for audit, never send full customer PII beyond what's needed for the structured task.

## 14. Deployment Architecture

- **Hackathon demo:** Docker Compose — API container, Postgres+pgvector container, frontend container, object storage as a local volume (or MinIO container).
- **Future path (documented, not built):** containers behind a managed Postgres + managed object storage, task queue for pipeline fan-out at real volume, model-serving separated from the API for the embedding/VLM stages. We explicitly avoid building this now — it's premature for a hackathon and would cost implementation time better spent on the pipeline itself.

## 15. Repository Structure

```
/backend
  /api            - FastAPI routes (claims, evidence, decisions, reports)
  /pipeline       - orchestrator + one module per stage (1-10)
  /ml             - model wrappers (embeddings, forensic checks, VLM client)
  /db             - schema/migrations
/frontend
  /app            - queue, claim detail, dashboard views
/data
  /synthetic_generation  - scripts/notes for building the synthetic corpus
  /eval                  - scenario test suite, held-out set, eval reports
  /schemas               - stage I/O contracts (StageResult, etc.)
/infra
  docker-compose.yml
/docs
  ARCHITECTURE.md (this file), ADRs as decisions are made
```

## 16. Implementation Phases

- **Phase 0 (done by this document):** spec, schema, stage contracts.
- **Phase 1 — Minimum MVP:** ingestion, ELA + metadata manipulation checks, pHash reuse, rule-based aggregation, template explanation, basic queue UI, static financial estimate, synthetic demo set.
- **Phase 2 — Strong MVP:** embedding-based reuse + SKU verification (pgvector), VLM-assisted consistency check, contextual rules/GBM, richer explanation, decision capture wired to a label store, first evaluation report on held-out synthetic data.
- **Phase 3 — Stretch:** calibrated meta-aggregation model from accumulated decisions, active-learning loop, video evidence, cross-merchant reuse detection (privacy-preserving), adversarial robustness testing, merchant-configurable policy UI, real merchant data pilot.

## 17. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| No real fraud dataset available | Synthetic corpus with known-by-construction labels + honest, dataset-labeled reporting; real-data pilot deferred to Phase 3 |
| AI-detection is an adversarial, decaying signal | Never the sole signal; ensemble + explicit "indeterminate" state rather than a single confident classifier |
| False positives harm legitimate customers | Human-in-the-loop by design; no auto-deny in MVP; appeals implicit in manual-review path |
| Legal/liability exposure from automated denial | Product framed as decision support with full audit trail, not an autonomous decision system |
| VLM cost/latency at scale | Used only on two stages, only in ambiguous score bands, with caching and constrained output schemas |
| Fairness/bias in contextual risk features | Feature list reviewed for protected-class proxies before any model training |
| Overclaiming metrics to judges/stakeholders | Every reported number is labeled with its data provenance (Section 11); no single "accuracy" claim without that label |
| Fraudsters reverse-engineering thresholds | Thresholds/weights never exposed externally; resubmission rate-limited |

---

## 18. MVP Tiers

### A. MINIMUM MVP
- Evidence ingestion + EXIF/metadata extraction
- Manipulation flag: ELA + metadata-consistency checks only (no pretrained detector dependency required)
- Reuse detection: perceptual hash (pHash) only
- SKU/consistency/contextual stages: rule-based stand-ins (documented as placeholders, not modeled)
- Risk aggregation: transparent weighted sum, weights hard-coded and shown in the UI
- Explanation: template-based, no LLM
- Reviewer queue UI: list + score + flags + approve/deny
- Static financial-impact formula with a clearly labeled assumed fraud-rate range
- Synthetic demo dataset: ~50–100 hand/script-built images covering originals, recycled, and mismatched-SKU cases

### B. STRONG MVP
- Adds: CLIP/SigLIP embedding similarity for reuse and SKU verification (pgvector)
- Adds: VLM-assisted claim/evidence consistency check with a constrained damage taxonomy
- Adds: contextual risk features (return velocity, account age) via rules or a small trained model if synthetic-with-labels volume allows
- Adds: decision capture wired to a real label store for future calibration
- Adds: a first evaluation report — per-stage precision/recall on the held-out synthetic set, plus scenario-suite pass rate, each explicitly labeled by data provenance
- Adds: fuller explanation object citing specific evidence (e.g., matched historical claim ID, specific mismatch)

### C. STRETCH FEATURES
- Video evidence support
- Cross-merchant/privacy-preserving reuse detection
- Calibrated meta-aggregation model trained on accumulated reviewer decisions
- Active-learning labeling loop
- Adversarial robustness test suite for the manipulation detector
- Merchant-configurable policy/threshold UI
- Real merchant data pilot with a live decision-outcome feedback loop
