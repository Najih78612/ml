"""POST /api/v1/predictions success contract (FR-001, FR-002)."""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_successful_prediction_shape(app_client, image_bytes):
    response = app_client.post(
        "/api/v1/predictions",
        files={"file": ("car.jpg", image_bytes, "image/jpeg")},
    )

    assert response.status_code == 201
    body = response.json()

    assert isinstance(body["prediction_id"], int)
    assert isinstance(body["image_id"], int)
    assert body["outcome"] == "succeeded"
    assert isinstance(body["predicted_car_model"], str) and body["predicted_car_model"]
    assert 0.0 <= body["confidence"] <= 1.0
    assert isinstance(body["uncertain"], bool)
    assert body["model_version"]
    assert body["created_at"]


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_returns_three_ranked_alternatives_descending(app_client, image_bytes):
    body = app_client.post(
        "/api/v1/predictions",
        files={"file": ("car.jpg", image_bytes, "image/jpeg")},
    ).json()

    ranked = body["ranked_results"]
    assert len(ranked) == 3, "FR-002 requires the top 3"

    confidences = [r["confidence"] for r in ranked]
    assert confidences == sorted(confidences, reverse=True), "must be ranked"
    assert ranked[0]["car_model"] == body["predicted_car_model"]
    assert ranked[0]["confidence"] == pytest.approx(body["confidence"], abs=1e-5)


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_predicted_class_is_one_of_the_known_labels(app_client, image_bytes):
    """No 'unknown' class exists -- output must always be a real label."""
    known = {c["car_model"] for c in app_client.get("/api/v1/dataset/classes").json()["classes"]}

    body = app_client.post(
        "/api/v1/predictions",
        files={"file": ("car.jpg", image_bytes, "image/jpeg")},
    ).json()

    assert body["predicted_car_model"] in known


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_uploaded_image_is_retained_and_retrievable(app_client, image_bytes):
    """US1 acceptance 4: the image stays viewable next to its result."""
    body = app_client.post(
        "/api/v1/predictions",
        files={"file": ("car.jpg", image_bytes, "image/jpeg")},
    ).json()

    content = app_client.get(f"/api/v1/images/{body['image_id']}/content")
    assert content.status_code == 200
    assert content.content == image_bytes

    thumb = app_client.get(f"/api/v1/images/{body['image_id']}/thumbnail")
    assert thumb.status_code == 200
    assert len(thumb.content) < len(image_bytes) or thumb.headers["content-type"] == "image/jpeg"


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_known_car_photo_classifies_without_error(app_client):
    """Correctness anchor on a real photograph from the repository.

    Asserts the pipeline produces a confident, well-formed answer on real input --
    synthetic solid-colour test images cannot exercise that.
    """
    sample = REPO_ROOT / "car.jpg"
    if not sample.exists():
        pytest.skip("car.jpg not present")

    body = app_client.post(
        "/api/v1/predictions",
        files={"file": ("car.jpg", sample.read_bytes(), "image/jpeg")},
    ).json()

    assert body["outcome"] == "succeeded"
    assert body["confidence"] > 0
    assert len(body["ranked_results"]) == 3
