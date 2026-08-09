import ConfidenceBadge from "./ConfidenceBadge.jsx";

/**
 * Classification result with its ranked alternatives.
 *
 * The model has no "unknown" class: a photo containing no car at all still
 * returns one of the seven labels. The result is therefore always framed as a
 * ranked guess, and a low-confidence answer carries an explicit caveat.
 */
export default function ResultCard({ result, previewUrl }) {
  if (!result) return null;

  if (result.outcome === "failed") {
    return (
      <div className="card">
        <span className="badge badge-failed">classification failed</span>
        <p style={{ marginTop: "0.75rem" }}>
          This attempt was recorded so the failure is visible in history rather
          than lost.
        </p>
        {result.failure_reason && (
          <p className="muted">Reason: {result.failure_reason}</p>
        )}
      </div>
    );
  }

  const ranked = result.ranked_results || [];

  return (
    <div className="card">
      <div className="result-layout">
        <div>
          {previewUrl && <img className="result-image" src={previewUrl} alt="Uploaded car" />}
        </div>

        <div>
          <div className="muted">Best match</div>
          <div className="predicted-name">{result.predicted_car_model}</div>
          <ConfidenceBadge
            confidence={result.confidence}
            uncertain={result.uncertain}
            outcome={result.outcome}
          />

          <ul className="ranked-list">
            {ranked.map((r) => (
              <li key={r.car_model}>
                <span>{r.car_model}</span>
                <span style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                  <span
                    className="bar"
                    style={{ width: `${Math.max(2, r.confidence * 90)}px` }}
                  />
                  <span className="muted">{(r.confidence * 100).toFixed(1)}%</span>
                </span>
              </li>
            ))}
          </ul>

          {result.deduplicated && (
            <p className="muted" style={{ marginTop: "0.75rem", fontSize: "0.85rem" }}>
              This image was already stored, so it was reused rather than
              duplicated. This attempt is still recorded separately.
            </p>
          )}
        </div>
      </div>

      {result.uncertain && (
        <div className="uncertain-note">
          <strong>Low confidence.</strong> This system only knows seven car
          models and has no way to say “none of these”, so it always returns its
          closest match. Treat this as a guess rather than an identification.
        </div>
      )}
    </div>
  );
}
