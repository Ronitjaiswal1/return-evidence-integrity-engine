"""
Merchant economics layer -- Phase 2F.

Translates the risk aggregator's output (`RiskTier`, `RecommendedAction`,
`potential_exposure_inr` -- see app.aggregation) into a decision-support
estimate of merchant financial impact: expected avoidable loss, the cost of
review, the cost of a false-positive escalation, expected net savings, and
ROI where meaningful.

*** THIS IS A DECISION-SUPPORT MODEL, NOT A GUARANTEE OF SAVINGS. ***

*** THE EVIDENCE INTEGRITY SCORE IS NOT A FRAUD PROBABILITY, AND THIS
MODULE NEVER TREATS IT AS ONE. *** No code path here computes or exposes a
"fraud_probability". Where a probability-like factor is needed for economic
modeling, it is a separate, explicitly-labeled ECONOMIC ASSUMPTION (see
`config.py`'s `estimated_avoidable_loss_rate_by_tier`) -- an assumption
about how much of a tier's exposure a review/hold action is modeled to
catch, not a statement about any individual customer's likelihood of fraud.

Every input parameter is categorized as OBSERVED, ASSUMPTION, or CALCULATED
(see `config.ParameterCategory`) -- this project has no real merchant
operations-cost data or real fraud-outcome data, so every parameter today is
an ASSUMPTION, explicitly labeled "DEMO ASSUMPTION" until replaced by real
merchant-calibrated data (see TODO.md's Phase 2F "future work" list).

Deliberately separate from `app.aggregation`: risk calibration (which
signals mean what, and how they combine into a score/tier) and economic
assumptions (what a tier is modeled to cost/save) are two independent
concerns with two independent, separately-documented sets of constants --
see RISK_REGISTER.md's economics entries for why conflating them would be a
methodological risk, not just a code-organization preference.
"""
