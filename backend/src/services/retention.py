"""Upload retention (FR-026, FR-027, FR-029).

⚠️  THE HIGHEST-CONSEQUENCE MODULE IN THIS CODEBASE.

The 200 cap applies to USER UPLOADS ONLY. The migrated dataset -- 3,352 training
and 812 evaluation images -- is exempt, is not counted toward the cap, and must
never be deleted, trimmed, or overwritten by anything here (FR-027). Once the
local train/ and test/ folders are removed after migration, MinIO holds the only
copy: a retention query missing its scope filter destroys the dataset.

Every query below filters ``Image.scope == ImageScope.UPLOAD``. Do not remove it.

Write ordering (research.md Decision 8): database rows are deleted and committed
BEFORE the MinIO objects. A crash between the two leaves an orphaned object --
reclaimable waste -- rather than a row pointing at an object that no longer
exists, which surfaces to the user as a broken image.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.logging import get_logger
from ..models.orm import Image, ImageScope
from . import storage

logger = get_logger("retention")


def _recency(row: Any) -> Any:
    """Sort key: last submission if the upload was re-used, else ingest time."""
    if isinstance(row, dict):
        return row.get("last_submitted_at") or row.get("ingested_at")
    return row.last_submitted_at or row.ingested_at


def _scope_of(row: Any) -> ImageScope:
    return row["scope"] if isinstance(row, dict) else row.scope


def _id_of(row: Any) -> int:
    return row["id"] if isinstance(row, dict) else row.id


def select_uploads_to_purge(rows: Iterable[Any], limit: int | None = None) -> list[int]:
    """Return the ids of uploads that exceed ``limit``, oldest first.

    Pure function over candidate rows so the upload-scope filter is testable
    without a database. Accepts ORM objects or plain dicts.

    Dataset rows are discarded up front -- they are neither purgeable nor counted.
    """
    if limit is None:
        limit = get_settings().upload_retention_limit

    uploads = [r for r in rows if _scope_of(r) == ImageScope.UPLOAD]
    if len(uploads) <= limit:
        return []

    newest_first = sorted(uploads, key=_recency, reverse=True)
    return [_id_of(r) for r in newest_first[limit:]]


def enforce_upload_cap(db: Session, limit: int | None = None) -> int:
    """Trim uploads to the cap. Returns how many were purged.

    Deletes the Image row, which cascades to its predictions and their
    corrections, then removes the objects from MinIO.
    """
    if limit is None:
        limit = get_settings().upload_retention_limit

    # SCOPE FILTER — the single line protecting 4,164 dataset images.
    candidates: Sequence[Image] = db.execute(
        select(Image).where(Image.scope == ImageScope.UPLOAD)
    ).scalars().all()

    doomed_ids = select_uploads_to_purge(candidates, limit=limit)
    if not doomed_ids:
        return 0

    doomed = [img for img in candidates if img.id in set(doomed_ids)]

    # Capture keys before the rows vanish.
    keys: list[str] = []
    for img in doomed:
        if img.scope != ImageScope.UPLOAD:  # defensive: never reachable
            raise RuntimeError(
                f"retention attempted to purge a {img.scope} image (id={img.id}); "
                "this would destroy dataset data and is forbidden by FR-027"
            )
        keys.append(img.object_key)
        if img.thumbnail_key:
            keys.append(img.thumbnail_key)
        db.delete(img)

    db.commit()  # rows gone and durable before any object is touched

    for key in keys:
        storage.delete_object(key)

    logger.info("purged %d upload(s) beyond the cap of %d", len(doomed), limit)
    return len(doomed)


def count_uploads(db: Session) -> int:
    from sqlalchemy import func

    return int(
        db.execute(
            select(func.count(Image.id)).where(Image.scope == ImageScope.UPLOAD)
        ).scalar_one()
    )


def count_dataset_images(db: Session) -> int:
    """Used by tests to prove retention never touched the dataset."""
    from sqlalchemy import func

    return int(
        db.execute(
            select(func.count(Image.id)).where(
                Image.scope.in_([ImageScope.TRAIN, ImageScope.EVALUATION])
            )
        ).scalar_one()
    )
