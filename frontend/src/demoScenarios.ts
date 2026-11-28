import type { ClaimReasonCategory, RiskTier } from "./types";

/**
 * The three deterministic demo scenarios from the README, runnable in one
 * click. Each uses only the built-in demo catalog: the "evidence photo" is a
 * catalog reference image fetched from the API (downscaled for MEDIUM).
 * Their expected tiers are locked in by
 * backend/tests/api/test_workspace_and_demo_api.py.
 */
export interface DemoScenario {
  id: string;
  title: string;
  expectedTier: RiskTier;
  story: string;
  reason: ClaimReasonCategory;
  claimedSku: string;
  claimValueInr: number;
  evidenceSku: string;
  evidenceMaxDimension?: number;
}

export const DEMO_SCENARIOS: DemoScenario[] = [
  {
    id: "low",
    title: "Genuine defect claim",
    expectedTier: "LOW",
    story: "Customer says their running shoe is defective and sends a clear photo of that shoe.",
    reason: "DEFECTIVE",
    claimedSku: "DEMO-SHOE-001",
    claimValueInr: 2000,
    evidenceSku: "DEMO-SHOE-001",
  },
  {
    id: "medium",
    title: "Blurry, look-alike photo",
    expectedTier: "MEDIUM",
    story:
      "Claim is for a backpack, but the photo is a small, low-resolution shot of similar-looking headphones.",
    reason: "DEFECTIVE",
    claimedSku: "DEMO-BACKPACK-001",
    claimValueInr: 1800,
    evidenceSku: "DEMO-HEADPHONES-001",
    evidenceMaxDimension: 280,
  },
  {
    id: "high",
    title: "Photo of a different product",
    expectedTier: "HIGH",
    story: "Customer claims they received the wrong shoe, but the photo shows a coffee maker.",
    reason: "WRONG_ITEM",
    claimedSku: "DEMO-SHOE-001",
    claimValueInr: 5000,
    evidenceSku: "DEMO-COFFEEMAKER-001",
  },
];
