import { useEffect, useState } from "react";
import { ApiError, api } from "../api/client";
import type { Claim } from "../types";
import ClaimForm from "./ClaimForm";
import ErrorBanner from "./ErrorBanner";
import LoadingSpinner from "./LoadingSpinner";

interface Props {
  onSelectClaim: (claimId: string) => void;
}

export default function Dashboard({ onSelectClaim }: Props) {
  const [claims, setClaims] = useState<Claim[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  function loadClaims() {
    setError(null);
    api
      .listClaims()
      .then(setClaims)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load claims."));
  }

  useEffect(() => {
    loadClaims();
  }, []);

  return (
    <section>
      <h2>Claims Dashboard</h2>
      <ClaimForm
        onCreated={(claim) => {
          loadClaims();
          onSelectClaim(claim.id);
        }}
      />

      {error && <ErrorBanner message={error} onRetry={loadClaims} />}
      {claims === null && !error && <LoadingSpinner label="Loading claims..." />}
      {claims && claims.length === 0 && (
        <p className="empty-state">No claims yet. Create one above to get started.</p>
      )}
      {claims && claims.length > 0 && (
        <ul className="claim-list" data-testid="claim-list">
          {claims.map((claim) => (
            <li key={claim.id}>
              <button
                type="button"
                className="claim-list-item"
                onClick={() => onSelectClaim(claim.id)}
              >
                <span className="claim-ref">{claim.order_reference}</span>
                <span className="claim-reason">{claim.claim_reason_category}</span>
                <span className={`claim-status status-${claim.status.toLowerCase()}`}>
                  {claim.status}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
