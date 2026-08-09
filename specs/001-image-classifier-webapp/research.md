# Phase 0 Research: Interactive Car Image Classifier Web Application

**Date**: 2026-08-09 | **Plan**: [plan.md](./plan.md)

All Technical Context entries resolved — no `NEEDS CLARIFICATION` markers remain. Findings below are
grounded in a probe of the actual machine, not assumed defaults.

## Environment baseline (verified 2026-08-09)

| Component | Finding | Consequence |
|-----------|---------|-------------|
| Python | 3.12.0 | Backend runtime |
| FastAPI / Uvicorn / SQLAlchemy / Pydantic / Pillow / httpx | Already installed | No install work for the core stack |
| PyTorch | 2.7.1+cu128, CUDA available, RTX 3050 6 GB | Matches the constitution pin exactly |
| Node.js / npm | 24.13.0 / 11.6.2 | Frontend tooling ready |
| Docker | 28.5.1, daemon running | Available for MinIO |
| MySQL | Server 8.0, service `MySQL80` **running** | Usable directly; no container needed |
| MinIO | **Not installed** (`minio` and `mc` absent) | Must be provisioned |
| Missing Python packages | `minio`, `PyMySQL`, `alembic`, `pytest`, `python-multipart` | Explicit install step |
| Git | Installed, but this directory is **not** a repository | `.gitignore` work deferred to `git init` |

---

## Decision 1: Run MinIO in Docker, MySQL natively

**Decision**: Provision MinIO as a Docker container via `infra/docker-compose.yml`. Use the existing
native MySQL 8.0 service for the database; do **not** containerize it.

**Rationale**: MinIO is not installed and has no native Windows service here, so a container is the
lowest-friction way to get it running and reproducibly configured. MySQL is the opposite case — it
is already installed and running as `MySQL80`, and the spec calls for administering it with MySQL
Workbench, which is already pointed at that native instance. Containerizing MySQL would introduce a
second instance competing for port 3306 and split the user's data across two servers that Workbench
would show inconsistently.

**Alternatives considered**:

- *Both in Docker*: cleanest isolation, but creates the port-3306 conflict above and disconnects the
  database from the Workbench setup the user already has.
- *Both native*: MinIO ships a Windows binary, but it would need manual download, placement, and a
  hand-rolled service wrapper, none of which is reproducible from the repository.
- *S3 or another cloud object store*: violates the local, non-internet-facing scope.

## Decision 2: Stream image bytes through the API rather than issuing presigned URLs

**Decision**: Serve every image to the browser through `GET /api/v1/images/{id}/content` and
`/thumbnail`. Do not hand out MinIO presigned URLs.

**Rationale**: Constitution Principle I states the client "MUST NOT connect to MySQL or MinIO
directly". A presigned URL is precisely a browser-to-MinIO connection, so it fails the gate even
though it leaks no long-lived credential. The performance argument for presigning does not apply at
this scale: the entire dataset is 46 MB, there is one user, and pre-generated thumbnails keep the
gallery within the 2-second target in SC-005.

**Alternatives considered**:

- *Presigned URLs*: fastest path for bytes and removes load from the API, but breaches Principle I
  and would need an explicit constitutional amendment.
- *Serving MinIO through a reverse proxy on the same origin*: hides the direct connection rather
  than removing it; the browser is still talking to object storage.

## Decision 3: Pre-generate thumbnails at ingest

**Decision**: Generate a thumbnail (longest edge 256 px, JPEG) when an image is migrated or
uploaded, and store it in MinIO under a parallel `thumbnails/` key prefix. Galleries request
thumbnails; only the detail view requests full content.

**Rationale**: SC-005 requires the first page of the largest class (814 images) to load within 2
seconds. Streaming full-size images through the API for a grid would miss that comfortably.
Generating once at ingest costs one pass over 4,164 images during a migration that is already
iterating over all of them, and makes every subsequent page load cheap. Pillow 11.3.0 is already
installed.

**Alternatives considered**:

- *On-the-fly resizing per request*: no extra storage, but repeats CPU work on every page view and
  risks the 2-second budget on a cold cache.
