# Quickstart & Validation Guide

**Date**: 2026-08-09 | **Plan**: [plan.md](./plan.md) | **Contract**: [contracts/api.md](./contracts/api.md)

How to bring the stack up and prove the feature works end to end. Commands are PowerShell, run from
the repository root `C:\ml and data science\image classifier`.

This is a run-and-verify guide. Implementation details belong in `tasks.md`.

## ⚠️ `python` does not work on this machine

Bare `python` resolves to the Microsoft Store alias stub and fails with *"Python
was not found"*; there is no `py` launcher either. Use the real interpreter. Set
this once per shell so every command below works as written:

```powershell
$PY = "C:\Users\najih\AppData\Local\Programs\Python\Python312\python.exe"
```

## Prerequisites

Already verified present on this machine:

| Requirement | Verified |
|---|---|
| Python 3.12.0 with `torch 2.7.1+cu128`, `torchvision 0.22.1+cu128` | yes |
| FastAPI, Uvicorn, SQLAlchemy, Pydantic, Pillow, httpx | yes |
| Node.js 24.13.0 / npm 11.6.2 | yes |
| Docker 28.5.1, daemon running | yes |
| MySQL 8.0, service `MySQL80` running | yes |
| Trained artifact `model.pth` + `model_info.json` | yes |

Still to install:

```powershell
& $PY -m pip install minio PyMySQL alembic pytest python-multipart
```

> **Do not** reinstall or upgrade `torch` or `torchvision`. The `+cu128` builds are pinned by
> Constitution Principle III; replacing them reintroduces the intermittent CUDA faults.

## 1. Configure

Copy the tracked template and fill in real values. `.env` is never committed (Principle V).

```powershell
Copy-Item infra\.env.example .env
```

Expected variables: `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB`,
`MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_BUCKET`, `MODEL_PATH`,
`UNCERTAINTY_THRESHOLD`, `MAX_UPLOAD_BYTES`, `UPLOAD_RETENTION_LIMIT`,
`DIAGNOSTIC_RETENTION_LIMIT`.

## 2. Start MinIO

```powershell
docker compose -f infra\docker-compose.yml up -d
docker compose -f infra\docker-compose.yml ps
```

**Expected**: the MinIO container is `running`. Console reachable at <http://localhost:9001>, API at
`localhost:9000`.

