export default function LoadingSpinner({ label }: { label: string }) {
  return (
    <div className="loading-spinner" role="status" data-testid="loading-spinner">
      {label}
    </div>
  );
}
