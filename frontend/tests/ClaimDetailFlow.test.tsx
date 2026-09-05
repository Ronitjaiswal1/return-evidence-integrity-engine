import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ClaimDetail from "../src/components/ClaimDetail";
import type {
  AnalysisReport,
  AnalysisResult,
  ClaimDetail as ClaimDetailType,
  Evidence,
  RiskAssessment,
} from "../src/types";

const claim: ClaimDetailType = {
  id: "claim-1",
  order_reference: "ORD-1",
  claim_reason_category: "DAMAGED",
  claim_reason_text: "Screen cracked",
  product_sku: "DEMO-SHOE-001",
  claim_value_inr: 2499,
  status: "CREATED",
  created_at: new Date().toISOString(),
  evidence: [],
};

const evidence: Evidence = {
  id: "ev-1",
  claim_id: "claim-1",
  original_filename: "photo.jpg",
  mime_type: "image/jpeg",
  file_size_bytes: 12345,
  sha256_hash: "a".repeat(64),
  width: 800,
  height: 600,
  image_format: "JPEG",
  exif_present: false,
  perceptual_hash: "0123456789abcdef",
  uploaded_at: new Date().toISOString(),
};

const baselineSignal: AnalysisResult = {
  id: "an-1",
  claim_id: "claim-1",
  evidence_id: "ev-1",
  signal_name: "baseline_evidence_quality",
  signal_value: 0.73,
  signal_status: "BASELINE_ONLY",
  explanation: "BASELINE evidence-quality check only. Resolution 800x600px.",
  raw_signals: {},
  analysis_timestamp: new Date().toISOString(),
  model_version: "baseline-evidence-quality-v1.0.0",
};

const reuseSignal: AnalysisResult = {
  id: "an-2",
  claim_id: "claim-1",
  evidence_id: "ev-1",
  signal_name: "evidence_reuse",
  signal_value: 0.94,
  signal_status: "POSSIBLE_REUSE",
  explanation:
    "This evidence is similar to evidence previously submitted on a different return claim " +
    "(claim claim-99). This MAY indicate reuse and requires verification, but similarity alone " +
    "does not establish wrongdoing.",
  raw_signals: {
    matched_evidence_id: "ev-99",
    matched_claim_id: "claim-99",
    hamming_distance: 3,
    similarity: 0.94,
  },
  analysis_timestamp: new Date().toISOString(),
  model_version: "reuse-phash-v1",
};

const skuSignal: AnalysisResult = {
  id: "an-3",
  claim_id: "claim-1",
  evidence_id: "ev-1",
  signal_name: "sku_consistency",
  signal_value: 0.91,
  signal_status: "SKU_MATCH",
  explanation:
    "The submitted evidence is visually consistent with the reference image for the claimed " +
    "product 'Running Shoe' (DEMO-SHOE-001) (similarity 91.0%). This is a visual SKU-consistency " +
    "signal intended to assist merchant verification -- it is not independently validated as a " +
    "fraud classifier.",
  raw_signals: {
    claimed_sku: "DEMO-SHOE-001",
    matched_sku: "DEMO-SHOE-001",
    product_name: "Running Shoe",
    similarity: 0.91,
  },
  analysis_timestamp: new Date().toISOString(),
  model_version: "sku-consistency-v1",
};

const claimEvidenceSignal: AnalysisResult = {
  id: "an-4",
  claim_id: "claim-1",
  evidence_id: "ev-1",
  signal_name: "claim_evidence_consistency",
  signal_value: null,
  signal_status: "CLAIM_REVIEW",
  explanation:
    "The submitted evidence is readable and processable, but the current baseline cannot " +
    "establish that visible physical damage may be present with sufficient confidence from " +
    "image analysis alone. Manual verification is recommended.",
  raw_signals: {
    claim_category: "DAMAGED_PRODUCT",
    expected_evidence: "visible physical damage may be present",
    supporting_signals: { baseline_evidence_quality_status: "BASELINE_ONLY" },
  },
  analysis_timestamp: new Date().toISOString(),
  model_version: "claim-evidence-consistency-v1",
};

const digitalIntegritySignal: AnalysisResult = {
  id: "an-5",
  claim_id: "claim-1",
  evidence_id: "ev-1",
  signal_name: "digital_evidence_integrity",
  signal_value: 0.18,
  signal_status: "INTEGRITY_REVIEW",
  explanation:
    "The image contains one or more measurable image-integrity indicators that warrant " +
    "additional verification (combined concern score 0.18). This signal does not establish " +
    "customer fraud.",
  raw_signals: {
    forensic_indicators: {
      error_level_analysis: { available: true, max_deviation_ratio: 0.25 },
      noise_consistency: { available: true, coefficient_of_variation: 0.12 },
    },
    compression_indicators: { available: true, chroma_luma_ratio: 1.4 },
    metadata_indicators: { exif_present: false, editing_software_detected: false },
    model_indicators: { available: false, reason: "no_local_model_wired_into_this_build" },
  },
  analysis_timestamp: new Date().toISOString(),
  model_version: "digital-integrity-v1",
};

