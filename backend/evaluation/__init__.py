"""
Evaluation protocol for the Return Evidence Integrity Engine -- Phase 2E-A.

This package is the scientifically disciplined evaluation FOUNDATION: a
small, hand-curated, deterministic scenario dataset (development + a frozen
holdout split), a reusable harness that runs every implemented signal
against it through the exact same service-layer code path the real API
uses, and a metrics/report layer that measures each signal against its own
documented, narrow claim -- never against "did the customer commit fraud."

*** ALL DATA IN THIS PACKAGE IS DEMO/SYNTHETIC, NOT REAL-WORLD FRAUD GROUND
TRUTH. *** See `schema.DataSource` and every module's docstring. No real,
labeled return-fraud dataset exists for this project (see `ARCHITECTURE.md`
Section 11 and `RISK_REGISTER.md`'s Scientific/Methodological Integrity
section) -- this package's scenarios are "true by construction" (we know
what we built each fixture to look like), never "true because it reflects
real customer behavior."

This phase deliberately does NOT implement risk aggregation, an Evidence
Integrity Score, LOW/MEDIUM/HIGH tiering, or the financial model -- see
`TODO.md` Phase 2E-B. The point of this phase is to freeze the evaluation
foundation *before* any of those thresholds get tuned, so that tuning (when
it happens) has something honest to be measured against.
"""
