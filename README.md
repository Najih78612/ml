# Car Image Classifier

A local full-stack application that classifies car photographs against a
seven-class PyTorch model, with all image data held in object storage and
metadata in MySQL.

Recognized models: **Audi, Hyundai Creta, Mahindra Scorpio, Rolls Royce, Swift,
Tata Safari, Toyota Innova.**

## ⚠️ Two rules that are not negotiable

**1. Never re-enable cuDNN.** `backend/src/core/config.py` sets
`torch.backends.cudnn.enabled = False` at import time. On this GPU/driver/cuDNN
combination, leaving it on produces intermittent, non-deterministic CUDA faults
in the convolution path — three distinct signatures were observed on identical
code before the cause was isolated:

```
RuntimeError: CUDA error: an illegal memory access was encountered
RuntimeError: CUDA error: misaligned address
RuntimeError: cuDNN error: CUDNN_STATUS_EXECUTION_FAILED
```

`GET /api/v1/health` reports `model.cudnn_enabled`; it must read `false`. Do not
change the `torch==2.7.1+cu128` / `torchvision==0.22.1+cu128` pins.

**2. Retention applies to uploads only.** Two independent caps of 200 govern user
uploads and diagnostic records. The migrated dataset — 3,352 training and 812
evaluation images — is exempt and must never be touched by retention. Every
retention query filters `scope = 'upload'`; removing that filter destroys the
dataset, which lives only in MinIO once the local folders are gone.

## Architecture

```
React (Vite)  ──HTTP──>  FastAPI  ──>  MySQL   (metadata only, no image bytes)
                            │
                            └────────>  MinIO   (every image byte)
```

The browser never contacts MySQL or MinIO. Image bytes stream through
`/api/v1/images/{id}/content`; presigned URLs are deliberately not used.

## ⚠️ Use the full Python path on this machine

Bare `python` resolves to the Microsoft Store alias stub
(`…\WindowsApps\python.exe`) and fails with *"Python was not found"*. There is no
`py` launcher either. Every command below uses the real interpreter:

```
C:\Users\najih\AppData\Local\Programs\Python\Python312\python.exe
```

To use a bare `python` instead, either put
`C:\Users\najih\AppData\Local\Programs\Python\Python312\` **above**
`…\Microsoft\WindowsApps\` in your PATH, or turn off the alias under
*Settings → Apps → Advanced app settings → App execution aliases*.

A convenient shorthand for the current PowerShell session:

```powershell
Set-Alias py312 "C:\Users\najih\AppData\Local\Programs\Python\Python312\python.exe"
```

## Setup

```powershell
$PY = "C:\Users\najih\AppData\Local\Programs\Python\Python312\python.exe"

# 1. Dependencies (do NOT let this touch torch/torchvision)
& $PY -m pip install minio PyMySQL alembic pytest python-multipart pydantic-settings

cd frontend; npm install; cd ..

# 2. Configuration
Copy-Item infra\.env.example .env    # then fill in real values

# 3. Object storage
docker compose -f infra\docker-compose.yml up -d

# 4. Database
mysql -u root -p < scripts\setup_database.sql     # edit the password inside first
cd backend; & $PY -m alembic upgrade head; cd ..

# 5. Dataset into MinIO (one time, resumable, non-destructive)
& $PY scripts\migrate_dataset.py
```

## Running

```powershell
$PY = "C:\Users\najih\AppData\Local\Programs\Python\Python312\python.exe"

& $PY -m uvicorn backend.src.main:app --reload --port 8000   # API on :8000
cd frontend; npm run dev                                      # UI  on :5173
```

- UI: <http://localhost:5173>
- API docs: <http://localhost:8000/docs>
- MinIO console: <http://localhost:9001>

Confirm the runtime before trusting results:

```powershell
Invoke-RestMethod http://localhost:8000/api/v1/health
```

`status: ok`, `model.loaded: true`, `model.cudnn_enabled: false`.

## Tests

```powershell
$PY = "C:\Users\najih\AppData\Local\Programs\Python\Python312\python.exe"

cd backend; & $PY -m pytest tests\ -m "not slow"    # 108 tests
cd frontend; npm test                                # 15 tests
```

GPU tests run **serially by design**. Do not add `pytest-xdist` — parallel CUDA
contexts on the 6 GB card reproduce exactly the misleading failures described
above.

## Layout

```
backend/src/core/       config (cuDNN flag), database, logging
backend/src/models/     ORM entities and Pydantic schemas
backend/src/services/   storage, inference, retention, dedup, thumbnails, registry
backend/src/api/v1/     predictions, images, dataset, corrections, health
backend/migrations/     Alembic — the only sanctioned way to change the schema
frontend/src/api/       the single module allowed to call the backend
scripts/                schema setup and the dataset migration
specs/                  specification, plan, data model, API contract, tasks
.specify/memory/        project constitution
```

Training stays offline and separate: `a.py` produces `model.pth` and its
`model_info.json` sidecar; the API only consumes them. Class names are read from
that sidecar and never from a directory listing — the output-index-to-name
mapping is positional, so a mismatch silently mislabels every prediction rather
than failing.

## Documentation

| Document | Contents |
|---|---|
| `.specify/memory/constitution.md` | Five binding principles |
| `specs/001-image-classifier-webapp/spec.md` | 29 requirements, 12 success criteria |
| `specs/001-image-classifier-webapp/plan.md` | Architecture and constitution gates |
| `specs/001-image-classifier-webapp/research.md` | 12 decisions with rejected alternatives |
| `specs/001-image-classifier-webapp/data-model.md` | Schema, constraints, retention rules |
| `specs/001-image-classifier-webapp/contracts/api.md` | HTTP contract |
| `specs/001-image-classifier-webapp/quickstart.md` | Validation scenarios V1–V8 |
