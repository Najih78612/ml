import { useState } from "react";

/**
 * Record the true label for a wrong prediction (FR-014).
 *
 * The class list is passed in from the server's canonical order rather than
 * hardcoded here, so adding a car model needs no frontend change (FR-020).
 */
export default function CorrectionForm({ classNames, current, onSubmit, disabled }) {
  const [choice, setChoice] = useState(current || "");
  const [saving, setSaving] = useState(false);

  const canSave = Boolean(choice) && !saving && !disabled;

  async function handleSubmit(event) {
    event.preventDefault();
    // Acceptance scenario US4-2: no label selected means nothing is stored.
    if (!choice) return;

    setSaving(true);
    try {
      await onSubmit(choice);
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="toolbar" style={{ marginTop: "0.5rem" }}>
      <label htmlFor="correct-model">Actually a</label>
      <select
        id="correct-model"
        value={choice}
        onChange={(e) => setChoice(e.target.value)}
        disabled={disabled || saving}
      >
        <option value="">— choose the correct model —</option>
        {(classNames || []).map((name) => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </select>
      <button type="submit" className="primary" disabled={!canSave}>
        {saving ? "Saving…" : current ? "Update correction" : "Save correction"}
      </button>
      {!choice && <span className="muted">Pick a model to enable saving.</span>}
    </form>
  );
}
