# RISK_REGISTER.md — Return Evidence Integrity Engine

**Status:** Living document, created during Phase-0 audit. Update as risks materialize, are mitigated, or new ones are identified during implementation.

Each entry: **ID | Category | Description | Likelihood | Impact | Mitigation | Trigger to re-review**

---

## Scientific / Methodological Integrity

| ID | Description | Likelihood | Impact | Mitigation | Trigger to re-review |
|---|---|---|---|---|---|
| SCI-1 | A demo or doc conflates a GenImage-style public benchmark result with evidence that the fraud pipeline works | Medium (easy mistake to make under demo-prep pressure) | High — undermines the project's core scientific-credibility claim | Public data explicitly scoped to Signal 1 sanity-checking only, in writing, in `ARCHITECTURE.md` §11; any demo slide mentioning it must state the scope in the same breath | Any new doc/slide that cites a public dataset |
| SCI-2 | Test/held-out data gets used during signal tuning because the split wasn't frozen before tuning started | Medium | High — invalidates every reported metric | `IMPLEMENTATION_PLAN.md` Step 2 freezes the split before any signal code exists; Step 11 is the only step permitted to touch it | Any commit that reads the held-out file path outside the eval harness |
| SCI-3 | A metric is reported without stating which dataset it came from (public/custom/synthetic/held-out) | Medium | High — this is the exact failure mode the brief calls out by name | Every number, in code output and docs, is required to carry a provenance label; treated as a review checklist item, not a style preference | Any new metric added to a report or README |
| SCI-4 | A "demo result" is hard-coded or mocked to look like a live pipeline output under time pressure | Medium (classic hackathon shortcut) | High — direct violation of "never hard-code model results" | Demo script (`IMPLEMENTATION_PLAN.md` Step 13) requires every shown number to come from a live run on the shown input; code review checks for hard-coded return values in signal modules | Before any live demo/presentation |
| SCI-5 | Synthetic data gets described (even informally, in a demo aside) as representative of real fraud rates | Medium | High | Explicit language requirement everywhere synthetic data is discussed: "true by construction," not "true to reality" | Any new doc or verbal claim about the dataset |

## Data

| ID | Description | Likelihood | Impact | Mitigation | Trigger to re-review |
|---|---|---|---|---|---|
| DATA-1 | No real fraudulent-return dataset exists or is obtainable in the hackathon timeframe | Certain (already true) | Medium — expected and planned for, not a surprise | Entire evaluation strategy (`ARCHITECTURE.md` §11) is designed around this from the start; no step assumes real labels appear | N/A — accepted constraint |
| DATA-2 | The synthetic corpus is too small or too easy (all cases obviously fake/real) to produce a meaningful evaluation | Medium | Medium — weakens the credibility of Step 11's report | Deliberately include hard/ambiguous cases (subtle edits, legitimate-but-unusual photos) in the corpus, not just clean-cut examples | After Step 2's first corpus draft — sanity-check case difficulty before freezing the split |
| DATA-3 | Product catalog images for Signal 3 are too sparse/low-quality to be a fair test of SKU matching | Medium | Medium | Curate catalog images deliberately for Step 2 rather than scraping whatever is fastest; document known gaps | During Step 5 implementation |
| DATA-4 | Evidence images contain real personal/private content if any real-world data is ever introduced | Low for hackathon (synthetic only), high if a real pilot happens | High | Real data explicitly deferred to a later, separately-designed phase (`ARCHITECTURE.md` §3, §11) with its own privacy review — not attempted in this build | Only if/when real merchant data is proposed |

## Model / Signal Behavior

| ID | Description | Likelihood | Impact | Mitigation | Trigger to re-review |
|---|---|---|---|---|---|
| MODEL-1 | Manipulation detection is adversarially evadable and will decay over time as generation models improve | Certain, ongoing | Medium (expected, designed around) | Never the sole signal; ensemble approach; explicit `indeterminate` state rather than false confidence | Ongoing — revisit detector choice periodically, not a one-time decision |
| MODEL-2 | A failed or low-confidence signal gets silently treated as "clean" due to a coding bug (e.g., missing null-check defaults a score to 0 = low risk) | Medium — this is a natural bug shape, not a hypothetical | High — this is the single most dangerous defect class in this system | Every signal module returns confidence explicitly; aggregator design and a dedicated test (Step 7 gate) verify failures widen uncertainty, not collapse to "safe" | Code review of every signal module and the aggregator |
| MODEL-3 | VLM hallucination on Signal 3/4 produces a confident-sounding but wrong structured output | Medium | Medium | Constrained output schema (fixed taxonomy/attributes, not free text); low agreement with other signals is visible in the explanation, not hidden | During Signal 3/4 implementation and eval |
| MODEL-4 | False positives (legitimate customers flagged) are undercounted because the eval only reports recall/precision on fraud-like cases | Medium | High — brief explicitly flags this as a first-class concern | Held-out set includes legitimate-claim cases by design; false-positive rate is a required, not optional, line in every eval report (Step 11) | Any eval report that omits a false-positive figure fails review |

