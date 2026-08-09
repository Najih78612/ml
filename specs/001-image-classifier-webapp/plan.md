# Implementation Plan: Interactive Car Image Classifier Web Application

**Branch**: `001-image-classifier-webapp` | **Date**: 2026-08-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-image-classifier-webapp/spec.md`

## Summary

Deliver a local web application that classifies car photos against the seven-class model already
trained in this project, backed by centralized image storage and a queryable metadata store.

The approach: a FastAPI service loads the existing PyTorch artifact once at startup under the
constitution-mandated cuDNN-disabled configuration, and exposes a versioned HTTP contract. A React
client talks only to that contract. All image bytes — the 4,164 migrated dataset images and every
user upload — live in MinIO, with MySQL holding metadata, prediction records, and corrections. Image
bytes reach the browser by streaming through the API rather than by presigned URL, because the
constitution forbids the client from connecting to object storage directly.

## Technical Context

**Language/Version**: Python 3.12.0 (backend, verified installed); Node.js 24.13.0 / npm 11.6.2
(frontend tooling, verified installed)

**Primary Dependencies**:

- Backend: FastAPI 0.128.0 *(installed)*, Uvicorn 0.40.0 *(installed)*, SQLAlchemy 2.0.41
  *(installed)*, Pydantic 2.11.7 *(installed)*, Pillow 11.3.0 *(installed)*, PyTorch 2.7.1+cu128 and
  torchvision 0.22.1+cu128 *(installed, pinned by constitution)*, `gurulearn` *(installed)*
- Backend to add: `minio`, `PyMySQL`, `alembic`, `pytest`, `python-multipart`
- Frontend: React 18 + Vite, plain `fetch` for the API client

**Storage**: MySQL 8.0 — schema `img_classifier`, running natively as Windows service `MySQL80`
*(verified running)*, administered with MySQL Workbench. MinIO for all image bytes, run as a Docker
container *(MinIO is not installed natively; Docker 28.5.1 verified running)*.

**Testing**: `pytest` + `httpx` *(httpx 0.28.1 installed)* for backend contract, integration, and
unit tests; Vitest for frontend component tests.

**Target Platform**: Windows 11 local development machine, single operator, not internet-facing.

**Project Type**: Web application — separate `backend/` and `frontend/` trees.

**Performance Goals**: Classification result within 5 s of submission for images up to 10 MB in 95%
of attempts (SC-002). Gallery first page within 2 s for the largest class of 814 images (SC-005).

**Constraints**:

- `torch.backends.cudnn.enabled = False` MUST be set before `gurulearn` is imported or a model is
  loaded, in every process that loads a model (Constitution III). Non-negotiable; violating it
  reintroduces intermittent CUDA faults.
- 6 GB VRAM on an RTX 3050. The inference process must be the sole GPU consumer; concurrent CUDA
  processes produce misleading, non-deterministic failures.
- Class names MUST come from the model's `*_info.json` sidecar, never from a directory listing —
  the output-index-to-class-name mapping is positional.
- The client may not hold MySQL or MinIO credentials, nor connect to either directly.

**Scale/Scope**: 4,164 dataset images (~46 MB) plus at most 200 retained uploads and 200 retained
diagnostic records. Single concurrent user. Largest single class is 814 images.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Principle | Gate | Pre-Phase 0 | Post-Phase 1 |
|---|-----------|------|-------------|--------------|
| I | Contract-First Service Boundaries | Client reaches MySQL/MinIO only through a versioned OpenAPI contract and holds no credentials | PASS | PASS |
| II | Object Storage Is the Image Source of Truth | All bytes in MinIO; MySQL holds metadata only; no BLOB columns; images addressed by bucket + key | PASS | PASS |
| III | Reproducible Inference Environment | Pinned torch/torchvision; cuDNN disabled before model load; classes read from sidecar | PASS | PASS |
| IV | Test-First for User-Facing Behavior | Failing test precedes implementation; error paths and a known-image correctness assertion covered | PASS | PASS |
| V | Externalized Configuration and Secrets | Credentials from environment; `.env` untracked; `.env.example` tracked with placeholders | PASS | PASS |

**Notable gate decisions:**

- **Principle I forced a design choice on image delivery.** The obvious optimization is issuing
  MinIO presigned URLs so the browser fetches bytes straight from object storage. That would have
  the client connecting to MinIO directly, which Principle I forbids. Images are therefore streamed
  through an API endpoint. At this scale — one user, 46 MB of data — the cost is negligible, and
  pre-generated thumbnails keep gallery pages within SC-005.
- **Principle II is satisfied by construction**: the schema defined in `data-model.md` has no binary
  column. Every image reference is a bucket plus an object key.
- **Principle III applies to the API process too**, not only to training. The cuDNN flag is set in
  the backend's configuration module, which is imported before any model-loading code path.
- **Repository hygiene**: this directory is not yet a git repository. When it is initialized, the
  constitution requires `.gitignore` to exclude `.env`, `*.pth`, and the image directories, since
  neither credentials, model artifacts, nor image files may be committed.

**Result: no violations. Complexity Tracking is empty.**

## Project Structure

### Documentation (this feature)

```text
specs/001-image-classifier-webapp/
├── plan.md              # This file
├── spec.md              # Feature specification
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output
│   └── api.md           # HTTP contract for /api/v1
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Created by /speckit-tasks, not by this command
```

### Source Code (repository root)

```text
backend/
├── src/
│   ├── main.py               # FastAPI app, lifespan model load, router mounting
│   ├── core/
│   │   ├── config.py         # env-backed settings; sets cudnn flag before torch use
│   │   ├── database.py       # SQLAlchemy engine and session lifecycle
│   │   └── logging.py        # structured diagnostic records (FR-022)
│   ├── models/
│   │   ├── orm.py            # Image, Prediction, Correction, ModelVersion, DiagnosticRecord
│   │   └── schemas.py        # Pydantic request/response models
│   ├── services/
│   │   ├── storage.py        # MinIO client: put, get, delete, thumbnail keys
│   │   ├── inference.py      # model load + predict; classes from sidecar
│   │   ├── retention.py      # 200-upload and 200-record caps (FR-026, FR-027, FR-028)
│   │   └── dedup.py          # SHA-256 checksum lookup and reuse (FR-025, FR-029)
│   └── api/
│       └── v1/
│           ├── predictions.py  # POST /predictions, GET /predictions
│           ├── images.py       # GET /images/{id}/content, /thumbnail
│           ├── dataset.py      # GET /dataset/classes, /dataset/images
│           ├── corrections.py  # POST /predictions/{id}/correction
│           └── health.py       # GET /health — model, storage, database reachability
├── migrations/                 # Alembic ordered, re-runnable migrations
└── tests/
    ├── contract/               # endpoint shape against contracts/api.md
    ├── integration/            # upload → predict → history → correct; retention; migration
    └── unit/                   # checksum, retention selection, class-order mapping

