"""Migration resumability and idempotency (FR-008, FR-009, SC-009).

Re-running must transfer nothing and duplicate nothing. Existence in the
destination is the source of truth for "already done" -- deliberately, so an
interrupted run needs no progress file that could itself be lost or go stale.
"""

from __future__ import annotations

import subprocess
import sys

import pytest
from sqlalchemy import func, select

from src.core.config import REPO_ROOT
from src.core.database import SessionLocal
from src.models.orm import Image, ImageScope

DATASET_SCOPES = (ImageScope.TRAIN, ImageScope.EVALUATION)


def _dataset_count() -> int:
    with SessionLocal() as db:
        return int(
            db.execute(
                select(func.count(Image.id)).where(Image.scope.in_(DATASET_SCOPES))
            ).scalar_one()
        )


@pytest.mark.integration
def test_object_keys_are_unique(require_services):
    """A duplicate key would mean the same file was migrated twice."""
    with SessionLocal() as db:
        total = db.execute(
            select(func.count(Image.id)).where(Image.scope.in_(DATASET_SCOPES))
        ).scalar_one()
        distinct = db.execute(
            select(func.count(func.distinct(Image.object_key))).where(
                Image.scope.in_(DATASET_SCOPES)
            )
        ).scalar_one()

    assert int(total) == int(distinct), "duplicate object keys in the dataset"


@pytest.mark.integration
def test_dataset_images_are_never_upload_scope(require_services):
    """FR-027 depends on this: retention only ever selects upload scope.

    A dataset image mis-scoped as an upload would become purgeable.
    """
    with SessionLocal() as db:
        mis_scoped = db.execute(
            select(func.count(Image.id)).where(
                Image.scope == ImageScope.UPLOAD,
                Image.car_model_id.isnot(None),
                Image.object_key.like("dataset/%"),
            )
        ).scalar_one()

    assert int(mis_scoped) == 0, "a dataset image is scoped as an upload and could be purged"


@pytest.mark.integration
def test_dataset_keys_are_namespaced_away_from_uploads(require_services):
    with SessionLocal() as db:
        rows = db.execute(
            select(Image.object_key).where(Image.scope.in_(DATASET_SCOPES)).limit(50)
        ).scalars().all()

    if not rows:
        pytest.skip("dataset not migrated yet")

    assert all(k.startswith("dataset/") for k in rows)


@pytest.mark.integration
@pytest.mark.slow
def test_rerunning_the_migration_transfers_zero_duplicates(require_services):
    """SC-009. Runs the real script a second time."""
    before = _dataset_count()
    if before == 0:
        pytest.skip("dataset not migrated yet")

    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "migrate_dataset.py")],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        timeout=1800,
    )

    assert result.returncode == 0, f"re-run failed:\n{result.stdout[-2000:]}"
    assert "FAILURES: none" in result.stdout
    assert _dataset_count() == before, "a re-run changed the dataset row count"
