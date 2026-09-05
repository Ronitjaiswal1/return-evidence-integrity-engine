import type { RiskAssessment } from "../types";

const TIER_LABELS: Record<string, string> = {
  LOW: "LOW",
  MEDIUM: "MEDIUM",
  HIGH: "HIGH",
};

const ACTION_LABELS: Record<string, string> = {
  AUTO_APPROVE: "AUTO APPROVE",
  MANUAL_REVIEW: "MANUAL REVIEW",
  HOLD_REQUEST_ADDITIONAL_EVIDENCE: "HOLD / REQUEST ADDITIONAL EVIDENCE",
};

function formatInr(value: number): string {
  return `₹${value.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

interface Props {
  assessment: RiskAssessment;
}

export default function RiskAssessmentView({ assessment }: Props) {
  const {
    evidence_integrity_score: score,
    risk_tier: tier,
    recommended_action: action,
    potential_exposure_inr: exposure,
    key_factors: keyFactors,
    insufficient_evidence_note: insufficientNote,
    aggregation_version: version,
  } = assessment;

  return (
    <div className="risk-assessment" data-testid="risk-assessment">
      <div className="risk-assessment-banner">
        This is an <strong>evidence-risk assessment</strong>, not a fraud determination. It
        identifies evidence that may need a closer look -- it never states that the customer has
        done anything wrong.
      </div>
      <div className="risk-assessment-summary">
        <div className="risk-score-block">
          <span className="risk-score-label">Evidence Integrity Score</span>
          <span className="risk-score-value" data-testid="risk-score">
            {score === null ? "unavailable" : `${score} / 100`}
          </span>
        </div>
        <div className="risk-tier-block">
          <span className="risk-score-label">Risk Tier</span>
          <span className={`risk-tier-badge risk-tier-${tier.toLowerCase()}`} data-testid="risk-tier">
            {TIER_LABELS[tier] ?? tier}
          </span>
        </div>
        <div className="risk-action-block">
          <span className="risk-score-label">Recommended Action</span>
          <span className="risk-action-value" data-testid="risk-action">
            {ACTION_LABELS[action] ?? action}
          </span>
        </div>
        <div className="risk-exposure-block">
          <span className="risk-score-label">Potential Merchant Exposure</span>
          <span className="risk-exposure-value" data-testid="risk-exposure">
            {exposure === null ? "Not available (no claim value on file)" : formatInr(exposure)}
          </span>
        </div>
      </div>

      {keyFactors.length > 0 && (
        <div className="risk-key-factors">
          <h5>Key factors</h5>
          <ul>
            {keyFactors.map((factor, index) => (
              <li key={index} className={`risk-factor-${factor.direction.toLowerCase()}`}>
                {factor.text}
              </li>
            ))}
          </ul>
        </div>
      )}

      {insufficientNote && (
        <p className="risk-insufficient-note" data-testid="risk-insufficient-note">
          {insufficientNote}
        </p>
      )}

      <p className="risk-assessment-meta">
        Aggregation version: {version}. This assessment identifies evidence requiring
        verification -- it does not establish customer fraud.
      </p>
    </div>
  );
}
