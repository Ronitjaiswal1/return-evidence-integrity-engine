import { useState } from "react";
import ClaimDetail from "./components/ClaimDetail";
import Dashboard from "./components/Dashboard";
import BrowserRuntimeBanner from "./components/BrowserRuntimeBanner";
import { IS_BROWSER_RUNTIME } from "./api/client";

export default function App() {
  const [selectedClaimId, setSelectedClaimId] = useState<string | null>(null);
  const [dashboardKey, setDashboardKey] = useState(0);

  return (
    <div className="app-shell">
      <header className="app-header">
        <h1>Return Evidence Integrity Engine</h1>
        <p className="app-subtitle">
          Checks the photo a customer sends with a return claim. Five evidence-integrity signals
          (image quality, signs of editing, reused photos, wrong product, claim/photo mismatch) feed
          a transparent risk aggregator that gives an Evidence Integrity Score, a LOW/MEDIUM/HIGH
          risk tier and a recommended action, plus an estimate of the money at stake. It supports
          human review -- it never makes a fraud determination or an automated denial. All catalog
          data is demo data.
        </p>
      </header>
      {IS_BROWSER_RUNTIME && <BrowserRuntimeBanner />}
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
