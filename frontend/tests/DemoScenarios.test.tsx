import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import DemoScenarios from "../src/components/DemoScenarios";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function pngResponse(): Response {
  return new Response(new Blob([new Uint8Array([137, 80, 78, 71])], { type: "image/png" }), {
    status: 200,
    headers: { "Content-Type": "image/png" },
  });
}

describe("DemoScenarios", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("lists the three scenarios with their expected tiers", () => {
    render(<DemoScenarios onCompleted={() => {}} />);
    expect(screen.getByText("Expected: LOW")).toBeInTheDocument();
    expect(screen.getByText("Expected: MEDIUM")).toBeInTheDocument();
    expect(screen.getByText("Expected: HIGH")).toBeInTheDocument();
  });

  it("runs the full pipeline for a scenario, then opens the claim", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ id: "claim-9" }, 201)) // create claim
      .mockResolvedValueOnce(pngResponse()) // reference image
      .mockResolvedValueOnce(jsonResponse({ id: "ev-9" }, 201)) // upload
      .mockResolvedValueOnce(jsonResponse({ signals: [] })); // analysis

    const onCompleted = vi.fn();
    const user = userEvent.setup();
    render(<DemoScenarios onCompleted={onCompleted} />);

    await user.click(screen.getAllByRole("button", { name: /run scenario/i })[1]); // MEDIUM

    await waitFor(() => expect(onCompleted).toHaveBeenCalledWith("claim-9"));

    const urls = fetchMock.mock.calls.map((call) => String(call[0]));
    expect(urls[0]).toMatch(/\/api\/claims$/);
    expect(urls[1]).toMatch(/\/api\/catalog\/products\/DEMO-HEADPHONES-001\/reference-image\?max_dimension=280$/);
    expect(urls[2]).toMatch(/\/api\/claims\/claim-9\/evidence$/);
    expect(urls[3]).toMatch(/\/api\/claims\/claim-9\/evidence\/ev-9\/analysis$/);

    const createBody = JSON.parse(fetchMock.mock.calls[0][1].body as string);
    expect(createBody).toMatchObject({
      claim_reason_category: "DEFECTIVE",
      product_sku: "DEMO-BACKPACK-001",
      claim_value_inr: 1800,
    });

    // Every request carries this browser's workspace id.
    const workspaceIds = fetchMock.mock.calls.map((call) =>
      new Headers((call[1] as RequestInit).headers).get("X-Workspace-Id"),
    );
    expect(workspaceIds[0]).toBeTruthy();
    expect(new Set(workspaceIds).size).toBe(1);
  });

  it("shows an error and re-enables the buttons when a step fails", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ id: "claim-9" }, 201))
      .mockResolvedValueOnce(new Response("nope", { status: 404 }));

    const onCompleted = vi.fn();
    const user = userEvent.setup();
    render(<DemoScenarios onCompleted={onCompleted} />);

    await user.click(screen.getAllByRole("button", { name: /run scenario/i })[0]);

    await waitFor(() => expect(screen.getByTestId("error-banner")).toBeInTheDocument());
    expect(screen.getByText(/could not load the DEMO-SHOE-001 demo photo/i)).toBeInTheDocument();
    expect(onCompleted).not.toHaveBeenCalled();
    screen.getAllByRole("button", { name: /run scenario/i }).forEach((b) => expect(b).toBeEnabled());
  });
});
