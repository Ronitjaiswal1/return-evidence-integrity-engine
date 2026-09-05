import { useState, type FormEvent } from "react";
import { ApiError, api } from "../api/client";
import type { Claim, ClaimReasonCategory } from "../types";
import ErrorBanner from "./ErrorBanner";

const REASON_OPTIONS: ClaimReasonCategory[] = [
  "DAMAGED",
  "WRONG_ITEM",
  "NOT_AS_DESCRIBED",
  "DEFECTIVE",
  "OTHER",
];

interface Props {
  onCreated: (claim: Claim) => void;
}

export default function ClaimForm({ onCreated }: Props) {
  const [orderReference, setOrderReference] = useState("");
  const [reasonCategory, setReasonCategory] = useState<ClaimReasonCategory>("DAMAGED");
  const [reasonText, setReasonText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);

    if (!orderReference.trim()) {
      setError("Order reference is required.");
      return;
    }

    setSubmitting(true);
    try {
      const claim = await api.createClaim({
        order_reference: orderReference.trim(),
        claim_reason_category: reasonCategory,
        claim_reason_text: reasonText.trim() ? reasonText.trim() : null,
      });
      setOrderReference("");
      setReasonText("");
      onCreated(claim);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create claim.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="claim-form" onSubmit={handleSubmit} aria-label="Create claim">
      <h3>New Return Claim</h3>
      <label htmlFor="order-reference">
        Order reference
        <input
          id="order-reference"
          value={orderReference}
          onChange={(e) => setOrderReference(e.target.value)}
          placeholder="ORD-1234"
        />
      </label>
      <label htmlFor="reason-category">
        Reason
        <select
          id="reason-category"
          value={reasonCategory}
          onChange={(e) => setReasonCategory(e.target.value as ClaimReasonCategory)}
        >
          {REASON_OPTIONS.map((reason) => (
            <option key={reason} value={reason}>
              {reason}
            </option>
          ))}
        </select>
      </label>
      <label htmlFor="reason-text">
        Details (optional)
        <textarea
          id="reason-text"
          value={reasonText}
          onChange={(e) => setReasonText(e.target.value)}
          rows={2}
        />
      </label>
      {error && <ErrorBanner message={error} />}
      <button type="submit" disabled={submitting}>
        {submitting ? "Creating..." : "Create Claim"}
      </button>
    </form>
  );
}
