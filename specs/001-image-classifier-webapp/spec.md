# Feature Specification: Interactive Car Image Classifier Web Application

**Feature Branch**: `001-image-classifier-webapp` (spec directory; git repository not initialized, so no branch was created)

**Created**: 2026-08-09

**Status**: Draft

**Input**: User description: "Build a full stack application. use react for frontend, use sql server and sql workbench. create a new db as img_classifier, also setup minio and shift the train test folder to minio. create a interactive application" — refined in conversation to MySQL with MySQL Workbench, and a Python service hosting the existing trained model.

## Clarifications

### Session 2026-08-09

- Q: Should the application require users to log in, or run as a single-operator local tool with no accounts? → A: No login; single trusted operator on a local machine
- Q: What confidence level should mark a prediction as uncertain? → A: Below 70% is marked uncertain
- Q: What should the system record when a prediction, storage read, or model load fails? → A: Structured log file plus failed attempts persisted alongside successful predictions
- Q: When a user uploads an image byte-identical to one already stored, keep a second copy or reuse the existing one? → A: Reuse the stored image, detected by content checksum, and record the new attempt separately
- Q: How many user uploads should be retained? → A: The 200 most recent only; older uploads are deleted. This cap applies to user uploads and diagnostic records, never to the migrated dataset
- Q: When an upload ages past the 200-item cap, is its prediction record deleted too? → A: Yes — the image and its prediction record are both deleted
- Q: Does the 200 limit apply to the training and test dataset as well? → A: No — 200 caps user uploads and diagnostic records only, as two independent counters; the training and evaluation dataset has no retention limit and is never trimmed

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Classify a Car Photo (Priority: P1)

A person opens the application, drops in a photo of a car, and within seconds sees which of the
seven known car models it most likely is, how confident the system is, and what the next most
likely alternatives are.

**Why this priority**: This is the product. Every other story supports, inspects, or audits this
one. Built alone, it is already a usable tool that delivers the core value.

**Independent Test**: With nothing else implemented, upload a known Swift photo and confirm the
result names "Swift", shows a confidence value, and lists ranked alternatives.

**Acceptance Scenarios**:

1. **Given** a trained model is available, **When** a user uploads a valid car photo, **Then** the
   system displays the predicted car model, a confidence value, and the top 3 ranked alternatives.
2. **Given** a user selects a file that is not a decodable image, **When** they submit it, **Then**
   the system rejects it with a message naming the accepted formats, and records no prediction.
3. **Given** a user selects an image larger than the maximum accepted size, **When** they submit it,
   **Then** the system rejects it and states the size limit.
4. **Given** a user uploads a valid image, **When** the prediction completes, **Then** the uploaded
   image is retained in central storage and remains viewable next to its result.
5. **Given** the classification service is unavailable, **When** a user submits an image, **Then**
   the system shows a clear, specific failure message rather than a blank screen or raw error.
6. **Given** a prediction whose top confidence is below 70%, **When** the result is displayed,
   **Then** it is visibly marked as uncertain so a weak guess is not read as a certainty.
7. **Given** a prediction whose top confidence is 70% or above, **When** the result is displayed,
   **Then** it is presented without the uncertainty marking.

---

### User Story 2 - Browse the Reference Dataset (Priority: P2)

A user browses the labelled car images the system learned from, filtered by car model, to
understand what the system actually knows and where its knowledge is thin.

**Why this priority**: Turns an opaque predictor into something inspectable, and is the visible
proof that the dataset migration succeeded. Depends only on migrated data, not on P1.

**Independent Test**: Without making any prediction, open the dataset browser and page through all
seven car models, confirming the per-model counts match the source dataset.

**Acceptance Scenarios**:

1. **Given** the dataset has been migrated, **When** a user opens the dataset browser, **Then** all
   seven car models are listed with their image counts, shown separately for the training and
   evaluation splits.
2. **Given** a user selects a single car model, **When** the gallery loads, **Then** only that
   model's images are shown, in pages, without fetching the entire class at once.
3. **Given** a stored image is missing or unreadable, **When** the gallery renders, **Then** a
   placeholder appears for that entry and the remaining images still load.

---

### User Story 3 - Review Prediction History (Priority: P3)

A user revisits every prediction the system has made, newest first, each with its thumbnail,
predicted model, confidence, and time.

**Why this priority**: Only meaningful once predictions exist, but it is what makes the system's
behaviour auditable over time rather than a series of disposable one-shot answers.

**Independent Test**: Make several predictions, open the history view, and confirm each appears
with the correct details in newest-first order.

