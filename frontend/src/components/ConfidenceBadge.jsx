/**
 * Confidence indicator (FR-004).
 *
 * The `uncertain` flag comes from the server, which owns the 0.70 threshold.
 * This component deliberately does NOT re-derive it -- duplicating the rule
 * here would let the UI and the API disagree after a config change.
 */
export default function ConfidenceBadge({ confidence, uncertain, outcome }) {
  if (outcome === "failed") {
    return <span className="badge badge-failed">failed</span>;
  }

  if (confidence == null) return null;

  const pct = `${(confidence * 100).toFixed(1)}%`;

  return (
    <span
      className={`badge ${uncertain ? "badge-uncertain" : "badge-confident"}`}
      title={uncertain ? "Low confidence — treat this as a guess" : "High confidence"}
    >
      {pct}
      {uncertain ? " · uncertain" : ""}
    </span>
  );
}
