"""Record the true label for a prediction judged wrong (FR-014)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.database import get_db
from ...models.orm import Correction, Prediction, PredictionOutcome
from ...models.schemas import CorrectionOut, CorrectionRequest
from ...services import registry
from . import errors

router = APIRouter(tags=["corrections"])


@router.post("/predictions/{prediction_id}/correction", response_model=CorrectionOut)
def submit_correction(
    prediction_id: int,
    payload: CorrectionRequest,
    db: Session = Depends(get_db),
) -> CorrectionOut:
    """Idempotent: re-posting updates the stored correction rather than duplicating."""
    prediction = db.get(Prediction, prediction_id)
    if prediction is None:
        raise errors.not_found(f"Prediction {prediction_id}")

    if prediction.outcome != PredictionOutcome.SUCCEEDED:
        # Correcting an attempt that never produced a label is meaningless.
        raise errors.validation_error(
            "Only a successful prediction can be corrected.",
            f"Prediction {prediction_id} has outcome '{prediction.outcome.value}'.",
        )

    car_model = registry.car_model_by_name(db, payload.correct_car_model)
    if car_model is None:
        known = ", ".join(registry.all_class_names(db))
        raise errors.validation_error(
            f"'{payload.correct_car_model}' is not a recognized car model.",
            f"Known models: {known}",
        )

    correction = prediction.correction
    if correction is None:
        correction = Correction(
            prediction_id=prediction.id,
            correct_car_model_id=car_model.id,
        )
        db.add(correction)
    else:
        correction.correct_car_model_id = car_model.id

    db.commit()
    db.refresh(correction)

    return CorrectionOut(
        correct_car_model=car_model.name,
        created_at=correction.created_at,
    )
