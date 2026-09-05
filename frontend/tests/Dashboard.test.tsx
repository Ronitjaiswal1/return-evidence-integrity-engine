import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Dashboard from "../src/components/Dashboard";
import type { Claim, Product } from "../src/types";

const sampleClaims: Claim[] = [
  {
    id: "claim-1",
    order_reference: "ORD-1",
    claim_reason_category: "DAMAGED",
    claim_reason_text: null,
    product_sku: null,
    claim_value_inr: null,
    status: "CREATED",
    created_at: new Date().toISOString(),
  },
];

const sampleProducts: Product[] = [
  {
    sku: "DEMO-SHOE-001",
    name: "Running Shoe",
    category: "Footwear",
    description: "A generic running shoe. Demo/development catalog entry only.",
    is_demo_catalog: true,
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
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    fetchMock
      .mockResolvedValueOnce(jsonResponse(sampleClaims)) // listClaims
      .mockResolvedValueOnce(jsonResponse(sampleProducts)); // listCatalogProducts

    render(<Dashboard onSelectClaim={() => {}} />);

    expect(screen.getByTestId("loading-spinner")).toBeInTheDocument();

    await waitFor(() => expect(screen.getByTestId("claim-list")).toBeInTheDocument());
    expect(screen.getByText("ORD-1")).toBeInTheDocument();
  });

  it("shows an empty state when there are no claims", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    fetchMock.mockResolvedValueOnce(jsonResponse([])).mockResolvedValueOnce(jsonResponse([]));

    render(<Dashboard onSelectClaim={() => {}} />);

    await waitFor(() => expect(screen.getByText(/no claims yet/i)).toBeInTheDocument());
  });

  it("shows an error banner when loading claims fails", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ error: { code: "internal_error", message: "boom" } }, 500))
      .mockResolvedValueOnce(jsonResponse([])); // catalog fetch still fires regardless

    render(<Dashboard onSelectClaim={() => {}} />);

    await waitFor(() => expect(screen.getByTestId("error-banner")).toBeInTheDocument());
    expect(screen.getByText("boom")).toBeInTheDocument();
  });

  it("populates the SKU picker from the demo catalog", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    fetchMock.mockResolvedValueOnce(jsonResponse([])).mockResolvedValueOnce(jsonResponse(sampleProducts));

    render(<Dashboard onSelectClaim={() => {}} />);

    await waitFor(() =>
      expect(screen.getByText(/DEMO-SHOE-001 -- Running Shoe/)).toBeInTheDocument(),
    );
  });

  it("creates a claim and selects it", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    fetchMock
      .mockResolvedValueOnce(jsonResponse([])) // initial list
      .mockResolvedValueOnce(jsonResponse([])) // catalog products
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
