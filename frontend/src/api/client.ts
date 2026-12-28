import type {
  AnalysisReport,
  Claim,
  ClaimDetail,
  ClaimReasonCategory,
  Evidence,
  Product,
  RiskAssessment,
} from "../types";

const ENV = (import.meta as unknown as { env?: Record<string, string> }).env;

const API_BASE_URL: string = ENV?.VITE_API_BASE_URL ?? "http://localhost:8000";

// "server" (default: Docker / local dev, talks HTTP to FastAPI) or "browser"
// (GitHub Pages live demo: the same Python backend runs in a Web Worker via
// Pyodide, see ./browserRuntime.ts and backend/app/browser_runtime.py).
export const IS_BROWSER_RUNTIME: boolean = ENV?.VITE_RUNTIME === "browser";

// Browser runtime only: uploaded photos are shown from in-memory object URLs,
// since there is no server to serve /evidence/{id}/file from.
const browserEvidenceUrls = new Map<string, string>();

// Each browser gets its own workspace on the server (sent as X-Workspace-Id),
// so visitors to a shared hosted demo only see -- and are only compared for
// evidence reuse against -- their own claims. Remembered in localStorage when
// it's available; otherwise it lasts for this page load only.
const WORKSPACE_STORAGE_KEY = "rei.workspace-id";

function newWorkspaceId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `ws-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

let workspaceId: string | null = null;

export function getWorkspaceId(): string {
  if (workspaceId) {
    return workspaceId;
  }
  try {
    workspaceId = window.localStorage.getItem(WORKSPACE_STORAGE_KEY);
  } catch {
    workspaceId = null;
  }
  if (!workspaceId) {
    workspaceId = newWorkspaceId();
    try {
      window.localStorage.setItem(WORKSPACE_STORAGE_KEY, workspaceId);
    } catch {
      // Storage unavailable (private mode, blocked) -- keep the in-memory id.
    }
  }
  return workspaceId;
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  headers.set("X-Workspace-Id", getWorkspaceId());
  let response: Response;
  if (IS_BROWSER_RUNTIME) {
    const { browserFetch } = await import("./browserRuntime");
    try {
      return await browserFetch(path, { ...init, headers });
    } catch (err) {
      throw new ApiError(0, "browser_runtime_error", `The in-browser engine failed: ${String(err)}`);
    }
  }
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "network_error", "Could not reach the server. Is the backend running?");
  }
  return response;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init);

  if (!response.ok) {
    let code = "unknown_error";
    let message = `Request failed with status ${response.status}.`;
    try {
      const body = (await response.json()) as { error?: { code?: string; message?: string } };
      if (body?.error) {
        code = body.error.code ?? code;
        message = body.error.message ?? message;
      }
    } catch {
      // Response body wasn't JSON -- keep the generic message.
    }
    throw new ApiError(response.status, code, message);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export interface CreateClaimPayload {
  order_reference: string;
  claim_reason_category: ClaimReasonCategory;
  claim_reason_text: string | null;
  product_sku: string | null;
  claim_value_inr: number | null;
}

export const api = {
  listClaims: () => request<Claim[]>("/api/claims"),

  listCatalogProducts: () => request<Product[]>("/api/catalog/products"),

  createClaim: (payload: CreateClaimPayload) =>
    request<Claim>("/api/claims", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getClaim: (claimId: string) => request<ClaimDetail>(`/api/claims/${claimId}`),

  uploadEvidence: async (claimId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    const evidence = await request<Evidence>(`/api/claims/${claimId}/evidence`, {
      method: "POST",
      body: form,
    });
    if (IS_BROWSER_RUNTIME && evidence?.id) {
      browserEvidenceUrls.set(evidence.id, URL.createObjectURL(file));
    }
    return evidence;
  },

  evidenceFileUrl: (claimId: string, evidenceId: string) =>
    IS_BROWSER_RUNTIME
      ? (browserEvidenceUrls.get(evidenceId) ?? "")
      : `${API_BASE_URL}/api/claims/${claimId}/evidence/${evidenceId}/file`,

  runAnalysis: (claimId: string, evidenceId: string) =>
    request<AnalysisReport>(`/api/claims/${claimId}/evidence/${evidenceId}/analysis`, {
      method: "POST",
    }),

  getAnalysis: (claimId: string, evidenceId: string) =>
    request<AnalysisReport>(`/api/claims/${claimId}/evidence/${evidenceId}/analysis`),

  getRiskAssessment: (claimId: string, evidenceId: string) =>
    request<RiskAssessment>(`/api/claims/${claimId}/evidence/${evidenceId}/risk-assessment`),

  /** A demo catalog reference photo as an uploadable File (optionally downscaled). */
  fetchReferenceImage: async (sku: string, maxDimension?: number): Promise<File> => {
    const query = maxDimension ? `?max_dimension=${maxDimension}` : "";
    const response = await send(`/api/catalog/products/${encodeURIComponent(sku)}/reference-image${query}`);
    if (!response.ok) {
      throw new ApiError(response.status, "reference_image_unavailable", `Could not load the ${sku} demo photo.`);
    }
    const blob = await response.blob();
    return new File([blob], `${sku.toLowerCase()}-demo.png`, { type: "image/png" });
  },
};
