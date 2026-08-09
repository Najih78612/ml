import { useEffect, useState } from "react";

import { getDatasetClasses, listDatasetImages } from "../api/client.js";
import ErrorBanner from "../components/ErrorBanner.jsx";
import ImageGrid from "../components/ImageGrid.jsx";

const PAGE_SIZE = 50;

export default function DatasetPage() {
  const [classes, setClasses] = useState([]);
  const [totals, setTotals] = useState(null);
  const [selected, setSelected] = useState("");
  const [split, setSplit] = useState("");
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    getDatasetClasses()
      .then((d) => {
        setClasses(d.classes);
        setTotals(d.totals);
        if (d.classes.length) setSelected((s) => s || d.classes[0].car_model);
      })
      .catch(setError);
  }, []);

  useEffect(() => {
    if (!selected) return;
    setLoading(true);
    listDatasetImages({ carModel: selected, split: split || undefined, page, pageSize: PAGE_SIZE })
      .then((d) => {
        setItems(d.items);
        setTotal(d.total);
        setError(null);
      })
      .catch(setError)
      .finally(() => setLoading(false));
  }, [selected, split, page]);

  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div>
      <h2>Reference dataset</h2>
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div className="card">
        <table className="data">
          <thead>
            <tr>
              <th>Car model</th>
              <th>Training</th>
              <th>Evaluation</th>
            </tr>
          </thead>
          <tbody>
            {classes.map((c) => (
              <tr key={c.car_model}>
                <td>{c.car_model}</td>
                <td>{c.train}</td>
                <td>{c.evaluation}</td>
              </tr>
            ))}
            {totals && (
              <tr>
                <td>
                  <strong>Total</strong>
                </td>
                <td>
                  <strong>{totals.train}</strong>
                </td>
                <td>
                  <strong>{totals.evaluation}</strong>
                </td>
              </tr>
            )}
          </tbody>
        </table>
        {/* The spread is real and affects how confidence should be read, so it
            stays visible rather than being smoothed over. */}
        <p className="muted" style={{ fontSize: "0.85rem", marginTop: "0.75rem" }}>
          Classes are unevenly represented. A model sees far more of some cars
          than others, so confidence is not equally reliable across every class.
        </p>
      </div>

      <div className="toolbar">
        <select
          value={selected}
          onChange={(e) => {
            setSelected(e.target.value);
            setPage(1);
          }}
        >
          {classes.map((c) => (
            <option key={c.car_model} value={c.car_model}>
              {c.car_model}
            </option>
          ))}
        </select>

        <select
          value={split}
          onChange={(e) => {
            setSplit(e.target.value);
            setPage(1);
          }}
        >
          <option value="">Both splits</option>
          <option value="train">Training</option>
          <option value="evaluation">Evaluation</option>
        </select>

        <span className="muted">{total} images</span>
      </div>

      {loading ? <div className="empty-state">Loading…</div> : <ImageGrid items={items} />}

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
