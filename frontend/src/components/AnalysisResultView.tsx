import type { AnalysisReport, AnalysisResult } from "../types";

// Friendly display names -- kept intentionally separate from signal_name
// (the stable machine-readable identifier the backend/tests key off of) so
// this mapping can grow without touching backend contracts.
const SIGNAL_LABELS: Record<string, string> = {
  baseline_evidence_quality: "Evidence quality",
  evidence_reuse: "Evidence reuse",
  sku_consistency: "Product / SKU Consistency",
  claim_evidence_consistency: "Claim / Evidence Consistency",
  digital_evidence_integrity: "Digital Evidence Integrity",
};

const STATUS_LABELS: Record<string, string> = {
  BASELINE_ONLY: "PASS",
  INSUFFICIENT_EVIDENCE: "INSUFFICIENT DATA",
  ERROR: "CHECK FAILED",
  NO_PRIOR_MATCH: "NO PRIOR MATCH",
  POSSIBLE_REUSE: "POSSIBLE REUSE",
  HIGH_SIMILARITY_REUSE: "HIGH SIMILARITY REUSE",
  SKU_MATCH: "SKU MATCH",
  SKU_REVIEW: "SKU REVIEW",
  SKU_MISMATCH: "SKU MISMATCH",
  CLAIM_CONSISTENT: "CLAIM CONSISTENT",
  CLAIM_REVIEW: "CLAIM REVIEW",
  CLAIM_EVIDENCE_MISMATCH: "CLAIM EVIDENCE MISMATCH",
  NO_INTEGRITY_CONCERN: "NO INTEGRITY CONCERN",
  INTEGRITY_REVIEW: "INTEGRITY REVIEW",
  MANIPULATION_INDICATORS: "MANIPULATION INDICATORS",
};

const VALUE_LABELS: Record<string, string> = {
  baseline_evidence_quality: "Quality score",
  evidence_reuse: "Similarity score",
  sku_consistency: "Similarity",
  claim_evidence_consistency: "Supporting similarity",
  digital_evidence_integrity: "Concern score",
};

// "DAMAGED_PRODUCT" -> "Damaged Product"
function friendlyClaimCategory(category: string): string {
  return category
    .toLowerCase()
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

function friendlyLabel(signalName: string): string {
  return SIGNAL_LABELS[signalName] ?? signalName;
}

function friendlyStatus(status: string): string {
  return STATUS_LABELS[status] ?? status;
}

interface Props {
  report: AnalysisReport;
}

export default function AnalysisResultView({ report }: Props) {
  return (
    <div className="analysis-result" data-testid="analysis-result">
      <h4>Evidence Integrity Signals</h4>
      <div className="analysis-banner">
        These are individual evidence-integrity signals shown separately. Neither signal, alone or
        combined, is a fraud determination, and there is no combined risk score yet -- a future
        risk aggregator will combine multiple signals into an overall assessment (see
        ARCHITECTURE.md). A flagged signal means <strong>this requires a closer look</strong>, not
        that the customer has done anything wrong.
      </div>
      <ul className="signal-list">
        {report.signals.map((signal) => (
          <SignalCard key={signal.id} signal={signal} />
        ))}
      </ul>
    </div>
  );
}

function SignalCard({ signal }: { signal: AnalysisResult }) {
  const hasValue = signal.signal_value !== null;
  const claimedSku = signal.raw_signals["claimed_sku"];
  const claimCategory = signal.raw_signals["claim_category"];

  return (
    <li className="signal-card" data-testid={`signal-card-${signal.signal_name}`}>
      <div className="signal-card-header">
        <span className="signal-card-name">{friendlyLabel(signal.signal_name)}</span>
        <span className={`signal-status status-${signal.signal_status.toLowerCase()}`}>
          {friendlyStatus(signal.signal_status)}
        </span>
      </div>
      {signal.signal_name === "sku_consistency" && typeof claimedSku === "string" && (
        <p className="signal-card-sku" data-testid="signal-claimed-sku">
          <strong>SKU: </strong>
          {claimedSku}
        </p>
      )}
      {signal.signal_name === "claim_evidence_consistency" && typeof claimCategory === "string" && (
        <p className="signal-card-sku" data-testid="signal-claim-category">
          <strong>Claim: </strong>
          {friendlyClaimCategory(claimCategory)}
        </p>
      )}
      {hasValue && (
        <p className="signal-card-value" data-testid={`signal-value-${signal.signal_name}`}>
          {VALUE_LABELS[signal.signal_name] ?? "Value"}: {signal.signal_value!.toFixed(2)}
        </p>
      )}
      <p className="signal-card-explanation">
        <strong>Explanation: </strong>
        {signal.explanation}
      </p>
      <p className="signal-card-meta">
        {new Date(signal.analysis_timestamp).toLocaleString()} &middot; {signal.model_version}
      </p>
    </li>
  );
}
