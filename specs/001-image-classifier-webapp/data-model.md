# Phase 1 Data Model: Interactive Car Image Classifier Web Application

**Date**: 2026-08-09 | **Plan**: [plan.md](./plan.md) | **Schema**: `img_classifier` (MySQL 8.0)

Derived from the Key Entities and Functional Requirements in [spec.md](./spec.md). No table holds
image bytes — Constitution Principle II confines those to MinIO, and every reference here is a
bucket plus an object key.

## Entity overview

```text
car_models ─┬─< model_version_classes >─┬─ model_versions
            │                           │
            ├─< images >────────────────┴─< predictions >──< corrections
            │        (class label)              │
            └───────────────────────────────────┘
                    (predicted class)

diagnostic_records   (standalone, capped)
```

---

## `car_models`

The canonical list of recognized car labels. Populated from the active model's `model_info.json`
sidecar, never from a directory listing (FR-020, FR-021).

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `SMALLINT UNSIGNED` | PK, auto-increment | |
| `name` | `VARCHAR(100)` | NOT NULL, UNIQUE | e.g. `Rolls Royce` |
| `created_at` | `DATETIME(6)` | NOT NULL | |

Seeded with the seven current labels. Adding a label is a data operation, never a code change.

## `model_versions`

A trained artifact available for inference.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `INT UNSIGNED` | PK, auto-increment | |
| `identifier` | `VARCHAR(120)` | NOT NULL, UNIQUE | e.g. `model.pth@2026-08-09` |
| `artifact_path` | `VARCHAR(512)` | NOT NULL | Location of the `.pth` |
| `input_width` | `SMALLINT UNSIGNED` | NOT NULL | From sidecar `input_size` |
| `input_height` | `SMALLINT UNSIGNED` | NOT NULL | From sidecar `input_size` |
| `validation_accuracy` | `DECIMAL(5,4)` | NULL | e.g. `0.8941` |
| `is_active` | `BOOLEAN` | NOT NULL, default false | Exactly one row true |
| `created_at` | `DATETIME(6)` | NOT NULL | |

## `model_version_classes`

The **positional** mapping from a model's output index to a car label. This table exists because the
mapping is by position: a mismatch silently mislabels every prediction rather than failing loudly
(Constitution III, FR-021).

| Column | Type | Constraints |
|--------|------|-------------|
| `model_version_id` | `INT UNSIGNED` | PK part, FK → `model_versions.id` ON DELETE CASCADE |
| `position` | `SMALLINT UNSIGNED` | PK part — the model's output index, 0-based |
| `car_model_id` | `SMALLINT UNSIGNED` | NOT NULL, FK → `car_models.id` |

- `UNIQUE (model_version_id, car_model_id)` — a label appears at most once per model version.
- Rows are written from the sidecar's class array in order. Positions must be contiguous from 0.

## `images`

Every stored picture: migrated dataset images and user uploads alike.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `BIGINT UNSIGNED` | PK, auto-increment | |
| `bucket` | `VARCHAR(63)` | NOT NULL | MinIO bucket |
| `object_key` | `VARCHAR(512)` | NOT NULL, UNIQUE | Full-size object |
| `thumbnail_key` | `VARCHAR(512)` | NULL, UNIQUE | 256 px longest edge |
| `scope` | `ENUM('train','evaluation','upload')` | NOT NULL | The split |
| `car_model_id` | `SMALLINT UNSIGNED` | NULL, FK → `car_models.id` | Set for dataset images; NULL for uploads |
| `original_filename` | `VARCHAR(255)` | NULL | |
| `content_type` | `VARCHAR(64)` | NOT NULL | `image/jpeg`, `image/png`, … |
| `width` | `INT UNSIGNED` | NULL | |
| `height` | `INT UNSIGNED` | NULL | |
| `size_bytes` | `INT UNSIGNED` | NOT NULL | ≤ 10 485 760 (FR-003) |
| `content_sha256` | `CHAR(64)` | NOT NULL | Hex digest of raw bytes |
| `ingested_at` | `DATETIME(6)` | NOT NULL | |
| `last_submitted_at` | `DATETIME(6)` | NULL | Refreshed on dedup reuse (FR-029) |
| `upload_dedup_key` | `CHAR(64)` | Generated, UNIQUE | See below |

**Deduplication key.** FR-025 requires byte-identical *uploads* to collapse to one stored image, but
the dataset must tolerate identical files appearing under different classes. MySQL has no partial
index, so the constraint is scoped with a generated column whose value is `NULL` outside upload
scope — and MySQL's unique indexes ignore `NULL`s:

```sql
upload_dedup_key CHAR(64)
  GENERATED ALWAYS AS (IF(scope = 'upload', content_sha256, NULL)) STORED,
UNIQUE KEY uq_images_upload_dedup (upload_dedup_key)
```

**Indexes**

- `INDEX (scope, ingested_at)` — retention selection.
- `INDEX (car_model_id, scope, id)` — gallery paging by class and split.
- `INDEX (content_sha256)` — checksum lookup before insert.

**Validation rules**

- `size_bytes` ≤ 10 MB, rejected before insert (FR-003).
- `content_type` restricted to JPEG, PNG, BMP, TIFF.
- `car_model_id` MUST be non-null when `scope` is `train` or `evaluation`; NULL when `upload`.

## `predictions`