- *Full images in the grid with browser-side scaling*: simplest to build, but transfers tens of MB
  to render one page.

## Decision 4: PyMySQL as the database driver

**Decision**: Use `PyMySQL` as the SQLAlchemy driver
(`mysql+pymysql://...`).

**Rationale**: PyMySQL is pure Python and installs on Windows without a compiler or MySQL client
headers. `mysqlclient` is faster but is a C extension that frequently fails to build on Windows
without Visual C++ build tools — a setup failure unrelated to this feature's actual work. At single-
user scale the driver's throughput is irrelevant.

**Alternatives considered**:

- *`mysqlclient`*: faster, but a Windows build-toolchain dependency for no measurable benefit here.
- *`mysql-connector-python`*: official, but historically weaker SQLAlchemy integration.

## Decision 5: Alembic for schema migrations

**Decision**: Manage the `img_classifier` schema with Alembic migrations checked into
`backend/migrations/`.

**Rationale**: The constitution requires schema changes to ship as "ordered, re-runnable migration
scripts" and explicitly rejects manual edits through MySQL Workbench as a delivery mechanism.
Alembic is the standard companion to the already-installed SQLAlchemy 2.0.41 and provides exactly
that ordering and repeatability.

**Alternatives considered**:

- *Hand-written `.sql` files applied in order*: satisfies the constitution but requires
  hand-maintaining the applied-version bookkeeping that Alembic provides.
- *`create_all()` from SQLAlchemy metadata*: convenient for a first build, but has no upgrade path
  and cannot express a schema change, so it fails the constitutional requirement outright.

## Decision 6: Load the model once at application startup, with cuDNN disabled first

**Decision**: Set `torch.backends.cudnn.enabled = False` in `backend/src/core/config.py`, which is
imported before any module that touches torch or `gurulearn`. Load the model once in the FastAPI
lifespan handler and hold it as a single application-scoped instance. Read class names and input
size from `model_info.json`.

**Rationale**: Constitution Principle III makes the cuDNN flag non-negotiable, and this project has
already demonstrated three distinct non-deterministic CUDA faults when it was absent. Loading once
avoids repeatedly paying the model-load cost and, more importantly, avoids multiple CUDA contexts on
a 6 GB device — a condition this project has already seen produce misleading failures. Reading class
names from the sidecar rather than from `train/` directory names is required because the mapping is
positional; a directory listing that differs by one entry silently mislabels every prediction.

**Alternatives considered**:

- *Load per request*: trivially correct in isolation but adds seconds of latency per call and
  multiplies GPU memory pressure.
- *A separate inference worker process*: better isolation for a multi-user service, but adds a
  second CUDA context on a 6 GB card and an IPC layer, for a single-user tool that needs neither.

## Decision 7: SHA-256 content checksum for deduplication

**Decision**: Compute a SHA-256 digest of the raw uploaded bytes, store it on the image row, and put
a unique index on it for upload-scope images. On a hit, reuse the stored image and refresh its
recency for retention ordering (FR-029).

**Rationale**: FR-025 requires detecting byte-identical uploads. A cryptographic digest gives an
exact-match test with no false positives, unlike perceptual hashing, which is designed to match
*similar* images and would wrongly collapse two genuinely different cars. SHA-256 over a file capped
at 10 MB is fast enough to be unnoticeable.

**Alternatives considered**:

- *MD5*: shorter and faster, but collision-prone and a common audit finding for no real gain here.
- *Perceptual hash (pHash)*: matches visually similar images, which is explicitly not the
  requirement and would silently discard distinct uploads.
- *Filename comparison*: trivially defeated; two different photos are routinely both `IMG_1234.jpg`.

## Decision 8: Enforce retention on write, deleting database row before object

**Decision**: Enforce the 200-upload cap inside the upload transaction. Select the oldest uploads
beyond the cap, delete their `Prediction` and `Image` rows, commit, then delete the corresponding
MinIO objects. Apply the same ordering to the 200-record diagnostic cap. Filter every retention
query by upload scope so dataset images can never be selected.

