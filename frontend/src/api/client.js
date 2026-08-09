/**
 * The ONLY module that talks to the backend.
 *
 * CONSTITUTION PRINCIPLE I: the client holds no MySQL or MinIO credentials and
 * never addresses either directly. Keeping every call here makes that auditable
 * -- verifying compliance is a review of one file. Image bytes arrive through
 * /api/v1/images/... rather than from object storage.
 */

const BASE = "/api/v1";

/** Normalized error carrying the server's error envelope. */
export class ApiError extends Error {
  constructor({ code, message, detail, status }) {
    super(message || "Request failed.");
    this.name = "ApiError";
    this.code = code || "unknown_error";
    this.detail = detail || null;
    this.status = status;
  }
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${BASE}${path}`, options);
  } catch (cause) {
    // Network-level failure: the server never answered.
    throw new ApiError({
      code: "network_error",
      message: "Could not reach the server. Is the backend running on port 8000?",
      detail: String(cause),
      status: 0,
    });
  }

  if (response.status === 204) return null;

  const text = await response.text();
  let body = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }

  if (!response.ok) {
    const envelope = body && body.error ? body.error : {};
    throw new ApiError({
      code: envelope.code,
      message: envelope.message || `Request failed (${response.status}).`,
      detail: envelope.detail,
      status: response.status,
    });
  }

  return body;
}

// ------------------------------------------------------------------ health
export const getHealth = () => request("/health");

// ------------------------------------------------------------- predictions
export function classifyImage(file) {
  const form = new FormData();
  form.append("file", file);
  return request("/predictions", { method: "POST", body: form });
}

export function listPredictions({ carModel, outcome, page = 1, pageSize = 50 } = {}) {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (carModel) params.set("car_model", carModel);
  if (outcome) params.set("outcome", outcome);
  return request(`/predictions?${params}`);
}

export const getPrediction = (id) => request(`/predictions/${id}`);
export const getStats = () => request("/predictions/stats");

// ------------------------------------------------------------- corrections
export function submitCorrection(predictionId, correctCarModel) {
  return request(`/predictions/${predictionId}/correction`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ correct_car_model: correctCarModel }),
  });
}

// ----------------------------------------------------------------- dataset
export const getDatasetClasses = () => request("/dataset/classes");

export function listDatasetImages({ carModel, split, page = 1, pageSize = 50 }) {
  const params = new URLSearchParams({
    car_model: carModel,
    page: String(page),
    page_size: String(pageSize),
  });
  if (split) params.set("split", split);
  return request(`/dataset/images?${params}`);
}

// ------------------------------------------------------------------ images
// URL builders, not fetches -- <img src> streams through the API.
export const imageContentUrl = (id) => `${BASE}/images/${id}/content`;
export const imageThumbnailUrl = (id) => `${BASE}/images/${id}/thumbnail`;
