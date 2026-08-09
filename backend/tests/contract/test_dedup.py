"""Byte-identical upload handling (FR-025, FR-029, SC-011)."""

from __future__ import annotations

import pytest


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_second_identical_upload_reuses_the_stored_image(app_client, image_bytes):
    first = app_client.post(
        "/api/v1/predictions", files={"file": ("a.jpg", image_bytes, "image/jpeg")}
    ).json()
    second = app_client.post(
        "/api/v1/predictions", files={"file": ("b.jpg", image_bytes, "image/jpeg")}
    ).json()

    assert second["deduplicated"] is True
    assert second["image_id"] == first["image_id"], "identical bytes must reuse one image"
    assert second["prediction_id"] != first["prediction_id"], (
        "each attempt is still its own history entry (FR-025)"
    )


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_first_upload_is_not_marked_deduplicated(app_client):
    from tests.conftest import make_image_bytes

    unique = make_image_bytes(color=(7, 113, 191), size=(211, 173))
    body = app_client.post(
        "/api/v1/predictions", files={"file": ("fresh.jpg", unique, "image/jpeg")}
    ).json()

    assert body["deduplicated"] is False


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_different_images_are_stored_separately(app_client, image_bytes, other_image_bytes):
    a = app_client.post(
        "/api/v1/predictions", files={"file": ("a.jpg", image_bytes, "image/jpeg")}
    ).json()
    b = app_client.post(
        "/api/v1/predictions", files={"file": ("b.jpg", other_image_bytes, "image/jpeg")}
    ).json()

    assert a["image_id"] != b["image_id"]
    assert b["deduplicated"] is False


@pytest.mark.integration
def test_dataset_images_are_not_deduplicated_against_uploads():
    """FR-025 is upload-scoped.

    The dataset may legitimately hold byte-identical files under different
    classes; collapsing those would corrupt its labelling. The generated
    upload_dedup_key column is NULL outside upload scope precisely so the unique
    index cannot fire on dataset rows.
    """
    from sqlalchemy import text

    from src.core.database import engine

    with engine.connect() as conn:
        expression = conn.execute(
            text(
                "SELECT GENERATION_EXPRESSION FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'images' "
                "AND COLUMN_NAME = 'upload_dedup_key'"
            )
        ).scalar_one()

    assert "upload" in expression.lower()
    assert "content_sha256" in expression.lower()
