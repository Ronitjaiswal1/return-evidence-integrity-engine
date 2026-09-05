export type ClaimStatus = "CREATED" | "EVIDENCE_UPLOADED" | "ANALYZED";

export type ClaimReasonCategory =
  | "DAMAGED"
  | "WRONG_ITEM"
  | "NOT_AS_DESCRIBED"
  | "DEFECTIVE"
  | "OTHER";

// Each signal defines its own status vocabulary (see the backend's
// app.models.analysis.SignalStatus docstring for why this isn't one shared
// closed enum) -- this union covers every status any implemented signal can
// currently produce, across all signals.
export type SignalStatus =
  // baseline_evidence_quality
  | "BASELINE_ONLY"
  | "INSUFFICIENT_EVIDENCE"
  // evidence_reuse
  | "NO_PRIOR_MATCH"
  | "POSSIBLE_REUSE"
  | "HIGH_SIMILARITY_REUSE"
  // sku_consistency
  | "SKU_MATCH"
  | "SKU_REVIEW"
  | "SKU_MISMATCH"
  // claim_evidence_consistency
  | "CLAIM_CONSISTENT"
  | "CLAIM_REVIEW"
  | "CLAIM_EVIDENCE_MISMATCH"
  // digital_evidence_integrity
  | "NO_INTEGRITY_CONCERN"
  | "INTEGRITY_REVIEW"
  | "MANIPULATION_INDICATORS"
  // shared by any signal
  | "ERROR";

export interface Claim {
  id: string;
  order_reference: string;
  claim_reason_category: ClaimReasonCategory;
  claim_reason_text: string | null;
  product_sku: string | null;
  claim_value_inr: number | null;
  status: ClaimStatus;
  created_at: string;
}

// Demo/development catalog entry (see backend app/catalog/fixtures.py) --
// never real merchant data.
export interface Product {
  sku: string;
  name: string;
  category: string;
  description: string;
  is_demo_catalog: boolean;
}

export interface Evidence {
  id: string;
  claim_id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  width: number;
  height: number;
  image_format: string;
  exif_present: boolean;
  perceptual_hash: string | null;
  uploaded_at: string;
}

export interface ClaimDetail extends Claim {
  evidence: Evidence[];
}

export interface AnalysisResult {
  id: string;
  claim_id: string;
  evidence_id: string;
  signal_name: string;
  signal_value: number | null;
  signal_status: SignalStatus;
  explanation: string;
  raw_signals: Record<string, unknown>;
  analysis_timestamp: string;
  model_version: string;
}

// One evidence-integrity report: every signal that has run against this
// evidence, latest result per signal. Phase 1 had exactly one signal and
// returned it directly; Phase 2A adds evidence_reuse, so the API now
// returns this wrapper. This is NOT a combined risk score -- there is no
// aggregator yet (see ARCHITECTURE.md); each signal stands on its own.
export interface AnalysisReport {
  claim_id: string;
  evidence_id: string;
  signals: AnalysisResult[];
}

export type RiskTier = "LOW" | "MEDIUM" | "HIGH";

export type RecommendedAction = "AUTO_APPROVE" | "MANUAL_REVIEW" | "HOLD_REQUEST_ADDITIONAL_EVIDENCE";

export interface NormalizedSignal {
  signal_name: string;
  availability: "AVAILABLE" | "INSUFFICIENT_EVIDENCE" | "ERROR" | "MISSING";
  normalized_risk: number;
  confidence: number;
  raw_status: string | null;
  raw_value: number | null;
}

export interface KeyFactor {
  signal_name: string;
  direction: "CONCERN" | "REASSURING";
  text: string;
}

// Merchant economics estimate (Phase 2F) -- a DECISION-SUPPORT estimate,
// not a guarantee of savings. Every money field is null when no claim
// value was ever recorded; `roi` is the literal string "NOT_AVAILABLE"
// (never a fabricated number) when no review cost was incurred. See
// backend app/economics for the full formula and its documented DEMO
// ASSUMPTION parameters.
export interface Economics {
  claim_value_inr: number | null;
  potential_exposure_inr: number | null;
  estimated_avoidable_loss_inr: number | null;
  estimated_review_cost_inr: number | null;
  estimated_false_positive_cost_inr: number | null;
  expected_net_savings_inr: number | null;
  roi: number | "NOT_AVAILABLE" | null;
  assumptions_version: string;
}

// The combined, multi-signal risk assessment (Phase 2E-B, extended with
// merchant economics in Phase 2F) -- never a fraud determination, see
// `explanation`'s fixed closing disclaimer. Computed fresh on every request
// from already-persisted signal results; nothing here is ever supplied by
// the client.
export interface RiskAssessment {
  claim_id: string;
  evidence_id: string;
  evidence_integrity_score: number | null;
  risk_tier: RiskTier;
  recommended_action: RecommendedAction;
  coverage: number;
  claim_value_inr: number | null;
  potential_exposure_inr: number | null;
  signals: NormalizedSignal[];
  key_factors: KeyFactor[];
  explanation: string;
  insufficient_evidence_note: string | null;
  aggregation_version: string;
  analysis_timestamp: string;
  economics: Economics;
}
