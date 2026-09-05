import { useState } from "react";
import ClaimDetail from "./components/ClaimDetail";
import Dashboard from "./components/Dashboard";

export default function App() {
  const [selectedClaimId, setSelectedClaimId] = useState<string | null>(null);
  const [dashboardKey, setDashboardKey] = useState(0);

  return (
    <div className="app-shell">
      <header className="app-header">
        <h1>Return Evidence Integrity Engine</h1>
        <p className="app-subtitle">
          Phase 2B. Three real evidence-integrity signals are implemented (evidence quality,
          evidence reuse, and product/SKU consistency against a demo catalog); manipulation
          detection, claim/evidence consistency, and the combined Evidence Integrity Score
          described in ARCHITECTURE.md are future work.
        </p>
      </header>
      <main>
        {selectedClaimId ? (
          <ClaimDetail
            claimId={selectedClaimId}
            onBack={() => {
              setSelectedClaimId(null);
              setDashboardKey((key) => key + 1);
            }}
          />
        ) : (
          <Dashboard key={dashboardKey} onSelectClaim={setSelectedClaimId} />
        )}
      </main>
    </div>
  );
}
