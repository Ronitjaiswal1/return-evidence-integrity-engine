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
