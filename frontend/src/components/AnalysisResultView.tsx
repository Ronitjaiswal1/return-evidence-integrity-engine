import type { AnalysisResult } from "../types";

interface Props {
  result: AnalysisResult;
}

export default function AnalysisResultView({ result }: Props) {
  const hasScore = result.signal_status === "BASELINE_ONLY" && result.signal_value !== null;

  return (
    <div className="analysis-result" data-testid="analysis-result">
      <div className="analysis-banner">
        <strong>Current baseline signal only.</strong> This is the one evidence-quality check
        implemented so far. Manipulation detection, evidence-reuse detection, product/SKU
        consistency, and claim/evidence consistency (see ARCHITECTURE.md) are{" "}
        <strong>future signals, not yet implemented</strong> -- this result is not a fraud
        determination.
      </div>
      <dl className="analysis-fields">
        <div>
          <dt>Signal</dt>
          <dd>{result.signal_name}</dd>
        </div>
        <div>
          <dt>Status</dt>
          <dd className={`signal-status status-${result.signal_status.toLowerCase()}`}>
            {result.signal_status}
          </dd>
        </div>
        <div>
          <dt>Value</dt>
          <dd data-testid="signal-value">
            {hasScore ? result.signal_value!.toFixed(2) : "n/a -- insufficient data for a real score"}
          </dd>
        </div>
        <div className="analysis-explanation">
          <dt>Explanation</dt>
          <dd>{result.explanation}</dd>
        </div>
        <div>
          <dt>Analyzed at</dt>
          <dd>{new Date(result.analysis_timestamp).toLocaleString()}</dd>
        </div>
        <div>
          <dt>Model version</dt>
          <dd>{result.model_version}</dd>
        </div>
      </dl>
    </div>
  );
}
