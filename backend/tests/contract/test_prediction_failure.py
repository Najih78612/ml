"""Failed classification attempts are recorded, not swallowed (FR-023, SC-012).

An intermittent CUDA fault that vanishes with its error message is invisible.
Persisting failures alongside successes makes "how often does this fail" a single
query, and keeps the failure visible after a restart.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from src.core.database import SessionLocal
from src.models.orm import Prediction, PredictionOutcome
from tests.conftest import make_image_bytes


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_inference_failure_returns_201_not_500(app_client, monkeypatch):
    """A model failure is a recorded outcome, not an unhandled server error."""
    from src.services import inference

    engine = inference.get_engine()

    def boom(*_args, **_kwargs):
        raise inference.InferenceFailed("cuda_error")

    monkeypatch.setattr(engine, "predict", boom)

    data = make_image_bytes(color=(200, 40, 40), size=(180, 140))
    response = app_client.post(
        "/api/v1/predictions", files={"file": ("fail.jpg", data, "image/jpeg")}
    )

    assert response.status_code == 201, "a failed attempt is still a recorded attempt"
    body = response.json()
    assert body["outcome"] == "failed"
    assert body["failure_reason"] == "cuda_error"
    assert body["predicted_car_model"] is None
    assert body["confidence"] is None
    assert isinstance(body["prediction_id"], int)


@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_failed_attempt_is_persisted_and_countable(app_client, monkeypatch):
    from src.services import inference

    engine = inference.get_engine()
    monkeypatch.setattr(
        engine, "predict", lambda *a, **k: (_ for _ in ()).throw(inference.InferenceFailed("cuda_error"))
    )

    with SessionLocal() as db:
        before = int(
            db.execute(
                select(func.count(Prediction.id)).where(
                    Prediction.outcome == PredictionOutcome.FAILED
                )
            ).scalar_one()
        )

    data = make_image_bytes(color=(33, 77, 111), size=(190, 150))
    app_client.post("/api/v1/predictions", files={"file": ("f2.jpg", data, "image/jpeg")})

    with SessionLocal() as db:
        after = int(
            db.execute(
                select(func.count(Prediction.id)).where(
                    Prediction.outcome == PredictionOutcome.FAILED
                )
            ).scalar_one()
        )

    assert after == before + 1, "the failure was not persisted"


@pytest.mark.integration
def test_failures_survive_a_fresh_session(app_client):
    """SC-012: durability, not an in-memory counter."""
    stats = app_client.get("/api/v1/predictions/stats").json()
    if stats["failed"] == 0:
        pytest.skip("no failures recorded yet")

    # A brand-new session reads the same count from the database.
    with SessionLocal() as db:
        persisted = int(
            db.execute(
                select(func.count(Prediction.id)).where(
                    Prediction.outcome == PredictionOutcome.FAILED
                )
            ).scalar_one()
        )

    assert persisted == stats["failed"]


@pytest.mark.integration
def test_failed_rows_carry_no_predicted_class(app_client):
    """The CHECK constraint should make the alternative impossible."""
    with SessionLocal() as db:
        bad = db.execute(
            select(func.count(Prediction.id)).where(
                Prediction.outcome == PredictionOutcome.FAILED,
                Prediction.predicted_car_model_id.isnot(None),
            )
        ).scalar_one()

    assert int(bad) == 0