**Rationale**: Committing the database delete first means the worst case is an orphaned object in
MinIO — wasted bytes that a later sweep can reclaim. The opposite order risks a row pointing at an
object that no longer exists, which is a user-visible broken image. FR-027 forbids retention from
ever touching the dataset, so the scope filter is a correctness requirement, not an optimization:
without it, a cap intended for uploads would delete the 4,164 irreplaceable dataset images.

**Alternatives considered**:

- *A scheduled background sweep*: keeps the upload path fast, but allows the stored count to exceed
  200 between runs, which contradicts FR-026's phrasing that a new upload must not exceed the limit.
- *Deleting the object first*: inverts the failure mode into the user-visible one.

## Decision 9: Persist failed classification attempts as prediction rows

**Decision**: Give `Prediction` an `outcome` field (`succeeded` / `failed`) plus a nullable
`failure_reason`. Failed attempts are written as rows with no predicted class. Structured diagnostic
records are written to a separate capped table.

**Rationale**: FR-023 requires failures to be countable and comparable over time rather than
vanishing with the error message. Storing them in the same table as successes makes "how often does
this fail" a single query, and lets the history view show failures inline as FR-024 requires. A
separate table would need a union for every such question.

**Alternatives considered**:

- *Log file only*: satisfies FR-022 but not FR-023 or FR-024, since users would have to read files.
- *A separate failures table*: cleanly typed, but every rate or history query becomes a union.

## Decision 10: Make the dataset migration resumable by querying the destination

**Decision**: `scripts/migrate_dataset.py` walks `train/` and `test/`, and for each file checks
whether its deterministic object key already exists in MinIO before transferring. It reports a
per-class count and an explicit list of failures at the end, and never deletes or modifies the
source directories.

**Rationale**: FR-009 requires re-runs not to duplicate and to resume after interruption; FR-008
requires verification and explicit failure reporting; FR-010 forbids touching the originals. Making
the destination the source of truth for "already done" means an interrupted run needs no separate
progress file that could itself be lost or go stale.

**Alternatives considered**:

- *A local progress/checkpoint file*: another piece of state to lose, and it can disagree with what
  is actually in MinIO.
- *Wipe and re-upload each run*: simple and idempotent, but wastes the whole transfer and briefly
  leaves the bucket empty — an unacceptable window for the only copy of the data.

## Decision 11: React with Vite, plain `fetch` for the client

**Decision**: Scaffold the frontend with Vite and React 18, keeping every API call in a single
`src/api/client.js`. Use Vite's dev proxy to forward `/api` to the backend during development.

**Rationale**: Vite is the current default for new React projects and starts fast on Node 24. Routing
every call through one module makes Principle I auditable: verifying the client holds no credentials
and never addresses MySQL or MinIO is a review of one file. The API surface here is small enough
that a data-fetching library would add a dependency without removing meaningful code.

**Alternatives considered**:

- *Create React App*: effectively unmaintained.
- *Next.js*: server-side rendering and routing this single-user tool does not need, plus a second
  server process.
- *TanStack Query / axios*: useful at larger surface areas; unnecessary for a handful of endpoints.

## Decision 12: Test with pytest, and treat the GPU as a shared resource

**Decision**: Use `pytest` with `httpx` for backend tests, split into `contract/`, `integration/`,
and `unit/`. Tests that load the model are marked and run serially, never in parallel.

**Rationale**: Principle IV requires a failing test before implementation, covering error paths and a
known-image correctness assertion. `httpx` is already installed and is FastAPI's documented test
transport. Serial execution of GPU tests is a direct consequence of the constitution's rule that a
GPU-touching process must be the sole consumer — parallel test workers would each open a CUDA
context on a 6 GB card and produce exactly the misleading failures this project already spent a
session diagnosing.

**Alternatives considered**:

- *`pytest-xdist` for parallel speed*: would violate the sole-consumer rule for GPU tests.
- *Mocking inference everywhere*: fast and hermetic, but then nothing verifies the real
  class-order mapping, which is the failure mode the constitution calls out as silent.
