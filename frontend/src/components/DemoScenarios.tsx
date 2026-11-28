import { useState } from "react";
import { ApiError, api } from "../api/client";
import { DEMO_SCENARIOS, type DemoScenario } from "../demoScenarios";
import ErrorBanner from "./ErrorBanner";

interface Props {
  onCompleted: (claimId: string) => void;
}

type Step = "claim" | "photo" | "upload" | "analyze";

const STEP_LABEL: Record<Step, string> = {
  claim: "Creating claim...",
  photo: "Fetching demo photo...",
  upload: "Uploading evidence...",
  analyze: "Running 5 signals...",
};

/**
 * One-click versions of the README's three demo scenarios: each runs the
 * real pipeline end to end (create claim -> upload photo -> analyze), then
 * opens the claim so the result shows exactly as a manual run would.
 */
export default function DemoScenarios({ onCompleted }: Props) {
  const [running, setRunning] = useState<{ id: string; step: Step } | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(scenario: DemoScenario) {
    setError(null);
    try {
      setRunning({ id: scenario.id, step: "claim" });
      const claim = await api.createClaim({
        order_reference: `DEMO-${scenario.id.toUpperCase()}-${Date.now().toString(36).toUpperCase()}`,
        claim_reason_category: scenario.reason,
        claim_reason_text: scenario.story,
        product_sku: scenario.claimedSku,
        claim_value_inr: scenario.claimValueInr,
      });

      setRunning({ id: scenario.id, step: "photo" });
      const photo = await api.fetchReferenceImage(scenario.evidenceSku, scenario.evidenceMaxDimension);

      setRunning({ id: scenario.id, step: "upload" });
      const evidence = await api.uploadEvidence(claim.id, photo);

      setRunning({ id: scenario.id, step: "analyze" });
      await api.runAnalysis(claim.id, evidence.id);

      setRunning(null);
      onCompleted(claim.id);
    } catch (err) {
      setRunning(null);
      setError(err instanceof ApiError ? err.message : "The demo scenario failed to run.");
    }
  }

  return (
    <div className="demo-scenarios" aria-labelledby="demo-scenarios-heading">
      <h3 id="demo-scenarios-heading">Try a demo scenario</h3>
      <p className="demo-scenarios-intro">
        Each button runs the real pipeline on a demo catalog photo. Run the same scenario twice to see
        the evidence-reuse signal catch the recycled photo.
      </p>
      <div className="demo-scenario-grid">
        {DEMO_SCENARIOS.map((scenario) => {
          const isRunning = running?.id === scenario.id;
          return (
            <div key={scenario.id} className="demo-scenario-card">
              <span className={`risk-tier-badge risk-tier-${scenario.expectedTier.toLowerCase()}`}>
                Expected: {scenario.expectedTier}
              </span>
              <h4>{scenario.title}</h4>
              <p>{scenario.story}</p>
              <button type="button" onClick={() => run(scenario)} disabled={running !== null}>
                {isRunning && running ? STEP_LABEL[running.step] : "Run scenario"}
              </button>
            </div>
          );
        })}
      </div>
      {error && <ErrorBanner message={error} />}
    </div>
  );
}
