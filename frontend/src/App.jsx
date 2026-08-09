import { useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";

import { getHealth } from "./api/client.js";
import ClassifyPage from "./pages/ClassifyPage.jsx";
import DatasetPage from "./pages/DatasetPage.jsx";
import HistoryDetail from "./pages/HistoryDetail.jsx";
import HistoryPage from "./pages/HistoryPage.jsx";

function HealthPill() {
  const [health, setHealth] = useState(null);

  useEffect(() => {
    let cancelled = false;
    getHealth()
      .then((h) => !cancelled && setHealth(h))
      .catch(() => !cancelled && setHealth({ status: "degraded" }));
    return () => {
      cancelled = true;
    };
  }, []);

  if (!health) return null;

  const ok = health.status === "ok";
  const parts = [];
  if (health.model && !health.model.loaded) parts.push("model");
  if (health.storage && !health.storage.reachable) parts.push("storage");
  if (health.database && !health.database.reachable) parts.push("database");

  return (
    <span className={`pill ${ok ? "pill-ok" : "pill-bad"}`} title={ok ? "" : `Unavailable: ${parts.join(", ")}`}>
      {ok ? "systems ok" : `degraded: ${parts.join(", ") || "unknown"}`}
    </span>
  );
}

export default function App() {
  return (
    <div className="app">
      <header className="app-header">
        <h1>Car Image Classifier</h1>
        <nav>
          <NavLink to="/classify">Classify</NavLink>
          <NavLink to="/history">History</NavLink>
          <NavLink to="/dataset">Dataset</NavLink>
        </nav>
        <HealthPill />
      </header>

      <main className="app-main">
        <Routes>
          <Route path="/" element={<Navigate to="/classify" replace />} />
          <Route path="/classify" element={<ClassifyPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/history/:id" element={<HistoryDetail />} />
          <Route path="/dataset" element={<DatasetPage />} />
        </Routes>
      </main>
    </div>
  );
}