## 3. Create the database schema

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p -e "CREATE DATABASE IF NOT EXISTS img_classifier CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
```

Then apply migrations:

```powershell
cd backend; & $PY -m alembic upgrade head; cd ..
```

**Expected**: tables `car_models`, `model_versions`, `model_version_classes`, `images`,
`predictions`, `corrections`, `diagnostic_records` exist. Confirm in MySQL Workbench against the
`img_classifier` schema.

## 4. Migrate the dataset into MinIO

```powershell
& $PY scripts\migrate_dataset.py
```

**Expected output**: per-class counts matching the source, a total of **3,352 training** and
**812 evaluation** images, and an explicit empty failure list.

**Verify nothing was lost or moved:**

```powershell
(Get-ChildItem train -Recurse -File).Count   # must still be 3352
(Get-ChildItem test  -Recurse -File).Count   # must still be 812
```

Both must be unchanged — FR-010 forbids the migration from deleting or modifying the originals.
Removing them is a separate, explicit decision made only after this verification passes.

**Verify resumability (FR-009, SC-009):**

```powershell
& $PY scripts\migrate_dataset.py
```

**Expected**: reports the dataset as already complete and transfers **zero** images.

## 5. Run the backend

```powershell
& $PY -m uvicorn backend.src.main:app --reload --port 8000
```

**Expected**: startup logs show the model loading once, and:

```powershell
Invoke-RestMethod http://localhost:8000/api/v1/health
```

returns `status: ok` with `model.loaded: true`, `classes: 7`, and — importantly —
**`cudnn_enabled: false`**. If that reads `true`, stop: Principle III is being violated and
intermittent CUDA faults will follow.

Interactive contract docs: <http://localhost:8000/docs>.

## 6. Run the frontend

```powershell
cd frontend; npm install; npm run dev
```

**Expected**: Vite serves on <http://localhost:5173> and proxies `/api` to port 8000.

---

## Validation scenarios

Each maps to a user story and its success criteria. Run in order.

### V1 — Classify a photo (US1, SC-001, SC-002)

Open <http://localhost:5173>, upload `31.jpg` or `car.jpg` from the repository root.

**Pass**: a car model, a confidence value, and three ranked alternatives appear within 5 seconds.
Predictions below 70% confidence are visibly marked uncertain; at or above, they are not.

### V2 — Reject bad input (US1, SC-006)

Upload a `.txt` file, then an image over 10 MB.

**Pass**: 415 and 413 respectively, each with a readable message naming the accepted formats or the
size limit. No prediction row is created for either. No raw stack trace reaches the browser.

### V3 — Browse the dataset (US2, SC-005)

Open the dataset page and select **Audi** (the largest class, 814 images).

**Pass**: per-class counts match the table in the contract, totalling 4,164. The first page renders
within 2 seconds and pages rather than loading the whole class.

### V4 — History and detail (US3)

Make several predictions, then open the history tab.

**Pass**: entries appear newest-first with thumbnail, predicted model, confidence, and time.
Filtering by car model narrows the list. Opening an entry shows the submitted image at full size
with its complete ranked results.

### V5 — Deduplication (FR-025, SC-011)

Upload the same file twice.

**Pass**: the second response carries `deduplicated: true` with a **new** `prediction_id`. History
shows two entries. Stored object count in MinIO is unchanged by the second upload.

### V6 — Correct a prediction (US4, SC-007)

Mark a prediction wrong and select the true model. Then check `/api/v1/predictions/stats`.

**Pass**: the correction is stored and shown. `observed_accuracy` equals `correct / reviewed` and is
labelled with the window it covers. With nothing reviewed, it is `null`, not `0`.

### V7 — Retention, and dataset survival (FR-026, FR-027, SC-010)

Upload 201 distinct images (a scripted loop is fine).

**Pass**, all three:

1. `GET /api/v1/predictions` reports `total: 200` — the oldest upload and its prediction are gone.
2. `GET /api/v1/dataset/classes` **still totals 4,164**.
3. `train/` and `test/` on disk are still 3,352 and 812 files.

> This is the highest-consequence check in the guide. A retention query missing its
> `scope = 'upload'` filter would delete the entire dataset. Verify by count, never by sampling.

### V8 — Failure is recorded, not swallowed (FR-023, SC-012)

Stop the MinIO container, attempt an upload, restart it.

**Pass**: the user sees a specific storage-unavailable message, the failed attempt is visible in
history as a failure, and it is **still visible after restarting the backend** — the record is
durable, not in memory.

---

## Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| `Python was not found; run without arguments to install from the Microsoft Store` | Bare `python` hits the Store alias stub; no `py` launcher on this machine | Use `$PY` as defined at the top of this guide, or reorder PATH so `…\Programs\Python\Python312\` precedes `…\Microsoft\WindowsApps\` |
| `CUDA error: illegal memory access`, `misaligned address`, or `CUDNN_STATUS_EXECUTION_FAILED` | cuDNN re-enabled, or another process is using the GPU | Confirm `/health` shows `cudnn_enabled: false`; confirm with `nvidia-smi` that this is the only CUDA process |
| Predictions return the wrong label consistently | Class order taken from a directory listing instead of `model_info.json` | The mapping is positional — read it from the sidecar (FR-021) |
| `Can't connect to MySQL` | `MySQL80` service stopped | `Get-Service MySQL80` then `Start-Service MySQL80` |
| `S3 operation failed` / connection refused on 9000 | MinIO container not running | `docker compose -f infra\docker-compose.yml up -d` |
| Gallery slow or times out | Thumbnails missing, serving full images | Re-run the migration to generate thumbnails |
| `ModuleNotFoundError: python_multipart` | Upload parsing dependency missing | `& $PY -m pip install python-multipart` |
