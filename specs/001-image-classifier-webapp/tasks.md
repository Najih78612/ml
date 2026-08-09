---

description: "Task list for Interactive Car Image Classifier Web Application"
---

# Tasks: Interactive Car Image Classifier Web Application

**Input**: Design documents from `/specs/001-image-classifier-webapp/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/api.md, quickstart.md

**Tests**: Test tasks ARE included. Constitution Principle IV makes them mandatory — every endpoint
needs a test written *and failing* before its implementation counts as complete — and
`contracts/api.md` carries a 14-item contract test checklist.

**Organization**: Grouped by user story so each is independently implementable and testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on incomplete work)
- **[Story]**: US1–US4, mapping to the prioritized stories in spec.md
- Exact file paths are given in every task

## Path Conventions

Web application layout per plan.md: `backend/src/`, `backend/tests/`, `frontend/src/`, `infra/`,
`scripts/`. Repository root is `C:\ml and data science\image classifier`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Create the project skeleton and provision the services the application needs.

- [X] T001 Create the `backend/src/{core,models,services,api/v1}`, `backend/tests/{contract,integration,unit}`, `frontend/src/{api,components,pages}`, `infra/`, and `scripts/` directory trees per plan.md
- [X] T002 [P] Install `minio`, `PyMySQL`, `alembic`, `pytest`, `python-multipart` and pin every backend dependency in `backend/requirements.txt` — do NOT alter the `torch`/`torchvision` `+cu128` pins
- [X] T003 [P] Define the MinIO service (ports 9000/9001, named volume, health check) in `infra/docker-compose.yml`
- [X] T004 [P] List every configuration variable with placeholder values in `infra/.env.example`
- [X] T005 [P] Scaffold React 18 + Vite in `frontend/` and proxy `/api` to port 8000 in `frontend/vite.config.js`
- [X] T006 [P] Configure pytest with `gpu` and `serial` markers in `backend/pytest.ini`
- [X] T007 [P] Configure ruff lint and format rules in `backend/pyproject.toml`
- [X] T008 [P] Configure ESLint in `frontend/eslint.config.js`
- [X] T009 Initialize a git repository at the repository root
- [X] T010 Exclude `.env`, `*.pth`, `train/`, `test/`, `node_modules/`, `__pycache__/`, and `*.h5` in `.gitignore` at the repository root — Constitution II and V forbid committing credentials, model artifacts, or image files
- [X] T011 Create the `img_classifier` schema with `utf8mb4` collation via `scripts/create_schema.sql`

**Checkpoint**: Directory tree exists, MinIO is reachable on 9000, `img_classifier` schema exists.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Configuration, persistence, storage, and inference plumbing that every user story needs.

**⚠️ CRITICAL**: No user story work may begin until this phase completes.

**⚠️ T012 MUST be the first code written.** It sets `torch.backends.cudnn.enabled = False`, which
Constitution Principle III makes non-negotiable. Any module importing torch before it reintroduces
the intermittent CUDA faults already diagnosed in this project.

- [X] T012 Implement environment-backed settings and set `torch.backends.cudnn.enabled = False` before any torch or `gurulearn` import in `backend/src/core/config.py`
- [X] T013 [P] Implement the SQLAlchemy engine and request-scoped session lifecycle in `backend/src/core/database.py`
- [X] T014 [P] Implement structured failure logging that survives restart in `backend/src/core/logging.py`
- [X] T015 Initialize Alembic with `env.py` reading settings from `core.config` in `backend/migrations/`
- [X] T016 Define all ORM entities — `CarModel`, `ModelVersion`, `ModelVersionClass`, `Image`, `Prediction`, `Correction`, `DiagnosticRecord` — in `backend/src/models/orm.py` per data-model.md
- [X] T017 Create the migration for `car_models`, `model_versions`, and `model_version_classes` in `backend/migrations/versions/`
- [X] T018 Create the migration for `images`, including the `upload_dedup_key` generated column and its unique index, in `backend/migrations/versions/`
- [X] T019 Create the migration for `predictions`, including the `ck_predictions_outcome` CHECK constraint, in `backend/migrations/versions/`
- [X] T020 Create the migration for `corrections` and `diagnostic_records` in `backend/migrations/versions/`
- [X] T021 [P] Define shared Pydantic request/response schemas in `backend/src/models/schemas.py`
- [X] T022 [P] Implement the MinIO client — bucket ensure, put, get, delete, key derivation — in `backend/src/services/storage.py`
- [X] T023 [P] Implement 256 px longest-edge JPEG thumbnail generation in `backend/src/services/thumbnails.py`
- [X] T024 Implement single-load inference reading class order from `model_info.json` in `backend/src/services/inference.py`
- [X] T025 [P] Implement the diagnostic record writer enforcing the 200-record cap in `backend/src/services/diagnostics.py`
- [X] T026 Implement model registry seeding — populate `car_models`, `model_versions`, `model_version_classes` from the sidecar — in `backend/src/services/registry.py`
- [X] T027 Implement the FastAPI application with lifespan model loading and `/api/v1` router mounting in `backend/src/main.py`
- [X] T028 Implement uniform JSON error responses matching the error shape in contracts/api.md in `backend/src/api/v1/errors.py`
- [X] T029 Implement `GET /api/v1/health` reporting model, storage, database, and `cudnn_enabled` in `backend/src/api/v1/health.py`
- [X] T030 [P] Contract test asserting `/health` reports `cudnn_enabled: false` in `backend/tests/contract/test_health.py`
- [X] T031 [P] Unit test asserting class order comes from the sidecar and never from a directory listing in `backend/tests/unit/test_class_order.py`
- [X] T032 [P] Implement the single API client module holding every backend call in `frontend/src/api/client.js`
- [X] T033 [P] Implement the application shell and route layout in `frontend/src/App.jsx`

**Checkpoint**: `alembic upgrade head` succeeds, `/api/v1/health` returns `status: ok` with
`cudnn_enabled: false`, and the frontend shell renders. User stories may now begin.

---

## Phase 3: User Story 1 - Classify a Car Photo (Priority: P1) 🎯 MVP

**Goal**: Upload a car photo and get a predicted model with confidence and three ranked alternatives.

**Independent Test**: With no other story built, upload a known Swift photo and confirm the result
names "Swift" with a confidence value and ranked alternatives.

### Tests for User Story 1 ⚠️

> Write these FIRST and confirm they FAIL before implementing.

- [X] T034 [P] [US1] Contract test for `POST /predictions` success shape in `backend/tests/contract/test_predictions_create.py`
- [X] T035 [P] [US1] Contract tests for upload rejection — 415 non-image, 413 over 10 MB, 400 undecodable, asserting no prediction row is written — in `backend/tests/contract/test_predictions_validation.py`
- [X] T036 [P] [US1] Contract test asserting `uncertain` flips at the 0.70 boundary in `backend/tests/contract/test_uncertainty.py`
- [X] T037 [P] [US1] Contract test asserting inference failure returns 201 with `outcome: failed` and a persisted row rather than a 500 in `backend/tests/contract/test_prediction_failure.py`
- [X] T038 [P] [US1] Contract test asserting a duplicate upload returns `deduplicated: true` with a new `prediction_id` in `backend/tests/contract/test_dedup.py`
- [X] T039 [P] [US1] Contract tests for `GET /images/{id}/content` and `/thumbnail`, including 404 when the object is absent, in `backend/tests/contract/test_images.py`
- [X] T040 [P] [US1] Integration test for the upload → predict → view-image journey in `backend/tests/integration/test_classify_journey.py`
- [X] T041 [P] [US1] Integration test asserting the 200-upload cap purges the oldest upload and its prediction while leaving dataset rows untouched in `backend/tests/integration/test_retention.py`
- [X] T042 [P] [US1] Unit test for SHA-256 checksum computation in `backend/tests/unit/test_checksum.py`
- [X] T043 [P] [US1] Unit test asserting retention selection orders by recency and filters to `scope = 'upload'` in `backend/tests/unit/test_retention_selection.py`

### Implementation for User Story 1

- [X] T044 [P] [US1] Implement upload validation — content type, 10 MB limit, decodability — in `backend/src/services/validation.py`
- [X] T045 [P] [US1] Implement checksum computation, dedup lookup, and `last_submitted_at` recency refresh in `backend/src/services/dedup.py`
- [X] T046 [US1] Implement retention enforcement — 200 uploads, mandatory `scope = 'upload'` filter, database delete committed before object delete — in `backend/src/services/retention.py`
- [X] T047 [US1] Implement `POST /api/v1/predictions` covering store, infer, persist, and cap enforcement in `backend/src/api/v1/predictions.py`
- [X] T048 [US1] Persist failed inference attempts as `outcome: failed` rows from the prediction path in `backend/src/api/v1/predictions.py`
- [X] T049 [US1] Implement `GET /api/v1/images/{id}/content` and `/thumbnail` streaming from MinIO with ETag and placeholder-friendly 404s in `backend/src/api/v1/images.py`
- [X] T050 [P] [US1] Implement the upload dropzone with client-side type and size pre-checks in `frontend/src/components/UploadDropzone.jsx`
- [X] T051 [P] [US1] Implement the result card showing predicted model and three ranked alternatives in `frontend/src/components/ResultCard.jsx`
- [X] T052 [P] [US1] Implement the confidence badge driven by the server's `uncertain` flag in `frontend/src/components/ConfidenceBadge.jsx`
- [X] T053 [P] [US1] Implement the error banner rendering the uniform API error shape in `frontend/src/components/ErrorBanner.jsx`
- [X] T054 [US1] Implement the classify page wiring upload, result, and error display in `frontend/src/pages/ClassifyPage.jsx`

**Checkpoint**: 🎯 **MVP complete.** Classification works end to end and is independently demonstrable.

---

## Phase 4: User Story 2 - Browse the Reference Dataset (Priority: P2)

**Goal**: Migrate all 4,164 dataset images into MinIO and browse them by class and split.

**Independent Test**: Without making a prediction, open the dataset browser and page through all
seven classes, confirming counts match the source.

### Tests for User Story 2 ⚠️

- [X] T055 [P] [US2] Contract test asserting `GET /dataset/classes` totals 3,352 / 812 / 4,164 in `backend/tests/contract/test_dataset_classes.py`
- [X] T056 [P] [US2] Contract test for `GET /dataset/images` paging and class/split filters in `backend/tests/contract/test_dataset_images.py`
- [X] T057 [P] [US2] Integration test asserting migration transfers all 4,164 images with labels and splits preserved and reports an empty failure list in `backend/tests/integration/test_migration.py`
- [X] T058 [P] [US2] Integration test asserting a second migration run transfers zero duplicates and reports the dataset complete in `backend/tests/integration/test_migration_idempotent.py`
- [X] T059 [P] [US2] Integration test asserting `train/` and `test/` file counts are unchanged at 3,352 and 812 after migration in `backend/tests/integration/test_migration_nondestructive.py`

### Implementation for User Story 2

- [X] T060 [US2] Implement the resumable dataset migration — destination-key existence check, per-class counts, explicit failure list, never deleting or modifying sources — in `scripts/migrate_dataset.py`
- [X] T061 [US2] Generate and upload thumbnails during migration in `scripts/migrate_dataset.py`
- [X] T062 [US2] Implement `GET /api/v1/dataset/classes` returning per-class train and evaluation counts in `backend/src/api/v1/dataset.py`
- [X] T063 [US2] Implement `GET /api/v1/dataset/images` with mandatory paging in `backend/src/api/v1/dataset.py`
- [X] T064 [P] [US2] Implement the incremental-loading image grid in `frontend/src/components/ImageGrid.jsx`
- [X] T065 [US2] Implement the dataset page with per-class counts and split filter in `frontend/src/pages/DatasetPage.jsx`

**Checkpoint**: Dataset is in MinIO, verified by count, and browsable. US1 still works.

---

## Phase 5: User Story 3 - Review Prediction History (Priority: P3)

**Goal**: Revisit every retained prediction with its image, result, confidence, and time.

**Independent Test**: Make several predictions, open history, and confirm each appears newest-first
with correct details.

### Tests for User Story 3 ⚠️

- [X] T066 [P] [US3] Contract test for `GET /predictions` newest-first ordering with `car_model` and `outcome` filters in `backend/tests/contract/test_predictions_list.py`
- [X] T067 [P] [US3] Contract test for `GET /predictions/{id}` detail, including 404 for a purged prediction, in `backend/tests/contract/test_prediction_detail.py`
- [X] T068 [P] [US3] Contract test asserting `GET /predictions/stats` returns `observed_accuracy: null` — never 0 — when nothing has been reviewed, in `backend/tests/contract/test_stats.py`
- [X] T069 [P] [US3] Integration test for history contents and empty state after multiple predictions in `backend/tests/integration/test_history.py`

### Implementation for User Story 3

- [X] T070 [US3] Implement `GET /api/v1/predictions` with filters and paging in `backend/src/api/v1/predictions.py`
- [X] T071 [US3] Implement `GET /api/v1/predictions/{id}` returning ranked results and image links in `backend/src/api/v1/predictions.py`
- [X] T072 [US3] Implement `GET /api/v1/predictions/stats` with explicit retained-window labelling and failure counts in `backend/src/api/v1/predictions.py`
- [X] T073 [P] [US3] Implement the history list with thumbnails, filters, and empty state in `frontend/src/pages/HistoryPage.jsx`
- [X] T074 [US3] Implement the history detail view showing the submitted image at full size with complete ranked results in `frontend/src/pages/HistoryDetail.jsx`

**Checkpoint**: History is browsable and auditable. US1 and US2 still work.

---

## Phase 6: User Story 4 - Correct a Wrong Prediction (Priority: P4)

**Goal**: Record the true label for a wrong prediction and surface observed accuracy.

**Independent Test**: Make a prediction, mark it wrong, choose the true model, and confirm the
correction is stored, displayed, and reflected in the accuracy summary.

### Tests for User Story 4 ⚠️

- [X] T075 [P] [US4] Contract test asserting `POST /predictions/{id}/correction` stores once and updates on repeat rather than duplicating, in `backend/tests/contract/test_correction.py`
- [X] T076 [P] [US4] Contract tests asserting 422 for an unknown label and for correcting a `failed` prediction, in `backend/tests/contract/test_correction_invalid.py`
- [X] T077 [P] [US4] Integration test asserting observed accuracy equals a manual recount over retained reviewed predictions in `backend/tests/integration/test_accuracy.py`

### Implementation for User Story 4

- [X] T078 [US4] Implement `POST /api/v1/predictions/{id}/correction` with upsert semantics in `backend/src/api/v1/corrections.py`
- [X] T079 [US4] Extend `GET /api/v1/predictions/stats` with `reviewed`, `correct`, and `observed_accuracy` in `backend/src/api/v1/predictions.py`
- [X] T080 [P] [US4] Implement the correction control offering the canonical class list in `frontend/src/components/CorrectionForm.jsx`
- [X] T081 [US4] Wire corrections and the accuracy summary into the history detail view in `frontend/src/pages/HistoryDetail.jsx`

**Checkpoint**: All four stories work independently.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T082 Execute quickstart scenarios V1–V8 and record outcomes in `specs/001-image-classifier-webapp/quickstart.md`
- [X] T083 Verify SC-010 by count — after 201 uploads, exactly 200 are retained, `GET /dataset/classes` still totals 4,164, and `train/`/`test/` hold 3,352/812 files — in `backend/tests/integration/test_retention.py`
- [X] T084 Verify SC-002 and SC-005 timings — 5 s classification at the 95th percentile, 2 s first page for the 814-image Audi class — in `backend/tests/integration/test_performance.py`
- [X] T085 [P] Audit that every user-triggerable failure renders a readable message and no raw error reaches the browser, in `frontend/src/components/ErrorBanner.jsx`
- [X] T086 [P] Confirm `.gitignore` actually excludes `.env`, `*.pth`, `train/`, and `test/` by inspecting `git status --porcelain` at the repository root
- [X] T087 [P] Write setup, run, and troubleshooting instructions in `README.md`
- [X] T088 [P] Add frontend component tests for the dropzone, result card, and confidence badge in `frontend/tests/`
- [X] T089 Run the full backend suite with GPU-marked tests serial, confirming via `nvidia-smi` that the test process is the sole CUDA consumer

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies
- **Foundational (Phase 2)**: needs Setup — **blocks every user story**
- **US1 (Phase 3)**: needs Foundational
- **US2 (Phase 4)**: needs Foundational; independent of US1
- **US3 (Phase 5)**: needs Foundational; needs US1 to have produced predictions to display
- **US4 (Phase 6)**: needs Foundational; needs US3's detail view as its attachment point
- **Polish (Phase 7)**: needs all desired stories complete

### Critical intra-phase ordering

- **T012 before everything else in Phase 2.** The cuDNN flag must be set before any torch import.
- T016 (ORM) before T017–T020 (migrations reference the entities).
- T022 (storage) before T046 (retention deletes objects) and T049 (image streaming).
- T024 (inference) and T026 (registry) before T047 — prediction needs a loaded model and a class map.
- T060 before T062/T063 — dataset endpoints have nothing to return until migration has run.
- T046 before T047 — the upload path enforces the cap inline.

### Story independence

US1 and US2 are fully independent and can be built in parallel by two people. US3 depends on US1 only
for data to display; US4 extends US3's detail view.

### Parallel Opportunities

- Phase 1: T002–T008 all parallel (8 tasks, distinct files)
- Phase 2: T013/T014, T021/T022/T023/T025, T030/T031, T032/T033 parallel within their groups
- Phase 3: all 10 test tasks T034–T043 parallel; then T044/T045 parallel; frontend T050–T053 parallel
- Phase 4: all 5 test tasks T055–T059 parallel
- Phase 5: all 4 test tasks T066–T069 parallel
- Phase 6: all 3 test tasks T075–T077 parallel

---

## Parallel Example: User Story 1

```bash
# All ten US1 tests together — every one must FAIL before implementation starts:
Task: "Contract test for POST /predictions success shape in backend/tests/contract/test_predictions_create.py"
Task: "Contract tests for upload rejection in backend/tests/contract/test_predictions_validation.py"
Task: "Contract test for the 0.70 uncertainty boundary in backend/tests/contract/test_uncertainty.py"
Task: "Contract test for persisted failed attempts in backend/tests/contract/test_prediction_failure.py"
Task: "Contract test for duplicate upload handling in backend/tests/contract/test_dedup.py"
Task: "Contract tests for image content and thumbnail in backend/tests/contract/test_images.py"
Task: "Integration test for the classify journey in backend/tests/integration/test_classify_journey.py"
Task: "Integration test for the 200-upload cap in backend/tests/integration/test_retention.py"
Task: "Unit test for SHA-256 checksum in backend/tests/unit/test_checksum.py"
Task: "Unit test for retention selection scope filter in backend/tests/unit/test_retention_selection.py"

