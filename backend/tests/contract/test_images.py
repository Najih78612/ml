"""Image delivery contract (FR-018, Constitution Principle I).

A missing object must yield 404 so the UI renders a placeholder and keeps the
surrounding gallery working. Returning 500 would turn one bad object into an
apparent outage.
"""

from __future__ import annotations

import pytest


@pytest.mark.contract
@pytest.mark.integration
def test_unknown_image_id_is_404(app_client):
    response = app_client.get("/api/v1/images/99999999/content")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.contract
@pytest.mark.integration
def test_unknown_thumbnail_id_is_404(app_client):
    assert app_client.get("/api/v1/images/99999999/thumbnail").status_code == 404


@pytest.mark.contract
@pytest.mark.integration
def test_content_is_served_with_caching_headers(app_client):
    listing = app_client.get("/api/v1/predictions?page_size=1").json()
    if not listing["items"]:
        pytest.skip("no image available")

    image_id = listing["items"][0]["image_id"]
    response = app_client.get(f"/api/v1/images/{image_id}/content")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, max-age=3600"
    assert response.headers.get("etag")
    assert len(response.content) > 0


@pytest.mark.contract
@pytest.mark.integration
def test_thumbnail_is_smaller_than_full_content(app_client):
    listing = app_client.get("/api/v1/predictions?page_size=1").json()
    if not listing["items"]:
        pytest.skip("no image available")

    image_id = listing["items"][0]["image_id"]
    full = app_client.get(f"/api/v1/images/{image_id}/content")
    thumb = app_client.get(f"/api/v1/images/{image_id}/thumbnail")

    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/jpeg"

    from PIL import Image as PILImage
    import io

    img = PILImage.open(io.BytesIO(thumb.content))
    assert max(img.size) <= 256, "thumbnail exceeds the 256 px longest edge"
    assert len(thumb.content) <= len(full.content)


@pytest.mark.contract
@pytest.mark.integration
def test_missing_object_yields_404_not_500(app_client):
    """FR-018: a row whose object vanished must not break the page."""
    from src.core.database import SessionLocal
    from src.models.orm import Image, ImageScope
    from src.services import storage

    with SessionLocal() as db:
        orphan = Image(
            bucket="img-classifier",
            object_key="uploads/zz/deliberately-absent-object.jpg",
            thumbnail_key=None,
            scope=ImageScope.UPLOAD,
            content_type="image/jpeg",
            size_bytes=1,
            content_sha256="0" * 64,
        )
        db.add(orphan)
        db.commit()
        orphan_id = orphan.id

    try:
        response = app_client.get(f"/api/v1/images/{orphan_id}/content")
        assert response.status_code == 404, "a missing object must be 404, not 500"
        assert response.json()["error"]["code"] == "not_found"
    finally:
        with SessionLocal() as db:
            row = db.get(Image, orphan_id)
            if row:
                db.delete(row)
                db.commit()
        assert storage is not None
