"""
Merchant economics configuration -- Phase 2F.

Every parameter below carries a `category` (OBSERVED / ASSUMPTION /
CALCULATED -- see `ParameterCategory`) and a plain-language `rationale`.
This project has no real merchant operations-cost data and no real
fraud-outcome ground truth (see ARCHITECTURE.md Section 11) -- every
parameter here is therefore an ASSUMPTION, explicitly marked "DEMO
ASSUMPTION," never presented as a measured fact. See the package
`__init__.py` docstring for the broader framing.

*** THE EVIDENCE INTEGRITY SCORE IS NOT A FRAUD PROBABILITY. *** This module
never derives a "fraud_probability" from it. `avoidable_loss_rate_by_tier`
below is a separate, explicitly-labeled ECONOMIC MODELING ASSUMPTION about
how much of a risk tier's exposure a review/hold action is assumed to catch
-- not a statement about how likely any specific customer committed fraud.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass

from app.aggregation.schema import RiskTier


class ParameterCategory(str, enum.Enum):
    OBSERVED = "OBSERVED"  # measured from real operations/outcome data -- none exists yet in this project
    ASSUMPTION = "ASSUMPTION"  # a stated modeling assumption, not measured
    CALCULATED = "CALCULATED"  # derived deterministically from other parameters/inputs, not itself a new assumption


@dataclass(frozen=True)
class EconomicParameter:
    name: str
    value: float
    category: ParameterCategory
    rationale: str


@dataclass(frozen=True)
class EconomicsConfig:
    version: str
    manual_review_cost_inr: EconomicParameter
    false_positive_cost_inr: EconomicParameter
    # One EconomicParameter per RiskTier -- see ARCHITECTURE.md Section 1.2's
    # three tiers. Every tier is represented explicitly; there is no default
    # fallback for a missing tier, so a new RiskTier value must add an entry
    # here deliberately rather than silently falling back to a guessed rate.
    avoidable_loss_rate_by_tier: dict[RiskTier, EconomicParameter]

    def loss_rate_for_tier(self, tier: RiskTier) -> EconomicParameter:
        return self.avoidable_loss_rate_by_tier[tier]


# --- The locked, current configuration ------------------------------------
#
# "DEMO ASSUMPTION" everywhere below: no real merchant provided operating
# costs or real fraud-outcome data to this project. These values are
# plausible, order-of-magnitude placeholders chosen to produce a coherent,
# explainable worked example (matching the task brief's own: ₹5,000
# exposure -> ₹2,500 expected avoidable loss at a 0.50 HIGH-tier rate, ₹40
# review cost) -- NOT a validated economic model. Replacing them with real
# merchant-calibrated figures is explicitly future work (see TODO.md).
ECONOMICS_V1 = EconomicsConfig(
    version="economics-v1",
    manual_review_cost_inr=EconomicParameter(
        name="manual_review_cost_inr",
        value=40.0,
        category=ParameterCategory.ASSUMPTION,
        rationale=(
            "DEMO ASSUMPTION. No real merchant reviewer-operations cost data exists for this "
            "project. ₹40 is a placeholder for a reviewer's time to inspect one claim's evidence "
            "(order-of-magnitude: a few minutes at a modest loaded cost-per-minute), matching this "
            "phase's own worked example. Applied once per claim routed to MANUAL_REVIEW or "
            "HOLD_REQUEST_ADDITIONAL_EVIDENCE; never charged for AUTO_APPROVE, since no review "
            "actually happens in that case."
        ),
    ),
    false_positive_cost_inr=EconomicParameter(
        name="false_positive_cost_inr",
        value=150.0,
        category=ParameterCategory.ASSUMPTION,
        rationale=(
            "DEMO ASSUMPTION. Represents the estimated cost of unnecessarily escalating a "
            "legitimate customer's claim to review/hold -- delayed refund, extra customer-support "
            "contact, and customer-relationship friction. No real measurement of this cost exists "
            "for this project; it is an order-of-magnitude placeholder, not a validated figure. See "
            "`app.economics.calculator` for how this combines with a tier's own loss-rate assumption "
            "to estimate the EXPECTED (not certain) false-positive cost of a review/hold decision."
        ),
    ),
    avoidable_loss_rate_by_tier={
        RiskTier.LOW: EconomicParameter(
            name="low_risk_avoidable_loss_rate",
            value=0.02,
            category=ParameterCategory.ASSUMPTION,
            rationale=(
                "DEMO ASSUMPTION, not a measured fraud rate. LOW tier means the evidence-integrity "
                "signals show no material concern (see aggregation-v1); this rate models a small "
                "residual exposure assumed to exist even for auto-approved claims, reflecting that "
                "this system's five signals are not exhaustive. Deliberately small but non-zero -- an "
                "assumption of exactly 0% would overstate this system's certainty."
            ),
        ),
        RiskTier.MEDIUM: EconomicParameter(
            name="medium_risk_avoidable_loss_rate",
            value=0.20,
            category=ParameterCategory.ASSUMPTION,
            rationale=(
                "DEMO ASSUMPTION, not a measured fraud rate. MEDIUM tier means one or more signals "
                "were ambiguous or moderately concerning; this rate models a moderate share of this "
                "tier's exposure as avoidable through manual review -- well below HIGH tier's assumed "
                "rate, consistent with the aggregator's own design intent that MEDIUM evidence is "
                "less concerning than HIGH."
            ),
        ),
        RiskTier.HIGH: EconomicParameter(
            name="high_risk_avoidable_loss_rate",
            value=0.50,
            category=ParameterCategory.ASSUMPTION,
            rationale=(
                "DEMO ASSUMPTION, not a measured fraud rate. HIGH tier means strong or multiple "
                "concerning signals; this rate models roughly half of this tier's exposure as "
                "avoidable through holding the claim and requesting additional evidence -- matching "
                "this phase's own worked example (₹5,000 exposure -> ₹2,500 expected avoidable "
                "loss). This is an economic modeling assumption, never a fraud-probability estimate "
                "-- see this module's docstring."
            ),
        ),
    },
)
