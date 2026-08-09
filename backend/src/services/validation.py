"""Upload validation (FR-003).

Order matters: size is checked before decoding, so a 500 MB file is rejected
without Pillow attempting to parse it.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core.config import ACCEPTED_CONTENT_TYPES, get_settings
from .thumbnails import UndecodableImage, decode


class ValidationFailure(Exception):
    """Base for the three distinct rejection reasons, each a different status."""


class UnsupportedType(ValidationFailure):
    pass


class TooLarge(ValidationFailure):
    pass


class Undecodable(ValidationFailure):
    pass


@dataclass(frozen=True)
class ValidatedImage:
    data: bytes
    content_type: str
    width: int
    height: int
    size_bytes: int


def validate_upload(data: bytes, content_type: str | None, filename: str | None = None) -> ValidatedImage:
    settings = get_settings()

    normalized = (content_type or "").split(";")[0].strip().lower()
    if normalized not in ACCEPTED_CONTENT_TYPES:
        raise UnsupportedType(
            f"{normalized or 'unknown'} is not accepted; "
            f"expected one of {', '.join(sorted(ACCEPTED_CONTENT_TYPES))}"
        )

    if len(data) > settings.max_upload_bytes:
        raise TooLarge(f"received {len(data) / (1024 * 1024):.1f} MB")

    if not data:
        raise Undecodable("the uploaded file is empty")

    # Declaring image/jpeg proves nothing -- decode to confirm.
    try:
        img = decode(data)
        width, height = img.width, img.height
    except UndecodableImage as exc:
        raise Undecodable(str(exc)) from exc

    return ValidatedImage(
        data=data,
        content_type=normalized,
        width=width,
        height=height,
        size_bytes=len(data),
    )