frontend/
├── src/
│   ├── main.jsx
│   ├── App.jsx
│   ├── api/client.js         # single module holding every API call
│   ├── components/           # UploadDropzone, ResultCard, ConfidenceBadge, ImageGrid
│   └── pages/                # ClassifyPage, HistoryPage, DatasetPage
└── tests/

infra/
├── docker-compose.yml        # MinIO only; MySQL runs natively as MySQL80
└── .env.example              # tracked placeholders for every variable (Principle V)

scripts/
└── migrate_dataset.py        # one-time, resumable train/ + test/ → MinIO migration

# Existing, unchanged at repository root:
#   a.py, model.pth, model_info.json, train/, test/, b.ipynb, *.png
```

**Structure Decision**: A two-tree web application layout (`backend/` + `frontend/`) is used because
the spec requires a React client and a Python inference service, and Principle I requires a hard
boundary between them. `infra/` holds the MinIO compose file and the tracked `.env.example`.
`scripts/` holds the one-time dataset migration, kept out of the request path because the
constitution forbids the API from performing training-adjacent bulk work on a request.

The existing root-level files are deliberately left in place. `a.py` remains the offline training
entry point and `model.pth` / `model_info.json` remain its outputs — the constitution separates
training from serving, so the backend consumes these artifacts without owning them. `train/` and
`test/` stay on disk until the migration is verified, per FR-010.

## Complexity Tracking

> No constitution violations. This section is intentionally empty.
