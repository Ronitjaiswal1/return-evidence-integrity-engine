import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Dashboard from "../src/components/Dashboard";
import type { Claim } from "../src/types";

const sampleClaims: Claim[] = [
  {
    id: "claim-1",
    order_reference: "ORD-1",
    claim_reason_category: "DAMAGED",
    claim_reason_text: null,
    status: "CREATED",
    created_at: new Date().toISOString(),
  },
];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Dashboard", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows a loading state, then the list of claims", async () => {
    (fetch as unknown as ReturnType<typeof vi.fn>).mockResolvedValueOnce(
      jsonResponse(sampleClaims),
    );

    render(<Dashboard onSelectClaim={() => {}} />);

    expect(screen.getByTestId("loading-spinner")).toBeInTheDocument();

    await waitFor(() => expect(screen.getByTestId("claim-list")).toBeInTheDocument());
    expect(screen.getByText("ORD-1")).toBeInTheDocument();
  });

  it("shows an empty state when there are no claims", async () => {
    (fetch as unknown as ReturnType<typeof vi.fn>).mockResolvedValueOnce(jsonResponse([]));

    render(<Dashboard onSelectClaim={() => {}} />);

    await waitFor(() => expect(screen.getByText(/no claims yet/i)).toBeInTheDocument());
  });

  it("shows an error banner when loading claims fails", async () => {
    (fetch as unknown as ReturnType<typeof vi.fn>).mockResolvedValueOnce(
      jsonResponse({ error: { code: "internal_error", message: "boom" } }, 500),
    );

    render(<Dashboard onSelectClaim={() => {}} />);

    await waitFor(() => expect(screen.getByTestId("error-banner")).toBeInTheDocument());
    expect(screen.getByText("boom")).toBeInTheDocument();
  });

  it("creates a claim and selects it", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    fetchMock
      .mockResolvedValueOnce(jsonResponse([])) // initial list
      .mockResolvedValueOnce(jsonResponse(sampleClaims[0], 201)) // create
      .mockResolvedValueOnce(jsonResponse(sampleClaims)); // reload after create

    const onSelectClaim = vi.fn();
    const user = userEvent.setup();
    render(<Dashboard onSelectClaim={onSelectClaim} />);

    await waitFor(() => expect(screen.getByText(/no claims yet/i)).toBeInTheDocument());

    await user.type(screen.getByLabelText(/order reference/i), "ORD-1");
    await user.click(screen.getByRole("button", { name: /create claim/i }));

    await waitFor(() => expect(onSelectClaim).toHaveBeenCalledWith("claim-1"));
  });
});
