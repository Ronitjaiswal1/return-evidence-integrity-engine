import { useEffect, useState } from "react";
import { ApiError, api } from "../api/client";
import type { Claim, Product } from "../types";
import ClaimForm from "./ClaimForm";
import DemoScenarios from "./DemoScenarios";
import ErrorBanner from "./ErrorBanner";
import LoadingSpinner from "./LoadingSpinner";

interface Props {
  onSelectClaim: (claimId: string) => void;
}

export default function Dashboard({ onSelectClaim }: Props) {
  const [claims, setClaims] = useState<Claim[] | null>(null);
  const [products, setProducts] = useState<Product[]>([]);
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
    // Catalog is static demo/development reference data (see
    // app/catalog/fixtures.py) -- loaded once, not tied to the claims
    // refresh cycle. A failure here degrades gracefully: the SKU picker in
    // ClaimForm just has no options rather than blocking claim creation.
    api.listCatalogProducts().then(setProducts).catch(() => setProducts([]));
  }, []);

  return (
    <section>
      <h2>Claims Dashboard</h2>
      <DemoScenarios onCompleted={onSelectClaim} />
      <ClaimForm
        products={products}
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
