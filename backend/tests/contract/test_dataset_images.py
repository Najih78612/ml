"""GET /api/v1/dataset/images contract (FR-016, FR-017, SC-005).

Paging is mandatory: the largest class holds 814 images and SC-005 allows two
seconds for a first page.
"""

from __future__ import annotations

import pytest


def _skip_if_unmigrated(client):
    totals = client.get("/api/v1/dataset/classes").json()["totals"]
    if totals["all"] == 0:
        pytest.skip("dataset not migrated yet")


@pytest.mark.contract
@pytest.mark.integration
def test_requires_a_car_model(app_client):
    assert app_client.get("/api/v1/dataset/images").status_code == 422


@pytest.mark.contract
@pytest.mark.integration
def test_unknown_car_model_is_404(app_client):
    response = app_client.get("/api/v1/dataset/images?car_model=Nonexistent")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.contract
@pytest.mark.integration
def test_returns_only_the_requested_class(app_client):
    _skip_if_unmigrated(app_client)

    body = app_client.get("/api/v1/dataset/images?car_model=Rolls%20Royce").json()
    assert body["items"]
    assert all(i["car_model"] == "Rolls Royce" for i in body["items"])


@pytest.mark.contract
@pytest.mark.integration
def test_does_not_return_the_whole_class_at_once(app_client):
    """FR-017: the largest class must never arrive in one response."""
    _skip_if_unmigrated(app_client)

    body = app_client.get("/api/v1/dataset/images?car_model=Audi&page_size=50").json()

    assert len(body["items"]) <= 50
    assert body["total"] > len(body["items"]), "Audi should span multiple pages"


@pytest.mark.contract
@pytest.mark.integration
def test_split_filter_narrows_results(app_client):
    _skip_if_unmigrated(app_client)

    train = app_client.get("/api/v1/dataset/images?car_model=Swift&split=train").json()
    evaluation = app_client.get(
        "/api/v1/dataset/images?car_model=Swift&split=evaluation"
    ).json()

    assert all(i["split"] == "train" for i in train["items"])
    assert all(i["split"] == "evaluation" for i in evaluation["items"])
    assert train["total"] == 424
    assert evaluation["total"] == 101


@pytest.mark.contract
@pytest.mark.integration
def test_pages_do_not_overlap(app_client):
    _skip_if_unmigrated(app_client)

    p1 = app_client.get("/api/v1/dataset/images?car_model=Audi&page=1&page_size=20").json()
    p2 = app_client.get("/api/v1/dataset/images?car_model=Audi&page=2&page_size=20").json()

    ids1 = {i["image_id"] for i in p1["items"]}
    ids2 = {i["image_id"] for i in p2["items"]}
    assert not (ids1 & ids2), "pages returned overlapping images"


@pytest.mark.contract
@pytest.mark.integration
def test_thumbnail_urls_point_at_the_api(app_client):
    """Principle I: never a MinIO URL."""
    _skip_if_unmigrated(app_client)

    body = app_client.get("/api/v1/dataset/images?car_model=Audi&page_size=5").json()
    for item in body["items"]:
        assert item["thumbnail_url"].startswith("/api/v1/images/")
        assert "9000" not in item["thumbnail_url"]