**Acceptance Scenarios**:

1. **Given** predictions have been made, **When** a user opens the history view, **Then** entries
   appear newest-first with thumbnail, predicted model, confidence, and timestamp.
2. **Given** a user filters history by a car model, **When** the filter is applied, **Then** only
   predictions of that model are listed.
3. **Given** no predictions exist yet, **When** a user opens the history view, **Then** an empty
   state explains how to make a first prediction.
4. **Given** a user opens a single history entry, **When** it loads, **Then** the image they
   submitted is shown at full size alongside its complete ranked results.
5. **Given** 200 uploads are already retained, **When** a new image is uploaded, **Then** the oldest
   upload and its prediction record are removed, and history holds exactly 200 entries.
6. **Given** uploads have been purged for age, **When** a user views the accuracy summary, **Then**
   the figure is labelled as covering only retained predictions, not all predictions ever made.

---

### User Story 4 - Correct a Wrong Prediction (Priority: P4)

When the system gets one wrong, the user records what the car actually was, accumulating a
labelled record of the system's failures.

**Why this priority**: Requires history to exist first, and changes nothing about today's answers.
Its value is the corrected data it captures for a future retraining cycle.

**Independent Test**: Make a prediction, mark it incorrect, choose the true car model, and confirm
the correction is stored and displayed against that prediction.

**Acceptance Scenarios**:

1. **Given** a prediction exists, **When** a user marks it incorrect and selects the true car model,
   **Then** the correction is stored against that prediction and shown alongside it.
2. **Given** a user marks a prediction incorrect but selects no car model, **When** they attempt to
   save, **Then** no correction is stored and they are prompted to choose one.
3. **Given** corrections exist, **When** a user views the accuracy summary, **Then** the observed
   correct rate is computed only from reviewed predictions, and the number reviewed is stated.

---

### Edge Cases

- A user uploads a photo containing no car at all: the system still returns its best guess among
  the seven known models, so the result must be presented as a ranked guess with confidence, never
  as a verified identification.
- A user uploads a car of a model the system was never taught: same as above — there is no "unknown"
  class, so low-confidence presentation is the only guard against a confidently wrong answer.
- The dataset is materially imbalanced (Audi 814 training images versus Hyundai Creta 271, a 3x
  spread), so confidence values are not uniformly reliable across classes; per-class counts must
  stay visible to users interpreting a result.
- An image file is truncated or corrupt and fails to decode partway through processing.
- An image carries EXIF rotation, or is greyscale, CMYK, or has an alpha channel, rather than plain
  RGB.
- The same image is uploaded twice — the second submission must succeed, reuse the stored image
  rather than duplicating it, and still appear as its own entry in history.
- The 200-upload limit is reached and a new upload arrives, requiring the oldest upload and its
  prediction record to be removed as part of accepting the new one.
- A purge runs while a user is viewing the history entry being purged.
- An upload is purged for age while an identical image is being re-submitted at the same moment.
- Object storage becomes unreachable midway through browsing a gallery.
- The migration is interrupted partway through and must be resumed without duplicating what
  already transferred.
- Two users (or two browser tabs) upload at the same moment.
- A stored image record exists in the database but its underlying object is absent from storage.

## Requirements *(mandatory)*

### Functional Requirements

**Classification**

- **FR-001**: System MUST accept a user-supplied image and return a predicted car model drawn from
  the set of classes the active model was trained on.
- **FR-002**: System MUST return a confidence value for the prediction, plus the top 3 ranked
  alternative models with their own confidence values.
- **FR-003**: System MUST reject any file that cannot be decoded as an image, and any file above the
  maximum accepted size, with a message naming the accepted formats and the size limit.
- **FR-004**: System MUST visually mark any prediction whose top confidence is below 70% as
  uncertain, so that a weak guess is not presented as a definite identification. Predictions at or
  above 70% are presented normally.
- **FR-005**: System MUST retain every uploaded image and make it viewable alongside its result.

**Image storage and dataset migration**

- **FR-006**: System MUST store every image — pre-existing dataset images and new uploads alike — in
  centralized object storage, not on the local disk of the machine running the application.
- **FR-007**: System MUST migrate all 4,164 existing dataset images (3,352 training and 812
  evaluation) into object storage, preserving each image's car model label and its train/evaluation
  split.
- **FR-008**: Migration MUST verify that every source image is accounted for in the destination and
  that transferred content matches the source, and MUST report every image it failed to transfer
  rather than skipping it silently.
- **FR-009**: Migration MUST be safely re-runnable: a second run MUST NOT duplicate images already
  transferred, and MUST be able to resume after an interruption.
