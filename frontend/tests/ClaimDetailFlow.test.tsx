import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ClaimDetail from "../src/components/ClaimDetail";
import type { AnalysisResult, ClaimDetail as ClaimDetailType, Evidence } from "../src/types";

const claim: ClaimDetailType = {
  id: "claim-1",
  order_reference: "ORD-1",
  claim_reason_category: "DAMAGED",
  claim_reason_text: "Screen cracked",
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
  uploaded_at: new Date().toISOString(),
};

const analysisResult: AnalysisResult = {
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
      .mockResolvedValueOnce(jsonResponse(analysisResult, 201));

    render(<ClaimDetail claimId="claim-1" onBack={() => {}} />);

    await waitFor(() => expect(screen.getByText(/no evidence uploaded yet/i)).toBeInTheDocument());

    const file = new File(["fake-bytes"], "photo.jpg", { type: "image/jpeg" });
    const input = screen.getByTestId("evidence-file-input") as HTMLInputElement;
    await user.upload(input, file);
    await user.click(screen.getByRole("button", { name: /^upload$/i }));

    await waitFor(() => expect(screen.getByText(/photo.jpg/)).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: /^analyze$/i }));

    await waitFor(() => expect(screen.getByTestId("analysis-result")).toBeInTheDocument());
    expect(screen.getByTestId("signal-value")).toHaveTextContent("0.73");
    expect(screen.getByText(/baseline signal only/i)).toBeInTheDocument();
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
