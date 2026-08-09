import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getDatasetClasses, getStats, listPredictions } from "../api/client.js";
import ConfidenceBadge from "../components/ConfidenceBadge.jsx";
import ErrorBanner from "../components/ErrorBanner.jsx";

const PAGE_SIZE = 25;

function Stats({ stats }) {
  if (!stats) return null;

  return (
    <div className="card">
      <div className="stat-row">
        <div className="stat">
          <div className="value">{stats.total_retained}</div>
          <div className="label">retained</div>
        </div>
        <div className="stat">
          <div className="value">{stats.succeeded}</div>
          <div className="label">succeeded</div>
        </div>
        <div className="stat">
          <div className="value">{stats.failed}</div>
          <div className="label">failed</div>
        </div>
        <div className="stat">
          <div className="value">{stats.reviewed}</div>
          <div className="label">reviewed</div>
        </div>
        <div className="stat">
          <div className="value">
            {/* null, not 0 -- "not yet measured" is not "0% accurate". */}
            {stats.observed_accuracy == null
              ? "—"
              : `${(stats.observed_accuracy * 100).toFixed(1)}%`}
          </div>
          <div className="label">observed accuracy</div>
        </div>
      </div>
      <p className="muted" style={{ marginTop: "0.75rem", fontSize: "0.85rem" }}>
        Covers {stats.window}.
        {stats.reviewed === 0 && " No predictions have been reviewed yet, so accuracy is not measurable."}
      </p>
    </div>
  );
}

export default function HistoryPage() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [carModel, setCarModel] = useState("");
  const [outcome, setOutcome] = useState("");
  const [classNames, setClassNames] = useState([]);
  const [stats, setStats] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getDatasetClasses()
      .then((d) => setClassNames(d.classes.map((c) => c.car_model)))
      .catch(() => setClassNames([]));
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [list, s] = await Promise.all([
        listPredictions({ carModel: carModel || undefined, outcome: outcome || undefined, page, pageSize: PAGE_SIZE }),
        getStats(),
      ]);
      setItems(list.items);
      setTotal(list.total);
      setStats(s);
      setError(null);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [carModel, outcome, page]);

  useEffect(() => {
    load();
  }, [load]);

  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div>
      <h2>Prediction history</h2>
      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <Stats stats={stats} />

      <div className="toolbar">
        <select
          value={carModel}
          onChange={(e) => {
            setCarModel(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All car models</option>
          {classNames.map((n) => (
            <option key={n} value={n}>
              {n}
            </option>
          ))}
        </select>

        <select
          value={outcome}
          onChange={(e) => {
            setOutcome(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All outcomes</option>
          <option value="succeeded">Succeeded</option>
          <option value="failed">Failed</option>
        </select>

        <span className="muted">{total} entries</span>
      </div>

      {loading ? (
        <div className="empty-state">Loading…</div>
      ) : items.length === 0 ? (
        <div className="empty-state">
          <p>No predictions yet.</p>
          <p>
            Head to <Link to="/classify">Classify</Link> and upload a car photo to
            make your first one.
          </p>
        </div>
      ) : (
        <table className="data">
          <thead>
            <tr>
              <th>Image</th>
              <th>Prediction</th>
              <th>Confidence</th>
              <th>Correction</th>
              <th>When</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {items.map((p) => (
              <tr key={p.prediction_id}>
                <td>
                  <img
                    className="history-thumb"
                    src={p.thumbnail_url}
                    alt=""
                    loading="lazy"
                    onError={(e) => {
                      e.currentTarget.style.visibility = "hidden";
                    }}
                  />
                </td>
                <td>{p.predicted_car_model || <span className="muted">—</span>}</td>
                <td>
                  <ConfidenceBadge
                    confidence={p.confidence}
                    uncertain={p.uncertain}
                    outcome={p.outcome}
                  />
                </td>
                <td>
                  {p.correction ? (
                    <span className="muted">{p.correction.correct_car_model}</span>
                  ) : (
                    <span className="muted">—</span>
                  )}
                </td>
                <td className="muted">{new Date(p.created_at).toLocaleString()}</td>
                <td>
                  <Link to={`/history/${p.prediction_id}`}>Open</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {pages > 1 && (
        <div className="toolbar" style={{ marginTop: "1rem" }}>
          <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
            Previous
          </button>
          <span className="muted">
            Page {page} of {pages}
          </span>
          <button disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>
            Next
          </button>
        </div>
      )}
    </div>
  );
}
