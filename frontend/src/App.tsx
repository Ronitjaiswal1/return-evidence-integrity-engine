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
          Phase 2C. Four real evidence-integrity signals are implemented: a baseline evidence
          quality check, plus three of ARCHITECTURE.md's four named signals -- evidence reuse,
          product/SKU consistency, and claim/evidence consistency. AI-manipulation detection
          (Signal 1), risk aggregation, and the combined Evidence Integrity Score are future work.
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