# Then the four frontend components together:
Task: "Upload dropzone in frontend/src/components/UploadDropzone.jsx"
Task: "Result card in frontend/src/components/ResultCard.jsx"
Task: "Confidence badge in frontend/src/components/ConfidenceBadge.jsx"
Task: "Error banner in frontend/src/components/ErrorBanner.jsx"
```

---

## Implementation Strategy

### MVP First (User Story 1 only)

1. Phase 1 Setup → 2. Phase 2 Foundational → 3. Phase 3 US1 → 4. **STOP and validate** with
quickstart V1 and V2 → 5. Demo.

That is **T001–T054, 54 tasks**, and yields a working classifier with a real UI.

### Incremental Delivery

Setup + Foundational → US1 (MVP) → US2 → US3 → US4, validating at each checkpoint. Every story adds
value without breaking the previous ones.

### Parallel Team Strategy

After Foundational: developer A takes US1, developer B takes US2 — they share no files. US3 joins
once US1 lands; US4 follows US3.

---

## Notes

- **The single highest-risk task is T046.** A retention query missing its `scope = 'upload'` filter
  deletes all 4,164 dataset images. T043 unit-tests the filter, T041 integration-tests it, and T083
  verifies it by count. Do not weaken any of the three.
- **T012 is load-bearing.** Skipping the cuDNN flag reintroduces `illegal memory access`,
  `misaligned address`, and `CUDNN_STATUS_EXECUTION_FAILED` — three faults already observed here.
- Class order comes from `model_info.json`, never a directory listing (T031 guards this).
- GPU-touching tests run serially; parallel CUDA contexts on the 6 GB card produce misleading
  failures.
- Verify each test fails before implementing it. Commit after each task or logical group.
