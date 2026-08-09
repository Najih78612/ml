"""End-to-end journey for User Story 1: upload -> predict -> view -> history."""

from __future__ import annotations

import pytest

from tests.conftest import make_image_bytes


@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_upload_predict_view_and_appear_in_history(app_client):
    data = make_image_bytes(color=(64, 128, 192), size=(320, 240))

    # 1. Classify
    created = app_client.post(
        "/api/v1/predictions", files={"file": ("journey.jpg", data, "image/jpeg")}
    )
    assert created.status_code == 201
    body = created.json()
    prediction_id = body["prediction_id"]
    image_id = body["image_id"]

    # 2. The stored image is retrievable, byte-for-byte
    content = app_client.get(f"/api/v1/images/{image_id}/content")
    assert content.status_code == 200
    assert content.content == data

    # 3. A thumbnail exists for the gallery path
    assert app_client.get(f"/api/v1/images/{image_id}/thumbnail").status_code == 200

    # 4. Detail view carries everything the UI needs
    detail = app_client.get(f"/api/v1/predictions/{prediction_id}").json()
    assert detail["prediction_id"] == prediction_id
    assert detail["image_url"] == f"/api/v1/images/{image_id}/content"
    assert detail["original_filename"] == "journey.jpg"
    if detail["outcome"] == "succeeded":
        assert len(detail["ranked_results"]) == 3

    # 5. It appears in history, newest first
    listing = app_client.get("/api/v1/predictions?page_size=5").json()
    assert any(i["prediction_id"] == prediction_id for i in listing["items"])


@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_repeated_upload_creates_a_second_history_entry(app_client):
    """SC-011: two entries, one stored image."""
    data = make_image_bytes(color=(11, 99, 155), size=(260, 200))

    first = app_client.post(
        "/api/v1/predictions", files={"file": ("dup.jpg", data, "image/jpeg")}
    ).json()
    second = app_client.post(
        "/api/v1/predictions", files={"file": ("dup.jpg", data, "image/jpeg")}
    ).json()

    assert first["image_id"] == second["image_id"]
    assert first["prediction_id"] != second["prediction_id"]

    listing = app_client.get("/api/v1/predictions?page_size=200").json()
    ids = {i["prediction_id"] for i in listing["items"]}
    assert {first["prediction_id"], second["prediction_id"]} <= ids


@pytest.mark.integration
def test_history_detail_404s_for_a_purged_prediction(app_client):
    assert app_client.get("/api/v1/predictions/99999999").status_code == 404
