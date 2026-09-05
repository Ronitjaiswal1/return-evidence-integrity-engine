import { useState, type FormEvent } from "react";
import { ApiError, api } from "../api/client";
import type { Claim, ClaimReasonCategory, Product } from "../types";
import ErrorBanner from "./ErrorBanner";

const REASON_OPTIONS: ClaimReasonCategory[] = [
  "DAMAGED",
  "WRONG_ITEM",
  "NOT_AS_DESCRIBED",
  "DEFECTIVE",
  "OTHER",
];

const NO_SKU = "";

interface Props {
  products: Product[];
  onCreated: (claim: Claim) => void;
}

export default function ClaimForm({ products, onCreated }: Props) {
  const [orderReference, setOrderReference] = useState("");
  const [reasonCategory, setReasonCategory] = useState<ClaimReasonCategory>("DAMAGED");
  const [reasonText, setReasonText] = useState("");
  const [productSku, setProductSku] = useState<string>(NO_SKU);
  const [claimValue, setClaimValue] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);

    if (!orderReference.trim()) {
      setError("Order reference is required.");
      return;
    }
    const trimmedValue = claimValue.trim();
    if (trimmedValue && (Number.isNaN(Number(trimmedValue)) || Number(trimmedValue) < 0)) {
      setError("Claim value must be a non-negative number.");
      return;
    }

    setSubmitting(true);
    try {
      const claim = await api.createClaim({
        order_reference: orderReference.trim(),
        claim_reason_category: reasonCategory,
        claim_reason_text: reasonText.trim() ? reasonText.trim() : null,
        product_sku: productSku === NO_SKU ? null : productSku,
        claim_value_inr: trimmedValue ? Number(trimmedValue) : null,
      });
      setOrderReference("");
      setReasonText("");
      setProductSku(NO_SKU);
      setClaimValue("");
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
      <label htmlFor="product-sku">
        Product / SKU (optional, demo catalog)
        <select id="product-sku" value={productSku} onChange={(e) => setProductSku(e.target.value)}>
          <option value={NO_SKU}>No SKU / not in catalog</option>
          {products.map((product) => (
            <option key={product.sku} value={product.sku}>
              {product.sku} -- {product.name}
            </option>
          ))}
        </select>
      </label>
      <label htmlFor="claim-value-inr">
        Claim value in INR (optional)
        <input
          id="claim-value-inr"
          type="number"
          min="0"
          step="0.01"
          value={claimValue}
          onChange={(e) => setClaimValue(e.target.value)}
          placeholder="2499"
        />
      </label>
      {error && <ErrorBanner message={error} />}
      <button type="submit" disabled={submitting}>
        {submitting ? "Creating..." : "Create Claim"}
      </button>
    </form>
  );
}
