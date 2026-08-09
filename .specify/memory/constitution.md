<!--
Sync Impact Report
==================
Version change: (unfilled template) → 1.0.0
Rationale: Initial ratification. All placeholder tokens replaced with concrete governance
for the img_classifier full-stack platform.

Modified principles (placeholder → concrete):
  - [PRINCIPLE_1_NAME] → I. Contract-First Service Boundaries
  - [PRINCIPLE_2_NAME] → II. Object Storage Is the Image Source of Truth
  - [PRINCIPLE_3_NAME] → III. Reproducible Inference Environment (NON-NEGOTIABLE)
  - [PRINCIPLE_4_NAME] → IV. Test-First for User-Facing Behavior
  - [PRINCIPLE_5_NAME] → V. Externalized Configuration and Secrets

Added sections:
  - [SECTION_2_NAME] → Technology Stack and Constraints
  - [SECTION_3_NAME] → Development Workflow and Quality Gates

Removed sections: none

Deferred TODOs: none
-->

# img_classifier Constitution

## Core Principles

### I. Contract-First Service Boundaries

The React client and the FastAPI service MUST communicate only over a versioned HTTP contract
published as OpenAPI. The client MUST NOT hold database or object-storage credentials and MUST
NOT connect to MySQL or MinIO directly; every read and write it performs MUST pass through an API
endpoint. Breaking changes to request or response shapes MUST ship under a new path version
(`/api/v1` → `/api/v2`) rather than mutating an existing one.

Rationale: a single enforced boundary keeps credentials server-side, lets frontend and backend
evolve independently, and makes the contract testable rather than assumed.

### II. Object Storage Is the Image Source of Truth

All image bytes — training data, test data, and user uploads — MUST live in MinIO. MySQL MUST
store only metadata: object keys, class labels, dimensions, checksums, timestamps, and prediction
records. Binary image columns (BLOB/VARBINARY) and image files committed to the repository are
both forbidden. Code MUST address images by bucket and object key, never by local filesystem path.

Rationale: separating bytes from metadata keeps the database small and queryable, makes the
dataset portable across machines, and removes the local-path assumptions currently baked into the
`train/` and `test/` directories.

### III. Reproducible Inference Environment (NON-NEGOTIABLE)

Every process that loads a model MUST pin its runtime to `torch==2.7.1+cu128` and
`torchvision==0.22.1+cu128`, and MUST set `torch.backends.cudnn.enabled = False` before importing
`gurulearn` or loading a model. Each saved model MUST be accompanied by its `*_info.json` sidecar
recording class order and input size, and inference MUST read class names from that sidecar rather
than re-deriving them from a directory listing.

Rationale: this GPU/driver/cuDNN combination produces intermittent, non-deterministic CUDA faults
(illegal memory access, misaligned address, CUDNN_STATUS_EXECUTION_FAILED) in the convolution
path; disabling cuDNN was empirically verified as the stable configuration. Class order is
positional — reading it from anywhere but the sidecar silently mislabels every prediction.

### IV. Test-First for User-Facing Behavior

Every API endpoint MUST have an automated test written before its implementation is considered
complete, and that test MUST fail before the implementation exists. Tests MUST cover the error
paths users can actually trigger — unsupported file type, oversized upload, missing object,
unreachable MinIO or MySQL — not only the success path. Inference correctness MUST be pinned by at
least one test asserting that a known image yields its expected class.

Rationale: an image classifier fails in ways that look like success — a confident wrong label — so
untested correctness and error paths are indistinguishable from working ones at a glance.

### V. Externalized Configuration and Secrets

MySQL credentials, MinIO access keys, bucket names, and service endpoints MUST be read from
environment variables or an untracked `.env` file. Hardcoded credentials in source, notebooks, or
compose files are forbidden, and `.env` MUST be git-ignored. Every configuration variable MUST
have a documented entry in a tracked `.env.example` carrying placeholder values only.

Rationale: MinIO and MySQL both ship with well-known default credentials; committing real ones is
the most common way a project of this shape leaks access.

## Technology Stack and Constraints

The following stack is binding. Substitutions require an amendment under Governance.

- **Frontend**: React — interactive upload with preview, prediction display including top-k
  probabilities, and dataset browsing.
- **Backend**: FastAPI (Python), serving the API and running PyTorch inference in-process.
- **Database**: MySQL, schema name `img_classifier`, administered with MySQL Workbench.
- **Object storage**: MinIO, holding all dataset and uploaded images.
- **ML runtime**: PyTorch with `gurulearn`, GPU-enabled, subject to Principle III.

Constraints:

- The seven existing classes — Audi, Hyundai Creta, Mahindra Scorpio, Rolls Royce, Swift,
  Tata Safari, Toyota Innova — are data, not code. Adding a class MUST NOT require editing
  application logic.
- Model artifacts (`*.pth`) MUST NOT be committed to version control; they are large binaries and
  belong in MinIO or a build-output location.
- Training remains an offline process, separate from serving. The API MUST NOT trigger training on
  a request path.

## Development Workflow and Quality Gates

- Work follows the Spec Kit flow: `/speckit-specify` → `/speckit-plan` → `/speckit-tasks` →
  `/speckit-implement`. Implementation MUST NOT begin before a written spec and plan exist.
- A change is complete only when its tests pass, its configuration is reflected in `.env.example`,
  and it introduces no new hardcoded path, credential, or class name.
- Database schema changes MUST ship as ordered, re-runnable migration scripts. Manual edits applied
  only through MySQL Workbench are not a valid delivery mechanism.
- Any GPU-touching process MUST be verified as the sole GPU consumer before its results are
  trusted; concurrent CUDA processes on this 6 GB device produce misleading, non-deterministic
  failures.

## Governance

This constitution supersedes ad-hoc practice. Where a spec, plan, task, or review conflicts with
it, the constitution wins until it is amended.

- **Amendment procedure**: propose the change with its rationale, update this file, and record the
  edit in the Sync Impact Report at the top. Amendments take effect once written here.
- **Versioning policy**: semantic versioning. MAJOR for removing or redefining a principle in a
  backward-incompatible way, MINOR for adding a principle or materially expanding guidance, PATCH
  for clarifications and wording that do not change meaning.
- **Compliance review**: every review MUST verify the change against Principles I–V. Complexity
  that violates a principle MUST be justified in writing in the plan, or removed.
- Runtime guidance for coding agents, where present (`CLAUDE.md`), elaborates this constitution and
  MUST NOT contradict it.

**Version**: 1.0.0 | **Ratified**: 2026-08-09 | **Last Amended**: 2026-08-09
