import { useRef, useState } from "react";
import { ApiError, api } from "../api/client";
import ErrorBanner from "./ErrorBanner";
import LoadingSpinner from "./LoadingSpinner";

interface Props {
  claimId: string;
  onUploaded: () => void;
}

export default function EvidenceUpload({ claimId, onUploaded }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleUpload() {
    const file = inputRef.current?.files?.[0];
    if (!file) {
      setError("Choose an image file first.");
      return;
    }
    setError(null);
    setUploading(true);
    try {
      await api.uploadEvidence(claimId, file);
      if (inputRef.current) {
        inputRef.current.value = "";
      }
      onUploaded();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="evidence-upload">
      <label htmlFor="evidence-file">
        Upload evidence photo (JPEG, PNG, or WEBP)
        <input
          id="evidence-file"
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          data-testid="evidence-file-input"
        />
      </label>
      <button type="button" onClick={handleUpload} disabled={uploading}>
        {uploading ? "Uploading..." : "Upload"}
      </button>
      {uploading && <LoadingSpinner label="Uploading and validating image..." />}
      {error && <ErrorBanner message={error} />}
    </div>
  );
}
