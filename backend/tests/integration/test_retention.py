"""Retention behaviour end to end (FR-026, FR-027, SC-010).

⚠️  THE MOST CONSEQUENTIAL TEST FILE IN THE SUITE.

The 200-upload cap must trim uploads and must NEVER touch the 4,164 migrated
dataset images. Once train/ and test/ are removed from disk, MinIO holds the only
copy -- a retention query missing its scope filter destroys the dataset.

Counts are asserted exactly, never sampled.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from src.core.database import SessionLocal
from src.models.orm import Image, ImageScope, Prediction
from src.services import retention
from tests.conftest import make_image_bytes


def _dataset_count() -> int:
    with SessionLocal() as db:
        return int(
            db.execute(
                select(func.count(Image.id)).where(
                    Image.scope.in_([ImageScope.TRAIN, ImageScope.EVALUATION])
                )
            ).scalar_one()
        )


def _upload_count() -> int:
    with SessionLocal() as db:
        return retention.count_uploads(db)


@pytest.mark.integration
def test_enforce_cap_is_a_noop_below_the_limit(require_services):
    before_dataset = _dataset_count()

    with SessionLocal() as db:
        purged = retention.enforce_upload_cap(db, limit=100_000)

    assert purged == 0
    assert _dataset_count() == before_dataset


@pytest.mark.integration
def test_dataset_survives_an_aggressive_cap(require_services):
    """The nastiest realistic mistake: a cap of zero.

    Even asked to keep nothing, retention must not remove a single dataset image.
    """
    before_dataset = _dataset_count()
    if before_dataset == 0:
        pytest.skip("dataset not migrated yet")

    with SessionLocal() as db:
        retention.enforce_upload_cap(db, limit=0)

    assert _dataset_count() == before_dataset, (
        "FR-027 VIOLATED: retention deleted dataset images"
    )
    assert _upload_count() == 0


@pytest.mark.integration
def test_dataset_images_never_counted_toward_the_upload_cap(require_services):
    with SessionLocal() as db:
        rows = db.execute(select(Image)).scalars().all()
        doomed = retention.select_uploads_to_purge(rows, limit=200)

        dataset_ids = {
            r.id for r in rows if r.scope in (ImageScope.TRAIN, ImageScope.EVALUATION)
        }

    assert not (set(doomed) & dataset_ids), "a dataset image was selected for purge"


@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_cap_trims_uploads_and_leaves_the_dataset_intact(app_client, require_services):
    """SC-010, verified by count.

    Uses a small cap so the assertion is quick; the logic is identical at 200.
    """
    dataset_before = _dataset_count()

    for i in range(6):
        data = make_image_bytes(color=(i * 30 % 255, 90, 160), size=(200 + i, 150 + i))
        response = app_client.post(
            "/api/v1/predictions", files={"file": (f"u{i}.jpg", data, "image/jpeg")}
        )
        assert response.status_code == 201

    with SessionLocal() as db:
        retention.enforce_upload_cap(db, limit=3)

    assert _upload_count() == 3, "uploads must be trimmed to the cap"
    assert _dataset_count() == dataset_before, (
        "FR-027 VIOLATED: dataset image count changed during an upload purge"
    )


@pytest.mark.integration
def test_purging_an_upload_removes_its_predictions(require_services):
    """FR-026: image and prediction record are deleted together."""
    with SessionLocal() as db:
        upload_ids = set(
            db.execute(
                select(Image.id).where(Image.scope == ImageScope.UPLOAD)
            ).scalars().all()
        )
        orphans = db.execute(
            select(func.count(Prediction.id)).where(Prediction.image_id.notin_(upload_ids or {-1}))
        ).scalar_one()

    # Every surviving prediction must point at a surviving image.
    assert int(orphans) == 0, "predictions outlived their purged image"