const analysisReport: AnalysisReport = {
  claim_id: "claim-1",
  evidence_id: "ev-1",
  signals: [baselineSignal, reuseSignal, skuSignal, claimEvidenceSignal, digitalIntegritySignal],
};

const riskAssessment: RiskAssessment = {
  claim_id: "claim-1",
  evidence_id: "ev-1",
  evidence_integrity_score: 72,
  risk_tier: "MEDIUM",
  recommended_action: "MANUAL_REVIEW",
  coverage: 0.9,
  claim_value_inr: 2499,
  potential_exposure_inr: 2499,
  signals: [],
  key_factors: [
    { signal_name: "evidence_reuse", direction: "CONCERN", text: "Evidence showed some similarity to previously submitted evidence." },
    { signal_name: "sku_consistency", direction: "REASSURING", text: "Submitted evidence matches the claimed product." },
  ],
  explanation:
    "Evidence Integrity Score: 72/100\nRisk Tier: MEDIUM\nRecommended Action: MANUAL REVIEW\n" +
    "This assessment identifies evidence that may require verification. It does not establish " +
    "that the customer committed fraud or that the claim is fraudulent.",
  insufficient_evidence_note: null,
  aggregation_version: "aggregation-v1",
  analysis_timestamp: new Date().toISOString(),
  economics: {
    claim_value_inr: 2499,
    potential_exposure_inr: 2499,
    estimated_avoidable_loss_inr: 499.8,
    estimated_review_cost_inr: 40,
    estimated_false_positive_cost_inr: 120,
    expected_net_savings_inr: 339.8,
    roi: 8.495,
    assumptions_version: "economics-v1",
  },
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("ClaimDetail upload -> analyze -> result flow", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("uploads evidence and displays the analysis result end to end", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    const user = userEvent.setup();

    fetchMock
      // initial claim load, no evidence yet
      .mockResolvedValueOnce(jsonResponse(claim))
      // upload response
      .mockResolvedValueOnce(jsonResponse(evidence, 201))
      // reload after upload, now with evidence
      .mockResolvedValueOnce(jsonResponse({ ...claim, evidence: [evidence] }))
      // getAnalysis called for the newly loaded evidence -> none yet (404)
      .mockResolvedValueOnce(
        jsonResponse({ error: { code: "not_found", message: "none yet" } }, 404),
      )
      // POST analyze
      .mockResolvedValueOnce(jsonResponse(analysisReport, 201))
      // GET risk-assessment, fetched right after analysis succeeds
      .mockResolvedValueOnce(jsonResponse(riskAssessment));

    render(<ClaimDetail claimId="claim-1" onBack={() => {}} />);

    await waitFor(() => expect(screen.getByText(/no evidence uploaded yet/i)).toBeInTheDocument());

    const file = new File(["fake-bytes"], "photo.jpg", { type: "image/jpeg" });
    const input = screen.getByTestId("evidence-file-input") as HTMLInputElement;
    await user.upload(input, file);
    await user.click(screen.getByRole("button", { name: /^upload$/i }));

    await waitFor(() => expect(screen.getByText(/photo.jpg/)).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: /^analyze$/i }));

    await waitFor(() => expect(screen.getByTestId("analysis-result")).toBeInTheDocument());

    // Risk assessment panel (Phase 2E-B) renders above the individual signal cards.
    await waitFor(() => expect(screen.getByTestId("risk-assessment")).toBeInTheDocument());
    expect(screen.getByTestId("risk-score")).toHaveTextContent("72 / 100");
    expect(screen.getByTestId("risk-tier")).toHaveTextContent("MEDIUM");
    expect(screen.getByTestId("risk-action")).toHaveTextContent("MANUAL REVIEW");
    expect(screen.getByTestId("risk-exposure")).toHaveTextContent("₹2,499");
    expect(screen.getByText(/evidence-risk assessment/i)).toBeInTheDocument();
    expect(screen.getByTestId("risk-assessment")).toHaveTextContent(/does not establish/i);

    // Merchant economics panel (Phase 2F), rendered inside the risk-assessment panel.
    expect(screen.getByTestId("merchant-economics")).toBeInTheDocument();
    expect(screen.getByTestId("economics-avoidable-loss")).toHaveTextContent("₹500");
    expect(screen.getByTestId("economics-review-cost")).toHaveTextContent("₹40");
    expect(screen.getByTestId("economics-net-savings")).toHaveTextContent("₹340");
    expect(screen.getByTestId("economics-roi")).toHaveTextContent("849%");
    expect(screen.getByTestId("economics-assumption-notice")).toHaveTextContent(/demo assumptions/i);
    expect(screen.getByTestId("economics-assumption-notice")).toHaveTextContent(/not measured merchant savings/i);

    // Both signals render, each labeled and scored independently.
    expect(screen.getByTestId("signal-card-baseline_evidence_quality")).toBeInTheDocument();
    expect(screen.getByTestId("signal-value-baseline_evidence_quality")).toHaveTextContent("0.73");
    expect(screen.getByTestId("signal-card-evidence_reuse")).toBeInTheDocument();
    expect(screen.getByTestId("signal-value-evidence_reuse")).toHaveTextContent("0.94");
    expect(screen.getByText("POSSIBLE REUSE")).toBeInTheDocument();

    // Third signal (Phase 2B): Product / SKU Consistency.
    expect(screen.getByTestId("signal-card-sku_consistency")).toBeInTheDocument();
    expect(screen.getByText("Product / SKU Consistency")).toBeInTheDocument();
    expect(screen.getByTestId("signal-value-sku_consistency")).toHaveTextContent("0.91");
    expect(screen.getByText("SKU MATCH")).toBeInTheDocument();
    expect(screen.getByTestId("signal-claimed-sku")).toHaveTextContent("DEMO-SHOE-001");
    expect(screen.getByText(/not independently validated as a fraud classifier/i)).toBeInTheDocument();

    // Fourth signal (Phase 2C): Claim / Evidence Consistency.
    expect(screen.getByTestId("signal-card-claim_evidence_consistency")).toBeInTheDocument();
    expect(screen.getByText("Claim / Evidence Consistency")).toBeInTheDocument();
    expect(screen.getByText("CLAIM REVIEW")).toBeInTheDocument();
    expect(screen.getByTestId("signal-claim-category")).toHaveTextContent("Damaged Product");
    // No fabricated value shown when the signal genuinely has none to report.
    expect(screen.queryByTestId("signal-value-claim_evidence_consistency")).not.toBeInTheDocument();

    // Fifth signal (Phase 2D): Digital Evidence Integrity.
    expect(screen.getByTestId("signal-card-digital_evidence_integrity")).toBeInTheDocument();
    expect(screen.getByText("Digital Evidence Integrity")).toBeInTheDocument();
    expect(screen.getByText("INTEGRITY REVIEW")).toBeInTheDocument();
    expect(screen.getByTestId("signal-value-digital_evidence_integrity")).toHaveTextContent("0.18");
    expect(screen.getByTestId("signal-card-digital_evidence_integrity")).toHaveTextContent(
      /does not establish\s+customer fraud/i,
    );

    // Careful, non-accusatory language: no fraud claim, explicit "not proof" framing.
    expect(screen.getByText(/evidence integrity signals/i)).toBeInTheDocument();
    expect(screen.getByText(/is a fraud determination/i)).toBeInTheDocument();
    expect(screen.getByText(/does not establish wrongdoing/i)).toBeInTheDocument();
    expect(screen.queryByText(/fraud detected/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/customer.*fraudster/i)).not.toBeInTheDocument();
  });

  it("shows an error state when upload fails validation", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    const user = userEvent.setup();

    fetchMock
      .mockResolvedValueOnce(jsonResponse(claim))
      .mockResolvedValueOnce(
        jsonResponse(
          { error: { code: "validation_error", message: "File is not a valid or supported image." } },
          422,
        ),
      );

    render(<ClaimDetail claimId="claim-1" onBack={() => {}} />);
    await waitFor(() => expect(screen.getByText(/no evidence uploaded yet/i)).toBeInTheDocument());

    // Browser reports this as an image (matches the file input's accept
    // filter) but its content is garbage -- exercising the server-side
    // validation rejection path, not a client-side accept-attribute check.
    const file = new File(["not-an-image"], "bad.jpg", { type: "image/jpeg" });
    const input = screen.getByTestId("evidence-file-input") as HTMLInputElement;
    await user.upload(input, file);
    await user.click(screen.getByRole("button", { name: /^upload$/i }));

    await waitFor(() => expect(screen.getByTestId("error-banner")).toBeInTheDocument());
    expect(screen.getByText(/not a valid or supported image/i)).toBeInTheDocument();
  });
});
