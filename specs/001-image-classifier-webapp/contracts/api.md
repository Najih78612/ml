# Phase 1 Contract: `/api/v1` HTTP Interface

**Date**: 2026-08-09 | **Plan**: [plan.md](./plan.md) | **Data model**: [data-model.md](../data-model.md)

The single boundary between the React client and everything else. Per Constitution Principle I the
client holds no MySQL or MinIO credentials and never addresses either directly — including image
bytes, which are streamed through this API rather than via presigned URLs (Research Decision 2).

Base path `/api/v1`. Breaking changes ship as `/api/v2`; this path is never mutated in place.
FastAPI generates the OpenAPI document for this contract at `/api/v1/openapi.json`.

## Conventions

- Requests and responses are `application/json` unless stated otherwise.
- Timestamps are ISO 8601 UTC, e.g. `2026-08-09T14:35:19.785Z`.
- Confidence values are floats in `[0, 1]`.
- Paging uses `page` (1-based) and `page_size` (default 50, max 200).

### Error shape

Every non-2xx response uses one shape, so the client renders failures uniformly (FR-019):

```json
{
  "error": {
    "code": "file_too_large",
    "message": "Image exceeds the 10 MB limit.",
    "detail": "Received 14.2 MB."
  }
}
```

| Code | Status | Meaning |
|------|--------|---------|
| `unsupported_media_type` | 415 | Not a JPEG, PNG, BMP, or TIFF |
| `file_too_large` | 413 | Over 10 MB |
| `undecodable_image` | 400 | Declared an image but failed to decode |
| `validation_error` | 422 | Malformed parameter or body |
| `not_found` | 404 | No such prediction, image, or class |
| `model_unavailable` | 503 | Model not loaded or inference failed |
| `storage_unavailable` | 503 | MinIO unreachable |
| `database_unavailable` | 503 | MySQL unreachable |

---

## Health

### `GET /health`

Reports reachability of each dependency so a failure is attributable rather than generic.

**200**

```json
{
  "status": "ok",
  "model": { "loaded": true, "identifier": "model.pth@2026-08-09", "classes": 7, "cudnn_enabled": false },
  "storage": { "reachable": true, "bucket": "img-classifier" },
  "database": { "reachable": true, "schema": "img_classifier" }
}
```

**503** — same shape with `"status": "degraded"` and the failing dependency marked false.

`cudnn_enabled` is surfaced deliberately: Constitution Principle III requires it to be `false`, and
exposing it makes a regression observable instead of silent.

---

## Classification

### `POST /predictions`

Classify an uploaded image. `multipart/form-data` with one part, `file`.

Behavior: validate type and size → compute SHA-256 → reuse an existing upload on checksum match and
refresh its recency (FR-025, FR-029), otherwise store the image and its thumbnail → run inference →
persist the attempt → enforce the 200-upload cap (FR-026).

**201**

```json
{
  "prediction_id": 412,
  "image_id": 987,
  "outcome": "succeeded",
  "predicted_car_model": "Swift",
  "confidence": 0.9312,
  "uncertain": false,
  "ranked_results": [
    { "car_model": "Swift", "confidence": 0.9312 },
    { "car_model": "Hyundai Creta", "confidence": 0.0402 },
    { "car_model": "Tata Safari", "confidence": 0.0161 }
  ],
  "model_version": "model.pth@2026-08-09",
  "deduplicated": false,
  "created_at": "2026-08-09T14:35:19.785Z"
}
```

`uncertain` is `true` when `confidence < 0.70` (FR-004). The client renders the warning from this
field rather than re-deriving the threshold, so the rule lives in exactly one place.

`deduplicated` is `true` when the bytes matched an already-stored upload — the caller still gets a
new `prediction_id`, satisfying FR-025's requirement that the attempt be recorded separately.

**201 with a failed outcome** — inference failed but the attempt was still recorded (FR-023):

```json
{
  "prediction_id": 413,
  "image_id": 988,
  "outcome": "failed",
  "failure_reason": "cuda_error",
  "model_version": "model.pth@2026-08-09",
  "created_at": "2026-08-09T14:36:02.104Z"
}
```

**Errors**: 415, 413, 400, 503.

---

## History

### `GET /predictions`

Newest-first history (FR-013). At most 200 uploads are retained, so this never exceeds that.

| Query | Type | Notes |
|-------|------|-------|
| `car_model` | string | Filter by predicted label |
| `outcome` | `succeeded` \| `failed` | Filter by outcome |
| `page`, `page_size` | int | Paging |

**200**

```json
{
  "items": [
    {
      "prediction_id": 412,
      "image_id": 987,
      "thumbnail_url": "/api/v1/images/987/thumbnail",
      "outcome": "succeeded",
      "predicted_car_model": "Swift",
      "confidence": 0.9312,
      "uncertain": false,
      "correction": null,
      "created_at": "2026-08-09T14:35:19.785Z"
    }
  ],
  "page": 1,
  "page_size": 50,
  "total": 137
}
```

### `GET /predictions/{id}`

Full detail for one entry, including the ranked results and a link to the full-size image, backing
the history detail view in FR-013.

**200**

