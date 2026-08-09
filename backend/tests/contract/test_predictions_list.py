"""GET /api/v1/predictions contract (FR-013)."""

from __future__ import annotations

import pytest


@pytest.mark.contract
@pytest.mark.integration
def test_list_shape(app_client):
    body = app_client.get("/api/v1/predictions").json()

    assert {"items", "page", "page_size", "total"} <= set(body)
    for item in body["items"]:
        assert {"prediction_id", "image_id", "thumbnail_url", "outcome", "created_at"} <= set(item)
        # Principle I: the client is given an API path, never a MinIO URL.
        assert item["thumbnail_url"].startswith("/api/v1/images/")


@pytest.mark.contract
@pytest.mark.integration
def test_entries_are_newest_first(app_client):
    items = app_client.get("/api/v1/predictions?page_size=50").json()["items"]
    timestamps = [i["created_at"] for i in items]
    assert timestamps == sorted(timestamps, reverse=True)


@pytest.mark.contract
@pytest.mark.integration
def test_outcome_filter_narrows_the_list(app_client):
    for outcome in ("succeeded", "failed"):
        body = app_client.get(f"/api/v1/predictions?outcome={outcome}").json()
        assert all(i["outcome"] == outcome for i in body["items"])


@pytest.mark.contract
@pytest.mark.integration
def test_car_model_filter_narrows_the_list(app_client):
    listing = app_client.get("/api/v1/predictions?outcome=succeeded&page_size=1").json()
    if not listing["items"]:
        pytest.skip("no successful prediction available")

    target = listing["items"][0]["predicted_car_model"]
    body = app_client.get(f"/api/v1/predictions?car_model={target}").json()

    assert body["items"], "filtering by an existing label returned nothing"
    assert all(i["predicted_car_model"] == target for i in body["items"])


@pytest.mark.contract
@pytest.mark.integration
def test_unknown_car_model_filter_returns_empty_not_error(app_client):
    body = app_client.get("/api/v1/predictions?car_model=Nonexistent%20Model").json()
    assert body["items"] == []
    assert body["total"] == 0


@pytest.mark.contract
@pytest.mark.integration
def test_paging_bounds_are_enforced(app_client):
    assert app_client.get("/api/v1/predictions?page=0").status_code == 422
    assert app_client.get("/api/v1/predictions?page_size=0").status_code == 422
    assert app_client.get("/api/v1/predictions?page_size=500").status_code == 422


@pytest.mark.contract
@pytest.mark.integration
def test_retention_bounds_the_history(app_client):
    """History can never exceed what retention keeps."""
    from src.core.config import get_settings
    from src.core.database import SessionLocal
    from src.services import retention

    with SessionLocal() as db:
        assert retention.count_uploads(db) <= get_settings().upload_retention_limit
