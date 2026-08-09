import { useRef, useState } from "react";

const ACCEPTED = ["image/jpeg", "image/png", "image/bmp", "image/tiff"];
const MAX_BYTES = 10 * 1024 * 1024;

/**
 * File chooser with drag-and-drop.
 *
 * Client-side checks are a courtesy for instant feedback, not a security
 * boundary -- the server re-validates type, size, and decodability, and its
 * verdict is authoritative.
 */
export default function UploadDropzone({ onFile, disabled }) {
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState(null);
  const inputRef = useRef(null);

  function handle(file) {
    if (!file) return;

    if (!ACCEPTED.includes(file.type)) {
      setLocalError("That file type is not supported. Use JPEG, PNG, BMP, or TIFF.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setLocalError(
        `That image is ${(file.size / 1024 / 1024).toFixed(1)} MB. The limit is 10 MB.`,
      );
      return;
    }

    setLocalError(null);
    onFile(file);
  }

  return (
    <div>
      <div
        className={`dropzone ${dragging ? "dragging" : ""}`}
        onClick={() => !disabled && inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (!disabled) handle(e.dataTransfer.files?.[0]);
        }}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if ((e.key === "Enter" || e.key === " ") && !disabled) inputRef.current?.click();
        }}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED.join(",")}
          disabled={disabled}
          onChange={(e) => {
            handle(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <div>{disabled ? "Classifying…" : "Drop a car photo here, or click to choose"}</div>
        <div className="dropzone-hint">JPEG, PNG, BMP, or TIFF · up to 10 MB</div>
      </div>

      {localError && (
        <div className="error-banner" style={{ marginTop: "0.75rem" }} role="alert">
          <strong>{localError}</strong>
        </div>
      )}
    </div>
  );
}