One classification attempt — successful or failed (FR-012, FR-023).

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `BIGINT UNSIGNED` | PK, auto-increment | |
| `image_id` | `BIGINT UNSIGNED` | NOT NULL, FK → `images.id` ON DELETE CASCADE | |
| `model_version_id` | `INT UNSIGNED` | NOT NULL, FK → `model_versions.id` | |
| `outcome` | `ENUM('succeeded','failed')` | NOT NULL | |
| `predicted_car_model_id` | `SMALLINT UNSIGNED` | NULL, FK → `car_models.id` | Success only |
| `confidence` | `DECIMAL(6,5)` | NULL | `0.00000`–`1.00000`; success only |
| `ranked_results` | `JSON` | NULL | Top 3: `[{"car_model":"Swift","confidence":0.93}, …]` |
| `failure_reason` | `VARCHAR(255)` | NULL | Failure only |
| `created_at` | `DATETIME(6)` | NOT NULL | |

**Integrity constraint** — the two outcomes are mutually exclusive in their required fields:

```sql
CONSTRAINT ck_predictions_outcome CHECK (
  (outcome = 'succeeded'
     AND predicted_car_model_id IS NOT NULL
     AND confidence IS NOT NULL
     AND failure_reason IS NULL)
  OR
  (outcome = 'failed'
     AND predicted_car_model_id IS NULL
     AND confidence IS NULL
     AND failure_reason IS NOT NULL)
)
```

**Indexes**: `INDEX (created_at DESC)` for newest-first history; `INDEX (outcome)` for failure
counts; `INDEX (predicted_car_model_id)` for the history filter.

**Derived, not stored**: uncertainty. A prediction is presented as uncertain when
`confidence < 0.70` (FR-004). The threshold lives in configuration and is applied at read time, so
it is not duplicated into every row.

## `corrections`

A user-supplied true label for a prediction judged wrong (FR-014).

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | `BIGINT UNSIGNED` | PK, auto-increment |
| `prediction_id` | `BIGINT UNSIGNED` | NOT NULL, **UNIQUE**, FK → `predictions.id` ON DELETE CASCADE |
| `correct_car_model_id` | `SMALLINT UNSIGNED` | NOT NULL, FK → `car_models.id` |
| `created_at` | `DATETIME(6)` | NOT NULL |
| `updated_at` | `DATETIME(6)` | NOT NULL |

`UNIQUE (prediction_id)` enforces at most one correction per prediction; re-submitting updates it.
A correction may only attach to a prediction whose `outcome` is `succeeded` — correcting a failed
attempt is meaningless.

## `diagnostic_records`

Durable, capped record of failed operations (FR-022, FR-028).

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | `BIGINT UNSIGNED` | PK, auto-increment | |
| `occurred_at` | `DATETIME(6)` | NOT NULL | |
| `operation` | `VARCHAR(100)` | NOT NULL | `classify`, `storage_read`, `model_load`, `migration_transfer` |
| `failure_category` | `VARCHAR(100)` | NOT NULL | `cuda_error`, `storage_unavailable`, `decode_error`, … |
| `detail` | `TEXT` | NULL | Message and context |

`INDEX (occurred_at)`. Capped at the 200 most recent rows.

---

## Retention rules

Two **independent** counters of 200, per FR-026, FR-027, FR-028.

| Scope | Cap | Ordering key | Cascade |
|-------|-----|--------------|---------|
| `images` where `scope = 'upload'` | 200 | `COALESCE(last_submitted_at, ingested_at)` | Deletes its `predictions`, which delete their `corrections` |
| `diagnostic_records` | 200 | `occurred_at` | None |

**The dataset is exempt.** Every retention query MUST filter `scope = 'upload'`. Without that
filter, a cap intended for uploads would delete the 3,352 training and 812 evaluation images, which
FR-027 forbids absolutely and SC-010 verifies by count.

**Write ordering** (Research Decision 8): delete database rows and commit *before* removing MinIO
objects. A crash between the two leaves an orphaned object — reclaimable waste — rather than a row
pointing at an object that no longer exists, which would surface to the user as a broken image.

## State transitions

**Image**

```text
(absent) → ingested ──[upload scope only, cap exceeded]──→ purged
              │
              └──[dataset scope]──→ ingested, permanently
```

**Prediction**

```text
attempted ──→ succeeded ──[user marks wrong]──→ corrected
    │                          │
    │                          └──[user changes label]──→ corrected (updated)
    └──→ failed          (no correction permitted)
```

Both terminal states are deleted when their parent image is purged by retention.

## Traceability

| Requirement | Where satisfied |
|---|---|
| FR-005, FR-006 | `images.bucket` + `object_key`; no binary column anywhere |
| FR-007, FR-011 | `images.scope` + `car_model_id` preserve label and split for all 4,164 |
| FR-012, FR-023 | `predictions.outcome` with the mutually-exclusive CHECK constraint |
| FR-014 | `corrections`, unique per prediction |
| FR-015 | Accuracy = corrections vs. successful predictions, over retained rows only |
| FR-020, FR-021 | `car_models` + `model_version_classes.position` |
| FR-022, FR-028 | `diagnostic_records`, capped at 200 |
| FR-025, FR-029 | `upload_dedup_key` generated column; `last_submitted_at` refresh |
| FR-026, FR-027 | Retention table above; mandatory `scope = 'upload'` filter |
