import type {
  AnalysisReport,
  Claim,
  ClaimDetail,
  ClaimReasonCategory,
  Evidence,
  Product,
  RiskAssessment,
} from "../types";

const API_BASE_URL: string =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE_URL ??
  "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, init);
  } catch {
    throw new ApiError(0, "network_error", "Could not reach the server. Is the backend running?");
  }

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

  uploadEvidence: (claimId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Evidence>(`/api/claims/${claimId}/evidence`, {
      method: "POST",
      body: form,
    });
  },

  evidenceFileUrl: (claimId: string, evidenceId: string) =>
    `${API_BASE_URL}/api/claims/${claimId}/evidence/${evidenceId}/file`,

  runAnalysis: (claimId: string, evidenceId: string) =>
    request<AnalysisReport>(`/api/claims/${claimId}/evidence/${evidenceId}/analysis`, {
      method: "POST",
    }),

  getAnalysis: (claimId: string, evidenceId: string) =>
    request<AnalysisReport>(`/api/claims/${claimId}/evidence/${evidenceId}/analysis`),

  getRiskAssessment: (claimId: string, evidenceId: string) =>
    request<RiskAssessment>(`/api/claims/${claimId}/evidence/${evidenceId}/risk-assessment`),
};
