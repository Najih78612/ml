"""POST /api/v1/predictions/{id}/correction contract (FR-014)."""

from __future__ import annotations

import pytest


def _a_successful_prediction(client, image_bytes):
    body = client.post(
        "/api/v1/predictions", files={"file": ("c.jpg", image_bytes, "image/jpeg")}
    ).json()
    if body["outcome"] != "succeeded":
        pytest.skip("inference failed; cannot exercise corrections")
    return body


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_correction_is_stored_and_returned(app_client, image_bytes):
    prediction = _a_successful_prediction(app_client, image_bytes)
    classes = [c["car_model"] for c in app_client.get("/api/v1/dataset/classes").json()["classes"]]
    truth = next(c for c in classes if c != prediction["predicted_car_model"])

    response = app_client.post(
        f"/api/v1/predictions/{prediction['prediction_id']}/correction",
        json={"correct_car_model": truth},
    )

    assert response.status_code == 200
    assert response.json()["correct_car_model"] == truth


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_reposting_updates_rather_than_duplicating(app_client, image_bytes):
    prediction = _a_successful_prediction(app_client, image_bytes)
    classes = [c["car_model"] for c in app_client.get("/api/v1/dataset/classes").json()["classes"]]
    first, second = classes[0], classes[1]

    pid = prediction["prediction_id"]
    app_client.post(f"/api/v1/predictions/{pid}/correction", json={"correct_car_model": first})
    app_client.post(f"/api/v1/predictions/{pid}/correction", json={"correct_car_model": second})

    detail = app_client.get(f"/api/v1/predictions/{pid}").json()
    assert detail["correction"]["correct_car_model"] == second

    # A duplicate would violate the unique constraint on prediction_id.
    from sqlalchemy import func, select

    from src.core.database import SessionLocal
    from src.models.orm import Correction

    with SessionLocal() as db:
        count = db.execute(
            select(func.count(Correction.id)).where(Correction.prediction_id == pid)
        ).scalar_one()
    assert int(count) == 1


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_correction_appears_in_history(app_client, image_bytes):
    prediction = _a_successful_prediction(app_client, image_bytes)
    classes = [c["car_model"] for c in app_client.get("/api/v1/dataset/classes").json()["classes"]]
    truth = classes[-1]
    pid = prediction["prediction_id"]

    app_client.post(f"/api/v1/predictions/{pid}/correction", json={"correct_car_model": truth})

    listing = app_client.get("/api/v1/predictions?page_size=200").json()
    entry = next(i for i in listing["items"] if i["prediction_id"] == pid)
    assert entry["correction"]["correct_car_model"] == truth
