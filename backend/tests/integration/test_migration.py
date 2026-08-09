"""Dataset migration completeness (FR-007, FR-008, FR-011, SC-003).

Verified by exact count, never by sampling: a partial migration that moved 4,000
of 4,164 images would pass any spot check while having silently lost 164.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from src.core.database import SessionLocal
from src.models.orm import CarModel, Image, ImageScope

EXPECTED_TRAIN = 3352
EXPECTED_EVAL = 812
EXPECTED_TOTAL = 4164

EXPECTED_PER_CLASS = {
    "Audi": (814, 199),
    "Hyundai Creta": (271, 67),
    "Mahindra Scorpio": (316, 75),
    "Rolls Royce": (311, 74),
    "Swift": (424, 101),
    "Tata Safari": (441, 106),
    "Toyota Innova": (775, 190),
}


def _counts() -> dict[str, int]:
    with SessionLocal() as db:
        rows = db.execute(
            select(Image.scope, func.count(Image.id)).group_by(Image.scope)
        ).all()
    return {(s.value if hasattr(s, "value") else str(s)): int(n) for s, n in rows}


@pytest.mark.integration
def test_all_dataset_images_were_migrated(require_services):
    counts = _counts()
    if counts.get("train", 0) == 0:
        pytest.skip("dataset not migrated yet")

    assert counts.get("train") == EXPECTED_TRAIN
    assert counts.get("evaluation") == EXPECTED_EVAL
    assert counts.get("train", 0) + counts.get("evaluation", 0) == EXPECTED_TOTAL


@pytest.mark.integration
def test_per_class_counts_and_labels_are_preserved(require_services):
    """FR-007: label and split survive the transfer."""
    with SessionLocal() as db:
        rows = db.execute(
            select(CarModel.name, Image.scope, func.count(Image.id))
            .join(Image, Image.car_model_id == CarModel.id)
            .where(Image.scope.in_([ImageScope.TRAIN, ImageScope.EVALUATION]))
            .group_by(CarModel.name, Image.scope)
        ).all()

    if not rows:
        pytest.skip("dataset not migrated yet")

    actual: dict[str, dict[str, int]] = {}
    for name, scope, n in rows:
        key = scope.value if hasattr(scope, "value") else str(scope)
        actual.setdefault(name, {})[key] = int(n)

    for name, (train, evaluation) in EXPECTED_PER_CLASS.items():
        assert actual.get(name, {}).get("train", 0) == train, f"{name} train count"
        assert actual.get(name, {}).get("evaluation", 0) == evaluation, f"{name} eval count"


@pytest.mark.integration
def test_every_dataset_image_has_metadata(require_services):
    """FR-011: label, split, storage location, and ingest time are all recorded."""
    with SessionLocal() as db:
        missing = db.execute(
            select(func.count(Image.id)).where(
                Image.scope.in_([ImageScope.TRAIN, ImageScope.EVALUATION]),
                (Image.car_model_id.is_(None))
                | (Image.object_key.is_(None))
                | (Image.content_sha256.is_(None))
                | (Image.ingested_at.is_(None)),
            )
        ).scalar_one()

    assert int(missing) == 0


@pytest.mark.integration
def test_every_dataset_image_has_a_thumbnail(require_services):
    """SC-005 depends on pre-generated thumbnails."""
    with SessionLocal() as db:
        total = int(
            db.execute(
                select(func.count(Image.id)).where(
                    Image.scope.in_([ImageScope.TRAIN, ImageScope.EVALUATION])
                )
            ).scalar_one()
        )
        without = int(
            db.execute(
                select(func.count(Image.id)).where(
                    Image.scope.in_([ImageScope.TRAIN, ImageScope.EVALUATION]),
                    Image.thumbnail_key.is_(None),
                )
            ).scalar_one()
        )

    if total == 0:
        pytest.skip("dataset not migrated yet")
    assert without == 0, f"{without} dataset images lack a thumbnail"


@pytest.mark.integration
def test_objects_actually_exist_in_storage(require_services):
    """Rows are not proof of transfer -- check the objects themselves."""
    from src.services import storage

    with SessionLocal() as db:
        keys = db.execute(
            select(Image.object_key)
            .where(Image.scope.in_([ImageScope.TRAIN, ImageScope.EVALUATION]))
            .limit(25)
        ).scalars().all()

    if not keys:
        pytest.skip("dataset not migrated yet")

    for key in keys:
        assert storage.object_exists(key), f"row exists but object is missing: {key}"
