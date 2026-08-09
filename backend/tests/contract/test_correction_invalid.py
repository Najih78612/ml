"""Correction rejection paths (FR-014)."""

from __future__ import annotations

import pytest


@pytest.mark.contract
@pytest.mark.integration
def test_unknown_car_model_is_rejected(app_client):
    listing = app_client.get("/api/v1/predictions?outcome=succeeded&page_size=1").json()
    if not listing["items"]:
        pytest.skip("no successful prediction available")

    pid = listing["items"][0]["prediction_id"]
    response = app_client.post(
        f"/api/v1/predictions/{pid}/correction",
        json={"correct_car_model": "Definitely Not A Real Car"},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    # The message must say what IS valid, not merely that the input was not.
    assert "Known models" in (body["error"].get("detail") or "")


@pytest.mark.contract
@pytest.mark.integration
def test_correcting_an_unknown_prediction_is_404(app_client):
    response = app_client.post(
        "/api/v1/predictions/99999999/correction",
        json={"correct_car_model": "Audi"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.contract
@pytest.mark.integration
def test_correcting_a_failed_prediction_is_rejected(app_client):
    """A failed attempt produced no label, so there is nothing to correct."""
    listing = app_client.get("/api/v1/predictions?outcome=failed&page_size=1").json()
    if not listing["items"]:
        pytest.skip("no failed prediction available")

    pid = listing["items"][0]["prediction_id"]
    response = app_client.post(
        f"/api/v1/predictions/{pid}/correction", json={"correct_car_model": "Audi"}
    )

    assert response.status_code == 422
    assert "successful" in response.json()["error"]["message"].lower()


@pytest.mark.contract
@pytest.mark.integration
def test_missing_body_is_a_validation_error(app_client):
    listing = app_client.get("/api/v1/predictions?page_size=1").json()
    if not listing["items"]:
        pytest.skip("no prediction available")

    pid = listing["items"][0]["prediction_id"]
    response = app_client.post(f"/api/v1/predictions/{pid}/correction", json={})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