## Evidence Reuse Signal (Phase 2A)

| ID | Description | Likelihood | Impact | Mitigation | Trigger to re-review |
|---|---|---|---|---|---|
| REUSE-1 | pHash is defeated by transformations beyond resize/recompression -- cropping, rotation, mirroring, a watermark/logo overlay, or a heavy color filter can push the Hamming distance well past the reuse thresholds even though the underlying photo is the same | High for cropping/rotation specifically (untested by this phase's fixtures); the current test suite only validates resize and JPEG recompression robustness | Medium — a missed match is a false negative, not a false accusation, so the defensive posture holds, but it does undercut the signal's usefulness | Documented explicitly as a known gap in `TODO.md`/README; the embedding-based upgrade planned for Phase 2B (`ARCHITECTURE.md` §5.2) is specifically chosen because embeddings are far more robust to these transformations than a pixel-grid DCT hash | Before claiming the reuse signal is "robust" in any demo; before Phase 2B embedding work starts |
| REUSE-2 | Legitimate repeated product photos (e.g. a manufacturer's stock image, or a customer's own multiple photos of the same item within one claim) trigger `POSSIBLE_REUSE`/`HIGH_SIMILARITY_REUSE` with no actual reuse-across-claims occurring | Medium-High -- explicitly anticipated, not hypothetical | Medium — mitigated by design (see Mitigation), but could still erode reviewer trust if not clearly explained | The signal's `raw_signals.matched_same_claim` flag and explanation text distinguish same-claim from cross-claim matches; explanation language always says "may indicate reuse... does not establish wrongdoing" rather than asserting reuse; the signal was deliberately NOT special-cased to suppress same-claim matches (see `app/services/analysis_service.py` docstring), since same-claim reuse of another *customer's* claim is itself a legitimate detection target -- the risk is in interpretation, not detection, and interpretation is a reviewer/aggregator job, not this signal's | Once real usage data exists, check the actual same-claim vs. cross-claim match rate to see if this needs a UI-level (not detection-level) adjustment |
| REUSE-3 | The distance thresholds (5 / 12 bits out of 64) are an engineering baseline picked from general pHash convention, not validated against this project's actual evidence distribution or any real fraud outcome | Certain (already true, by design) | Medium — could mean either over- or under-flagging relative to what real data would justify | Explicitly documented as unvalidated in `app/config.py`, `ARCHITECTURE.md` §11, and every signal explanation string; no metric derived from these thresholds is ever reported as validated | Immediately upon any real evaluation data becoming available (`IMPLEMENTATION_PLAN.md` Step 11) |
| REUSE-4 | Cross-claim similarity comparison reveals information about one customer's claim to a reviewer investigating a different customer's claim (e.g., "this matches evidence on claim X") | Medium — inherent to how reuse detection has to work | Medium — no merchant/tenant isolation exists yet (Phase 1/2A), so this currently also crosses tenant boundaries, not just customer boundaries within one merchant | Match metadata is deliberately minimal: `matched_evidence_id` and `matched_claim_id` only -- no customer name, no original filename, no file path, no other claim details are exposed by this signal (see `app/signals/base.PriorEvidenceRecord` and the "no internal paths leaked" test) | Before any multi-tenant/authentication work ships -- reuse comparisons will need to be scoped to stay within one merchant's data at that point, not system-wide as they are now |
| REUSE-5 | A reviewer (or a future automated aggregator) over-weights a `HIGH_SIMILARITY_REUSE` result into treating it as proof of fraud, contrary to the signal's own stated purpose | Medium — this is a human/process risk, not a code risk | High — would violate the "strictly defensive" constraint at the product level even though the signal itself never makes the claim | Every status/explanation combination was tested to never contain forbidden phrases ("fraud detected", "fraud probability", "customer = fraudster" -- see `test_evidence_reuse_signal.py`); UI copy explicitly states "not that the customer has done anything wrong"; enforcement beyond this is a Phase 2B+ aggregator/policy concern, tracked in PROD-1 | Any change to the frontend copy or to how a future aggregator consumes this signal's status |

## Product / Decision Policy

| ID | Description | Likelihood | Impact | Mitigation | Trigger to re-review |
|---|---|---|---|---|---|
| PROD-1 | Scope creep toward autonomous denial (e.g., "just auto-reject HIGH tier to save reviewer time") | Medium under time pressure | High — violates the strictly-defensive constraint at the root of the product | HIGH tier is hard-defined as "HOLD / REQUEST ADDITIONAL EVIDENCE," never "DENY," in `ARCHITECTURE.md` §1.2; any proposal to change this requires explicit, separate sign-off | Any feature request touching the action-mapping logic |
| PROD-2 | Reviewers rubber-stamp the recommended action without engaging (queue fatigue), degrading the human-in-the-loop safeguard | Low within hackathon demo scope, real risk at production scale | Medium | Out of scope to fully solve in this build; flagged here so it isn't forgotten if the project continues past the hackathon | If/when a real reviewer workflow is built |
| PROD-3 | Merchants configure `P(fraud | tier)` or thresholds to numbers that make the exposure figures misleading | Low in hackathon (single demo merchant) | Medium | Every exposure figure shows its assumption inline (`ARCHITECTURE.md` §12); not silently trusted as fact | If merchant-configurable thresholds are built (Phase 3) |

## Security / Privacy

| ID | Description | Likelihood | Impact | Mitigation | Trigger to re-review |
|---|---|---|---|---|---|
| SEC-1 | Scoring weights/thresholds leak via an API response, letting a fraudster learn the detection boundary | Medium if not enforced from the first endpoint | High | Explicit rule: weights/thresholds never appear in any response body (`ARCHITECTURE.md` §9, §13); checked in API schema review | Any new endpoint or response field |
| SEC-2 | Unvalidated file uploads (type/size) on the evidence ingestion endpoint | Medium — the most common concrete vulnerability in this feature shape | High | File validation built into Step 0/Step 10, not deferred | First evidence-upload endpoint implementation |
| SEC-3 | A secret (VLM API key) gets committed to git | Medium under hackathon time pressure | High | `.env.example` + `.gitignore` set up in Step 0, before any key is ever used; pre-commit check recommended | Every commit touching config/env files |
| SEC-4 | Cross-merchant data leakage due to missing row-level isolation | Medium if isolation is retrofitted rather than designed in | High | Multi-tenancy built into the very first DB migration (`ARCHITECTURE.md` §8), not added later | First migration and every migration after |

## Engineering / Delivery

| ID | Description | Likelihood | Impact | Mitigation | Trigger to re-review |
|---|---|---|---|---|---|
| ENG-1 | Heavy ML dependencies (full `torch` + CLIP) slow down setup enough to eat hackathon time | Medium | Medium | Prefer `open_clip` or an ONNX-exported small embedding model, decided in Step 0/Step 1, not mid-build | Before Signal 2/3 implementation starts |
| ENG-2 | pgvector extension isn't available in the actual runtime environment used for the demo | Low–Medium | Medium | In-memory brute-force cosine-similarity fallback is a designed, not improvised, path (`ARCHITECTURE.md` §6) | Before Step 4/5 implementation, confirm pgvector availability |
| ENG-3 | No lockfiles committed, causing dependency drift between team members' machines mid-hackathon | Medium on a small team without process discipline | Medium | Lockfiles committed in Step 0 as a gate, not a nice-to-have | Immediately — Step 0 |
| ENG-4 | Team runs out of time before Step 11 (evaluation harness), and metrics get reported informally/anecdotally instead | Medium | High — this is exactly how SCI-3/SCI-4 happen in practice | Evaluation harness is pulled earlier in priority than the frontend (Step 11 before Step 12) precisely to avoid this | Ongoing — check progress against `IMPLEMENTATION_PLAN.md` order |

---

## Review cadence

This register should be revisited at the end of every implementation step in `IMPLEMENTATION_PLAN.md`, not just at the end of the project — several entries (SCI-2, MODEL-2, SEC-2/4) are only actually mitigated once the corresponding step's gate is verified, not merely once it's written down here.
