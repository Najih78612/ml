import { useEffect, useState } from "react";

import { classifyImage } from "../api/client.js";
import ErrorBanner from "../components/ErrorBanner.jsx";
import ResultCard from "../components/ResultCard.jsx";
import UploadDropzone from "../components/UploadDropzone.jsx";

export default function ClassifyPage() {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);

  // Revoke the previous object URL so repeated uploads don't leak blobs.
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  async function handleFile(file) {
    setError(null);
    setResult(null);
    setBusy(true);

    const nextPreview = URL.createObjectURL(file);
    setPreviewUrl((old) => {
      if (old) URL.revokeObjectURL(old);
      return nextPreview;
    });

    try {
      setResult(await classifyImage(file));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <h2>Classify a car photo</h2>
      <p className="muted">
        Upload a photo and the model will match it against the seven car models it
        was trained on.
      </p>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div style={{ margin: "1.25rem 0" }}>
        <UploadDropzone onFile={handleFile} disabled={busy} />
      </div>

      <ResultCard result={result} previewUrl={previewUrl} />
    </div>
  );
}