- **FR-010**: Migration MUST NOT delete or modify the original local dataset folders; removing them
  MUST remain a separate, explicit action taken after verification succeeds.
- **FR-011**: System MUST record, for every stored image, its car model label, split, storage
  location, original filename, and ingest time in a queryable store.

**History and corrections**

- **FR-012**: System MUST persist every prediction with a reference to its image, the predicted car
  model, the confidence, the full ranked result set, the identifier of the model that produced it,
  and the time it was made.
- **FR-013**: Users MUST be able to open a history view listing past predictions newest-first,
  filterable by predicted car model, showing for each entry the image the user submitted together
  with its result — predicted car model, confidence, and time. Users MUST be able to open any entry
  to view the submitted image at full size alongside its complete ranked results.
- **FR-014**: Users MUST be able to record the true car model for any prediction they judge to be
  wrong.
- **FR-015**: System MUST report observed accuracy computed only over predictions that a user has
  actually reviewed, and MUST state how many predictions that figure is based on. Because retention
  is capped, this figure covers only predictions still retained, and the system MUST make that
  scope explicit rather than implying a lifetime accuracy.

**Dataset browsing**

- **FR-016**: Users MUST be able to browse stored dataset images filtered by car model and by split,
  with per-model image counts displayed.
- **FR-017**: Image galleries MUST load incrementally rather than fetching an entire car model's
  images in one request.

**Cross-cutting**

- **FR-018**: System MUST remain usable when an individual stored image is missing or unreadable,
  showing a placeholder for that item instead of failing the surrounding view.
- **FR-019**: System MUST present a clear, human-readable message for every failure a user can
  trigger, including unsupported file, oversized file, storage unavailable, and model unavailable.
- **FR-020**: The set of recognized car models MUST be derived from stored data and model metadata
  rather than hardcoded, so that adding a car model requires no change to application logic.
- **FR-021**: The order of class names MUST be taken from the active model's own metadata, because
  the mapping from model output to class name is positional and any mismatch silently mislabels
  every prediction.
- **FR-022**: System MUST write a durable, structured record for every failed operation —
  classification failure, unreachable image storage, model load failure, and failed migration
  transfer — capturing what was attempted, the failure category, and when it occurred. This record
  MUST survive a restart of the application.
- **FR-023**: System MUST persist failed classification attempts alongside successful ones, marked
  with their outcome and failure reason, so that intermittent failures can be counted and compared
  over time rather than disappearing with the error message.
- **FR-024**: Users MUST be able to see that failures occurred and how many, distinguished from
  successful predictions, without reading log files directly.

**Upload deduplication and retention**

- **FR-025**: System MUST detect an uploaded image that is byte-identical to one already stored,
  using a content checksum, and reuse the stored image instead of writing a second copy — while
  still recording the new classification attempt as its own entry in history.
- **FR-026**: System MUST retain only the 200 most recent user uploads. When a new upload would
  exceed that limit, the oldest upload MUST be removed together with both its stored image and its
  prediction record, so that history holds at most the last 200 uploads.
- **FR-027**: Retention limits MUST apply to exactly two things and nothing else: user-uploaded
  images (200) and diagnostic records (200), counted independently of each other. The migrated
  dataset — the 3,352 training and 812 evaluation images — is not subject to any retention limit,
  is not counted toward either cap, and MUST never be deleted, trimmed, or overwritten by retention
  logic under any circumstances. A retention purge MUST leave the dataset image count unchanged.
- **FR-028**: System MUST retain only the 200 most recent diagnostic records, discarding the oldest
  as new ones arrive, so that stored logs cannot grow without limit.
- **FR-029**: When a retained upload is reused because a byte-identical image was submitted again,
  its position in the retention order MUST be treated as the most recent submission, so that an
  actively re-used image is not purged ahead of untouched older ones.

### Key Entities *(include if feature involves data)*

- **Image**: A single stored picture. Holds its storage location, original filename, car model label
  where known, split (training, evaluation, or user upload), pixel dimensions, byte size, content
  checksum, and ingest time. The content checksum identifies an image uniquely: two submissions with
  the same checksum refer to one stored image, never two.
- **Prediction**: The outcome of one classification attempt on an Image — successful or failed.
  Holds a reference to that Image, the outcome, the model version used, and the time attempted. On
  success it also holds the predicted car model, the confidence, and the full ranked list of
  candidate models with their confidences; on failure it holds the failure reason instead, and
  carries no predicted class.
