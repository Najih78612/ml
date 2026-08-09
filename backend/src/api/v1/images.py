"""Image byte delivery.

CONSTITUTION PRINCIPLE I: bytes stream through the API. Presigned MinIO URLs were
rejected in research.md Decision 2 because they put the browser in direct contact
with object storage, which the constitution forbids -- even though no long-lived
credential leaks.

A missing object yields 404 (the UI shows a placeholder and keeps rendering,
FR-018); unreachable storage yields 503. Conflating the two would turn one bad
object into an apparent outage.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ...core.database import get_db
from ...models.orm import Image
from ...services import storage
from . import errors

router = APIRouter(tags=["images"])

CACHE_CONTROL = "private, max-age=3600"


def _load(db: Session, image_id: int) -> Image:
    image = db.get(Image, image_id)
    if image is None:
        raise errors.not_found(f"Image {image_id}")
    return image


def _serve(object_key: str, content_type: str, etag: str) -> Response:
    try:
        data = storage.get_object(object_key)
    except storage.ObjectMissing as exc:
        raise errors.not_found("The stored image object") from exc
    except storage.StorageUnavailable as exc:
        raise errors.storage_unavailable(str(exc)) from exc

    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": CACHE_CONTROL, "ETag": f'"{etag}"'},
    )


@router.get("/images/{image_id}/content")
def image_content(image_id: int, db: Session = Depends(get_db)) -> Response:
    image = _load(db, image_id)
    return _serve(image.object_key, image.content_type, image.content_sha256)


@router.get("/images/{image_id}/thumbnail")
def image_thumbnail(image_id: int, db: Session = Depends(get_db)) -> Response:
    image = _load(db, image_id)

    if not image.thumbnail_key:
        # Pre-generated thumbnails are the norm; fall back rather than 404 so a
        # gallery still renders for images ingested before thumbnailing existed.
        return _serve(image.object_key, image.content_type, image.content_sha256)

    try:
        return _serve(image.thumbnail_key, "image/jpeg", f"{image.content_sha256}-thumb")
    except Exception:
        return _serve(image.object_key, image.content_type, image.content_sha256)
