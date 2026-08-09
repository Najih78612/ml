"""Classification, history, and statistics endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.database import get_db
from ...core.logging import get_logger
from ...models.orm import (
    CarModel,
    Correction,
    Image,
    ImageScope,
    Prediction,
    PredictionOutcome,
)
from ...models.schemas import (
    CorrectionOut,
    PredictionCreated,
    PredictionDetail,
    PredictionListItem,
    PredictionListResponse,
    RankedResult,
    StatsResponse,
)
from ...services import dedup, diagnostics, registry, retention, storage, thumbnails, validation
from ...services.inference import InferenceFailed, ModelNotLoaded, get_engine
from . import errors

logger = get_logger("api.predictions")
router = APIRouter(tags=["predictions"])

RETENTION_WINDOW_NOTE = "retained predictions only (max {} uploads)"


def _thumb_url(image_id: int) -> str:
    return f"/api/v1/images/{image_id}/thumbnail"


def _content_url(image_id: int) -> str:
    return f"/api/v1/images/{image_id}/content"


def _is_uncertain(confidence: float | None) -> bool | None:
    """FR-004: the 0.70 rule lives here only.

    The client renders its warning from this flag rather than re-deriving the
    threshold, so the rule has exactly one home.
    """
    if confidence is None:
        return None
    return float(confidence) < get_settings().uncertainty_threshold


def _correction_out(prediction: Prediction) -> CorrectionOut | None:
    if prediction.correction is None:
        return None
    return CorrectionOut(
        correct_car_model=prediction.correction.correct_car_model.name,
        created_at=prediction.correction.created_at,
    )


# --------------------------------------------------------------- classify
@router.post("/predictions", response_model=PredictionCreated, status_code=201)
def create_prediction(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> PredictionCreated:
    settings = get_settings()
    raw = file.file.read()

    # 1. Validate before touching storage or the GPU.
    try:
        validated = validation.validate_upload(raw, file.content_type, file.filename)
    except validation.UnsupportedType as exc:
        raise errors.unsupported_media_type(str(exc)) from exc
    except validation.TooLarge as exc:
        raise errors.file_too_large(settings.max_upload_bytes, str(exc)) from exc
    except validation.Undecodable as exc:
        raise errors.undecodable_image(str(exc)) from exc

    version = registry.get_active_version(db)
    if version is None:
        raise errors.model_unavailable("No active model version is registered.")

    # 2. Deduplicate: identical bytes reuse the stored object (FR-025).
    checksum = dedup.compute_checksum(validated.data)
    existing = dedup.find_existing_upload(db, checksum)
    deduplicated = existing is not None

    if existing is not None:
        image = dedup.touch(db, existing)
    else:
        extension = dedup.extension_for(validated.content_type)
        object_key = storage.upload_key(checksum, extension)
        thumb_key = storage.thumbnail_key_for(object_key)
        try:
            storage.put_object(object_key, validated.data, validated.content_type)
            storage.put_object(
                thumb_key, thumbnails.make_thumbnail(validated.data), "image/jpeg"
            )
        except storage.StorageUnavailable as exc:
            diagnostics.record_failure(
                db,
                operation="store_upload",
                failure_category="storage_unavailable",
                detail=str(exc),
            )
            raise errors.storage_unavailable(str(exc)) from exc

        image = Image(
            bucket=settings.minio_bucket,
            object_key=object_key,
            thumbnail_key=thumb_key,
            scope=ImageScope.UPLOAD,
            car_model_id=None,
            original_filename=file.filename,
            content_type=validated.content_type,
            width=validated.width,
            height=validated.height,
            size_bytes=validated.size_bytes,
            content_sha256=checksum,
            last_submitted_at=datetime.now(UTC).replace(tzinfo=None),
        )
        db.add(image)
        db.flush()

    # 3. Infer. A failure is recorded as a failed attempt, not a 500 (FR-023).
    engine = get_engine()
    try:
        result = engine.predict(validated.data, top_k=settings.top_k)
    except (InferenceFailed, ModelNotLoaded) as exc:
        reason = str(exc) or "inference_error"
        record = Prediction(
            image_id=image.id,
            model_version_id=version.id,
            outcome=PredictionOutcome.FAILED,
            failure_reason=reason[:255],
        )
        db.add(record)
        db.commit()
        diagnostics.record_failure(
            db, operation="classify", failure_category=reason, detail=str(exc)
        )
        retention.enforce_upload_cap(db)
        return PredictionCreated(
            prediction_id=record.id,
            image_id=image.id,
            outcome="failed",
            failure_reason=reason[:255],
            model_version=version.identifier,
            deduplicated=deduplicated,
            created_at=record.created_at or datetime.now(UTC),
        )

    predicted = registry.car_model_by_name(db, result.car_model)
    if predicted is None:
        predicted = CarModel(name=result.car_model)
        db.add(predicted)
        db.flush()

    record = Prediction(
        image_id=image.id,
        model_version_id=version.id,
        outcome=PredictionOutcome.SUCCEEDED,
        predicted_car_model_id=predicted.id,
        confidence=round(result.confidence, 5),
        ranked_results=[{"car_model": n, "confidence": round(c, 5)} for n, c in result.ranked],
    )
    db.add(record)
    db.commit()

    # 4. Enforce the 200-upload cap (FR-026). Uploads only -- never the dataset.
    retention.enforce_upload_cap(db)

    return PredictionCreated(
        prediction_id=record.id,
        image_id=image.id,
        outcome="succeeded",
        predicted_car_model=result.car_model,
        confidence=float(record.confidence),
        uncertain=_is_uncertain(result.confidence),
        ranked_results=[RankedResult(car_model=n, confidence=c) for n, c in result.ranked],
        model_version=version.identifier,
        deduplicated=deduplicated,
        created_at=record.created_at or datetime.now(UTC),
    )


# ---------------------------------------------------------------- history
@router.get("/predictions", response_model=PredictionListResponse)
def list_predictions(
    car_model: str | None = Query(None),
    outcome: Literal["succeeded", "failed"] | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> PredictionListResponse:
    stmt = select(Prediction)
    count_stmt = select(func.count(Prediction.id))

    if car_model:
        target = registry.car_model_by_name(db, car_model)
        target_id = target.id if target else -1
        stmt = stmt.where(Prediction.predicted_car_model_id == target_id)
        count_stmt = count_stmt.where(Prediction.predicted_car_model_id == target_id)

    if outcome:
        value = PredictionOutcome(outcome)
        stmt = stmt.where(Prediction.outcome == value)
        count_stmt = count_stmt.where(Prediction.outcome == value)

    total = int(db.execute(count_stmt).scalar_one())
    rows = db.execute(
        stmt.order_by(Prediction.created_at.desc(), Prediction.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()

    items = [
        PredictionListItem(
            prediction_id=p.id,
            image_id=p.image_id,
            thumbnail_url=_thumb_url(p.image_id),
            outcome=p.outcome.value,
            predicted_car_model=p.predicted_car_model.name if p.predicted_car_model else None,
            confidence=float(p.confidence) if p.confidence is not None else None,
            uncertain=_is_uncertain(p.confidence),
            failure_reason=p.failure_reason,
            correction=_correction_out(p),
            created_at=p.created_at,
        )
        for p in rows
    ]
    return PredictionListResponse(items=items, page=page, page_size=page_size, total=total)


@router.get("/predictions/stats", response_model=StatsResponse)
def prediction_stats(db: Session = Depends(get_db)) -> StatsResponse:
    """FR-015, FR-024.

    The window is stated explicitly: retention caps what can be counted, so an
    unlabelled figure would imply a lifetime accuracy it cannot support.
    """
    settings = get_settings()

    total = int(db.execute(select(func.count(Prediction.id))).scalar_one())
    succeeded = int(
        db.execute(
            select(func.count(Prediction.id)).where(
                Prediction.outcome == PredictionOutcome.SUCCEEDED
            )
        ).scalar_one()
    )
    failed = int(
        db.execute(
            select(func.count(Prediction.id)).where(
                Prediction.outcome == PredictionOutcome.FAILED
            )
        ).scalar_one()
    )

    reviewed = int(db.execute(select(func.count(Correction.id))).scalar_one())
    correct = int(
        db.execute(
            select(func.count(Correction.id))
            .join(Prediction, Prediction.id == Correction.prediction_id)
            .where(Correction.correct_car_model_id == Prediction.predicted_car_model_id)
        ).scalar_one()
    )

    # null, never 0 -- zero reads as "the model is broken" rather than
    # "nothing has been reviewed yet".
    accuracy = round(correct / reviewed, 4) if reviewed else None

    return StatsResponse(
        window=RETENTION_WINDOW_NOTE.format(settings.upload_retention_limit),
        total_retained=total,
        succeeded=succeeded,
        failed=failed,
        reviewed=reviewed,
        correct=correct,
        observed_accuracy=accuracy,
    )


@router.get("/predictions/{prediction_id}", response_model=PredictionDetail)
def get_prediction(prediction_id: int, db: Session = Depends(get_db)) -> PredictionDetail:
    prediction = db.get(Prediction, prediction_id)
    if prediction is None:
        # Also the correct answer for a prediction purged by retention.
        raise errors.not_found(f"Prediction {prediction_id}")

    image = prediction.image
    ranked = None
    if prediction.ranked_results:
        ranked = [
            RankedResult(car_model=r["car_model"], confidence=r["confidence"])
            for r in prediction.ranked_results
        ]

    return PredictionDetail(
        prediction_id=prediction.id,
        image_id=prediction.image_id,
        image_url=_content_url(prediction.image_id),
        thumbnail_url=_thumb_url(prediction.image_id),
        original_filename=image.original_filename if image else None,
        outcome=prediction.outcome.value,
        predicted_car_model=(
            prediction.predicted_car_model.name if prediction.predicted_car_model else None
        ),
        confidence=float(prediction.confidence) if prediction.confidence is not None else None,
        uncertain=_is_uncertain(prediction.confidence),
        ranked_results=ranked,
        failure_reason=prediction.failure_reason,
        correction=_correction_out(prediction),
        model_version=_version_identifier(db, prediction.model_version_id),
        created_at=prediction.created_at,
    )


def _version_identifier(db: Session, model_version_id: int) -> str:
    from ...models.orm import ModelVersion

    version = db.get(ModelVersion, model_version_id)
    return version.identifier if version else "unknown"