- **Correction**: A user-supplied true label for a Prediction that was wrong. Holds a reference to
  the Prediction, the corrected car model, and when it was recorded.
- **Car Model (Class)**: One recognized category. Holds its display name, its positional index as
  used by the active model, and its dataset counts per split.
- **Model Version**: A trained artifact used for predictions. Holds its identifier, ordered class
  list, expected input size, recorded validation accuracy, and creation time.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A first-time user can go from opening the application to seeing a classification
  result for their own photo in under 30 seconds, including upload time.
- **SC-002**: For images up to 10 MB, a classification result appears within 5 seconds of submission
  in at least 95% of attempts.
- **SC-003**: All 4,164 existing dataset images are retrievable through the application after
  migration, with zero images lost and every image's car model label and split preserved.
- **SC-004**: 90% of first-time users successfully classify an image on their first attempt without
  needing instructions or assistance.
- **SC-005**: Browsing any single car model — including the largest, at 814 images — returns its
  first page of results in under 2 seconds.
- **SC-006**: Every failure a user can trigger produces a message that identifies what went wrong
  and what to do next; no raw or unhandled error text reaches the user.
- **SC-007**: The reported accuracy figure matches a manual recount of reviewed predictions and
  corrections among retained predictions exactly, and is labelled with the window it covers.
- **SC-008**: The application runs correctly on a machine that holds no local copy of the dataset,
  demonstrating that image data is fully served from central storage.
- **SC-009**: Re-running the dataset migration after a completed run transfers zero duplicate images
  and reports the dataset as already complete.
- **SC-010**: After 250 distinct uploads, exactly 200 remain retained and viewable in history, the
  stored diagnostic records number no more than 200, and all 4,164 migrated dataset images are still
  present and retrievable — verified by count, not by sampling.
- **SC-011**: Submitting the same image a second time creates a second history entry while adding
  zero additional stored image data.
- **SC-012**: A failure occurring during classification is still visible to the user as a counted
  failure after the application is restarted.

## Assumptions

- **Single trusted user, no accounts** *(confirmed 2026-08-09)*: v1 runs as a local, single-operator
  tool with no login, no user accounts, and no per-user data separation. Predictions, uploads, and
  corrections therefore carry no owner. Authentication, user accounts, and per-user history are
  explicitly out of scope. Because nothing gates access, the application MUST NOT be exposed to the
  public internet in this form.
- **Local deployment**: The application is run on a developer machine or trusted local network, not
  exposed to the public internet.
- **Training stays offline**: The application never initiates model training; it consumes an
  already-trained artifact. This follows the project constitution's separation of training from
  serving.
- **Uploads are not training data**: User-uploaded images are stored as a separate collection and
  are not added to the training or evaluation splits.
- **A trained model already exists**: The existing artifact and its class metadata (7 classes,
  roughly 89% validation accuracy) are the starting point; producing a better model is out of scope.
- **Seven fixed classes for v1**: Audi, Hyundai Creta, Mahindra Scorpio, Rolls Royce, Swift, Tata
  Safari, and Toyota Innova. Adding a class is a data-and-retraining activity, not an application
  change.
- **Upload limits**: Maximum 10 MB per image; accepted formats are JPEG, PNG, BMP, and TIFF,
  matching what the existing dataset pipeline already reads.
- **Three alternatives shown**: Results present the top 3 candidates, consistent with existing usage.
- **"Shift to MinIO" is copy-then-verify**: Migration copies images into object storage and verifies
  them; the local `train/` and `test/` folders are left intact, and their removal is a separate
  explicit decision once verification passes. This protects 4,164 irreplaceable files from a partial
  migration.
- **Retention** *(decided 2026-08-09)*: Two independent caps of 200 apply — one to user uploads, one
  to diagnostic records. Exceeding the upload cap deletes the oldest upload along with its image and
  its prediction record, so history spans at most the last 200 uploads and reported accuracy covers
  only that window. Neither cap applies to the migrated training and evaluation dataset, which is
  retained in full, permanently, and is never counted toward either limit.
- **Desktop-first**: A modern desktop browser is the primary target; mobile-responsive layout is
  desirable but not a v1 requirement.
- **English-only interface**: No localization in v1.

### Dependencies

- An object storage service must be running and reachable before dataset browsing (US2) or image
  retention (US1) can function.
- A queryable datastore must be available before prediction history (US3) or corrections (US4) can
  function.
- The trained model artifact and its accompanying class metadata must be present for any
  classification to occur.
- Classification depends on the GPU/runtime configuration fixed by the project constitution;
  deviating from it reintroduces intermittent, non-deterministic inference failures.