```json
{
  "prediction_id": 412,
  "image_id": 987,
  "image_url": "/api/v1/images/987/content",
  "thumbnail_url": "/api/v1/images/987/thumbnail",
  "original_filename": "my-car.jpg",
  "outcome": "succeeded",
  "predicted_car_model": "Swift",
  "confidence": 0.9312,
  "uncertain": false,
  "ranked_results": [
    { "car_model": "Swift", "confidence": 0.9312 },
    { "car_model": "Hyundai Creta", "confidence": 0.0402 },
    { "car_model": "Tata Safari", "confidence": 0.0161 }
  ],
  "correction": { "correct_car_model": "Tata Safari", "created_at": "2026-08-09T14:40:00.000Z" },
  "model_version": "model.pth@2026-08-09",
  "created_at": "2026-08-09T14:35:19.785Z"
}
```

**404** when the prediction does not exist or has been purged by retention.

### `GET /predictions/stats`

Observed accuracy and failure counts (FR-015, FR-024). The window is stated explicitly rather than
implied, because retention caps what can be counted.

**200**

```json
{
  "window": "retained predictions only (max 200 uploads)",
  "total_retained": 137,
  "succeeded": 131,
  "failed": 6,
  "reviewed": 42,
  "correct": 37,
  "observed_accuracy": 0.8809
}
```

`observed_accuracy` is `correct / reviewed` and is `null` when `reviewed` is 0 — never defaulted to
zero, which would read as "the model is broken" rather than "nothing has been reviewed".

---

## Corrections

### `POST /predictions/{id}/correction`

Record the true label for a prediction judged wrong (FR-014). Idempotent: re-posting updates.

```json
{ "correct_car_model": "Tata Safari" }
```

**200** — returns the stored correction.
**404** — unknown prediction. **422** — unknown label, or the prediction's outcome is `failed`.

---

## Images

Bytes are streamed from MinIO through the API. Responses carry `Cache-Control: private, max-age=3600`
and an `ETag` of the content checksum.

### `GET /images/{id}/content`

**200** — the image, with its stored `Content-Type`.
**404** — unknown id, or the object is missing from storage. The client shows a placeholder and
keeps the surrounding view working (FR-018).
**503** — storage unreachable.

### `GET /images/{id}/thumbnail`

**200** — JPEG, longest edge 256 px. Falls back to full content if no thumbnail exists.

---

## Dataset

### `GET /dataset/classes`

Per-class counts, split by scope (FR-016). Counts stay visible because the dataset is materially
imbalanced and that affects how confidence should be read.

**200**

```json
{
  "classes": [
    { "car_model": "Audi",            "train": 814, "evaluation": 199 },
    { "car_model": "Hyundai Creta",   "train": 271, "evaluation": 67 },
    { "car_model": "Mahindra Scorpio","train": 316, "evaluation": 75 },
    { "car_model": "Rolls Royce",     "train": 311, "evaluation": 74 },
    { "car_model": "Swift",           "train": 424, "evaluation": 101 },
    { "car_model": "Tata Safari",     "train": 441, "evaluation": 106 },
    { "car_model": "Toyota Innova",   "train": 775, "evaluation": 190 }
  ],
  "totals": { "train": 3352, "evaluation": 812, "all": 4164 }
}
```

### `GET /dataset/images`

Paged gallery (FR-016, FR-017). Paging is mandatory — the largest class holds 814 images and SC-005
allows 2 seconds for a first page.

| Query | Type | Notes |
|-------|------|-------|
| `car_model` | string | Required |
| `split` | `train` \| `evaluation` | Optional |
| `page`, `page_size` | int | Default 50 |

**200**

```json
{
  "items": [
    { "image_id": 12, "thumbnail_url": "/api/v1/images/12/thumbnail", "car_model": "Swift", "split": "train" }
  ],
  "page": 1,
  "page_size": 50,
  "total": 424
}
```

---

## Contract test checklist

Principle IV requires these to be written and failing before implementation:

- [ ] `POST /predictions` with a known Swift image returns `succeeded` and `predicted_car_model: "Swift"`
- [ ] `POST /predictions` with a text file returns 415, and writes no prediction row
- [ ] `POST /predictions` over 10 MB returns 413
- [ ] `POST /predictions` twice with identical bytes returns `deduplicated: true` on the second and two distinct `prediction_id`s
- [ ] A prediction with confidence below 0.70 returns `uncertain: true`; at or above, `false`
- [ ] Inference failure yields 201 with `outcome: "failed"` and a persisted row, not a 500
- [ ] `GET /predictions` returns newest-first and honours `car_model` and `outcome` filters
- [ ] `GET /predictions/stats` returns `observed_accuracy: null` when `reviewed` is 0
- [ ] `POST /predictions/{id}/correction` twice updates rather than duplicating
- [ ] Correcting a `failed` prediction returns 422
- [ ] `GET /images/{id}/content` for an id whose object is absent returns 404, not 500
- [ ] `GET /dataset/classes` totals equal 3352 / 812 / 4164 after migration
- [ ] After 201 uploads, `GET /predictions` total is 200 and `GET /dataset/classes` still totals 4164
- [ ] `GET /health` reports `cudnn_enabled: false`
