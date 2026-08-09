/**
 * Renders the uniform API error envelope (FR-019).
 *
 * Every backend failure arrives in one shape, so one component covers all of
 * them. Raw exception text never reaches here -- the server replaces it with a
 * readable message before responding.
 */
export default function ErrorBanner({ error, onDismiss }) {
  if (!error) return null;

  const message = error.message || "Something went wrong.";
  const hint = HINTS[error.code];

  return (
    <div className="error-banner" role="alert">
      <strong>{message}</strong>
      {hint && <div className="detail">{hint}</div>}
      {error.detail && <div className="detail">{error.detail}</div>}
      {onDismiss && (
        <button style={{ marginTop: "0.6rem" }} onClick={onDismiss}>
          Dismiss
        </button>
      )}
    </div>
  );
}

/** Actionable next step per failure code -- what to do, not just what broke. */
const HINTS = {
  unsupported_media_type: "Accepted formats are JPEG, PNG, BMP, and TIFF.",
  file_too_large: "Try a smaller image, or resize it below 10 MB.",
  undecodable_image: "The file may be corrupt or only partially downloaded.",
  storage_unavailable:
    "Start MinIO with: docker compose -f infra/docker-compose.yml up -d",
  database_unavailable: "Start the MySQL80 Windows service, then retry.",
  model_unavailable: "The backend could not load the model. Check its startup logs.",
  network_error: "Start the backend with: python -m uvicorn backend.src.main:app --port 8000",
};
