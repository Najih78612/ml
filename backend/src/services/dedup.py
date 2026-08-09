"""Upload deduplication by content checksum (FR-025, FR-029)."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import ACCEPTED_CONTENT_TYPES
from ..models.orm import Image, ImageScope


def compute_checksum(data: bytes) -> str:
    """SHA-256 hex digest of the raw bytes.

    Exact match, not perceptual: two different cars must never collapse into one
    record just because they look alike (research.md Decision 7).
    """
    return hashlib.sha256(data).hexdigest()


def extension_for(content_type: str) -> str:
    return ACCEPTED_CONTENT_TYPES.get(content_type, ".bin")


def find_existing_upload(db: Session, checksum: str) -> Image | None:
    """Locate a stored UPLOAD with these exact bytes.

    Scoped to uploads deliberately: dataset images may legitimately repeat across
    classes, and reusing one as if it were an upload would corrupt the dataset's
    labelling.
    """
    return db.execute(
        select(Image).where(
            Image.content_sha256 == checksum,
            Image.scope == ImageScope.UPLOAD,
        )
    ).scalar_one_or_none()


def touch(db: Session, image: Image) -> Image:
    """Mark a reused upload as most-recently-submitted.

    FR-029: an actively re-used image must not be purged ahead of untouched
    older ones.
    """
    image.last_submitted_at = datetime.now(UTC).replace(tzinfo=None)
    db.add(image)
    db.flush()
    return image
