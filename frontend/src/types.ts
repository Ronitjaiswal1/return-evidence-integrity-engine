export type ClaimStatus = "CREATED" | "EVIDENCE_UPLOADED" | "ANALYZED";

export type ClaimReasonCategory =
  | "DAMAGED"
  | "WRONG_ITEM"
  | "NOT_AS_DESCRIBED"
  | "DEFECTIVE"
  | "OTHER";

export type SignalStatus = "BASELINE_ONLY" | "INSUFFICIENT_EVIDENCE" | "ERROR";

export interface Claim {
  id: string;
  order_reference: string;
  claim_reason_category: ClaimReasonCategory;
  claim_reason_text: string | null;
  status: ClaimStatus;
  created_at: string;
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
