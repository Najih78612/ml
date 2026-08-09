import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { getDatasetClasses, getPrediction, submitCorrection } from "../api/client.js";
import ConfidenceBadge from "../components/ConfidenceBadge.jsx";
import CorrectionForm from "../components/CorrectionForm.jsx";
import ErrorBanner from "../components/ErrorBanner.jsx";

export default function HistoryDetail() {
  const { id } = useParams();
  const [prediction, setPrediction] = useState(null);
  const [classNames, setClassNames] = useState([]);
  const [error, setError] = useState(null);
  const [imageBroken, setImageBroken] = useState(false);

  const load = useCallback(async () => {
    try {
      setPrediction(await getPrediction(id));
      setError(null);
    } catch (err) {
      setError(err);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    getDatasetClasses()
      .then((d) => setClassNames(d.classes.map((c) => c.car_model)))
      .catch(() => setClassNames([]));
  }, []);

  async function handleCorrection(correctModel) {
    try {
      await submitCorrection(id, correctModel);
      await load();
      setError(null);
    } catch (err) {
      setError(err);
    }
  }

  if (error && !prediction) {
    return (
      <div>
        <ErrorBanner error={error} />
        <Link to="/history">Back to history</Link>
      </div>
    );
  }

  if (!prediction) return <div className="empty-state">Loading…</div>;

  return (
    <div>
      <Link to="/history">← Back to history</Link>
      <h2>Prediction #{prediction.prediction_id}</h2>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div className="card">
        <div className="result-layout">
          <div>
            {imageBroken ? (
              <div className="placeholder" style={{ height: 220 }}>
                image unavailable
              </div>
            ) : (
              <img
                className="result-image"
                src={prediction.image_url}
                alt={prediction.original_filename || "submitted image"}
                onError={() => setImageBroken(true)}
              />
            )}
            {prediction.original_filename && (
              <p className="muted" style={{ fontSize: "0.85rem" }}>
                {prediction.original_filename}
              </p>
            )}
          </div>

          <div>
            {prediction.outcome === "failed" ? (
              <>
                <span className="badge badge-failed">classification failed</span>
                <p style={{ marginTop: "0.75rem" }}>{prediction.failure_reason}</p>
              </>
            ) : (
              <>
                <div className="muted">Best match</div>
                <div className="predicted-name">{prediction.predicted_car_model}</div>
                <ConfidenceBadge
                  confidence={prediction.confidence}
                  uncertain={prediction.uncertain}
                  outcome={prediction.outcome}
                />

                <ul className="ranked-list">
                  {(prediction.ranked_results || []).map((r) => (
                    <li key={r.car_model}>
                      <span>{r.car_model}</span>
                      <span className="muted">{(r.confidence * 100).toFixed(1)}%</span>
                    </li>
                  ))}
                </ul>
              </>
            )}

            <p className="muted" style={{ fontSize: "0.85rem", marginTop: "0.75rem" }}>
              Model {prediction.model_version} ·{" "}
              {new Date(prediction.created_at).toLocaleString()}
            </p>
          </div>
        </div>
      </div>

      {prediction.outcome === "succeeded" && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Was this right?</h3>
          {prediction.correction ? (
            <p>
              Recorded as actually a <strong>{prediction.correction.correct_car_model}</strong>.
            </p>
          ) : (
            <p className="muted">
              If this prediction is wrong, record what the car actually is.
            </p>
          )}
          <CorrectionForm
            classNames={classNames}
            current={prediction.correction?.correct_car_model}
            onSubmit={handleCorrection}
          />
        </div>
      )}
    </div>
  );
}
