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
          Phase 2F. Five real evidence-integrity signals feed a transparent risk aggregator that
          computes an Evidence Integrity Score, a LOW/MEDIUM/HIGH risk tier, and a recommended
          action; a merchant-economics layer then estimates potential exposure and expected net
          savings under stated demo assumptions. This is an evidence-risk assessment to support
          human review -- never a fraud determination, and never an automated denial.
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
