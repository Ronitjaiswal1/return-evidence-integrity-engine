import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "../api/client";
import type { AnalysisReport, ClaimDetail as ClaimDetailType, RiskAssessment } from "../types";
import AnalysisResultView from "./AnalysisResultView";
import ErrorBanner from "./ErrorBanner";
import EvidenceUpload from "./EvidenceUpload";
import LoadingSpinner from "./LoadingSpinner";
import RiskAssessmentView from "./RiskAssessmentView";

interface Props {
  claimId: string;
  onBack: () => void;
}

type AnalysisState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "done"; report: AnalysisReport }
  | { phase: "error"; message: string };

export default function ClaimDetail({ claimId, onBack }: Props) {
  const [claim, setClaim] = useState<ClaimDetailType | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [analysisByEvidence, setAnalysisByEvidence] = useState<Record<string, AnalysisState>>({});
  const [riskByEvidence, setRiskByEvidence] = useState<Record<string, RiskAssessment>>({});

  const fetchRiskAssessment = useCallback(
    (evidenceId: string) => {
      api
        .getRiskAssessment(claimId, evidenceId)
        .then((assessment) => {
          setRiskByEvidence((prev) => ({ ...prev, [evidenceId]: assessment }));
        })
        .catch(() => {
          // No analysis has been run yet for this evidence -- expected, not an error.
        });
    },
    [claimId],
  );

  const load = useCallback(() => {
    setError(null);
    api
      .getClaim(claimId)
      .then((detail) => {
        setClaim(detail);
        detail.evidence.forEach((evidence) => {
          api
            .getAnalysis(claimId, evidence.id)
            .then((report) => {
              setAnalysisByEvidence((prev) => ({ ...prev, [evidence.id]: { phase: "done", report } }));
              fetchRiskAssessment(evidence.id);
            })
            .catch(() => {
              // No analysis has been run yet for this evidence -- expected, not an error.
            });
        });
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load claim."));
  }, [claimId, fetchRiskAssessment]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleAnalyze(evidenceId: string) {
    setAnalysisByEvidence((prev) => ({ ...prev, [evidenceId]: { phase: "loading" } }));
    try {
      const report = await api.runAnalysis(claimId, evidenceId);
      setAnalysisByEvidence((prev) => ({ ...prev, [evidenceId]: { phase: "done", report } }));
      fetchRiskAssessment(evidenceId);
    } catch (err) {
      setAnalysisByEvidence((prev) => ({
        ...prev,
        [evidenceId]: {
          phase: "error",
          message: err instanceof ApiError ? err.message : "Analysis failed.",
        },
      }));
    }
  }

  if (error) {
    return <ErrorBanner message={error} onRetry={load} />;
  }
  if (!claim) {
    return <LoadingSpinner label="Loading claim..." />;
  }

  return (
    <section>
      <button type="button" className="link-button" onClick={onBack}>
        &larr; Back to dashboard
      </button>
      <h2>Claim {claim.order_reference}</h2>
      <dl className="claim-meta">
        <div>
          <dt>Status</dt>
          <dd>{claim.status}</dd>
        </div>
        <div>
          <dt>Reason</dt>
          <dd>{claim.claim_reason_category}</dd>
        </div>
        {claim.claim_reason_text && (
          <div>
            <dt>Details</dt>
            <dd>{claim.claim_reason_text}</dd>
          </div>
        )}
        <div>
          <dt>Product / SKU</dt>
          <dd>{claim.product_sku ?? "Not set"}</dd>
        </div>
        <div>
          <dt>Claim value</dt>
          <dd>{claim.claim_value_inr === null ? "Not set" : `₹${claim.claim_value_inr.toLocaleString("en-IN")}`}</dd>
        </div>
      </dl>

      <EvidenceUpload claimId={claimId} onUploaded={load} />

      <h3>Evidence</h3>
      {claim.evidence.length === 0 && <p className="empty-state">No evidence uploaded yet.</p>}
      <ul className="evidence-list">
        {claim.evidence.map((evidence) => (
          <li key={evidence.id} className="evidence-item">
            <img
              src={api.evidenceFileUrl(claimId, evidence.id)}
              alt={evidence.original_filename}
              className="evidence-thumb"
            />
            <div className="evidence-meta">
              <p>
                {evidence.original_filename} &middot; {evidence.width}x{evidence.height}px &middot;{" "}
                {(evidence.file_size_bytes / 1024).toFixed(0)} KB
              </p>
              <button
                type="button"
                onClick={() => handleAnalyze(evidence.id)}
                disabled={analysisByEvidence[evidence.id]?.phase === "loading"}
              >
                {analysisByEvidence[evidence.id]?.phase === "loading" ? "Analyzing..." : "Analyze"}
              </button>
              <AnalysisPanel
                state={analysisByEvidence[evidence.id]}
                riskAssessment={riskByEvidence[evidence.id]}
              />
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function AnalysisPanel({
  state,
  riskAssessment,
}: {
  state?: AnalysisState;
  riskAssessment?: RiskAssessment;
}) {
  if (!state || state.phase === "idle") {
    return null;
  }
  if (state.phase === "loading") {
    return <LoadingSpinner label="Running evidence-integrity signals..." />;
  }
  if (state.phase === "error") {
    return <ErrorBanner message={state.message} />;
  }
  return (
    <>
      {riskAssessment && <RiskAssessmentView assessment={riskAssessment} />}
      <AnalysisResultView report={state.report} />
    </>
  );
}
