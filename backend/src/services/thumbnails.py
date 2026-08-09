"""Thumbnail generation.

Pre-generated at ingest rather than resized per request. SC-005 gives the gallery
2 seconds for the first page of the largest class (Audi, 814 images); streaming
full-size images through the API for a grid would miss that comfortably.
See research.md Decision 3.
"""

from __future__ import annotations

import io

from PIL import Image as PILImage
from PIL import ImageOps

from ..core.config import get_settings


class UndecodableImage(ValueError):
    """Bytes could not be decoded as an image."""


def decode(data: bytes) -> PILImage.Image:
    try:
        img = PILImage.open(io.BytesIO(data))
        img.load()
        return img
    except Exception as exc:
        raise UndecodableImage(str(exc)) from exc


def dimensions(data: bytes) -> tuple[int, int]:
    img = decode(data)
    return img.width, img.height


def make_thumbnail(data: bytes, max_edge: int | None = None) -> bytes:
    """Return JPEG thumbnail bytes with the longest edge at ``max_edge``.

    EXIF orientation is applied first, otherwise phone photos render sideways.
    Anything with transparency or an exotic mode is flattened to RGB, since JPEG
    cannot represent an alpha channel.
    """
    if max_edge is None:
        max_edge = get_settings().thumbnail_max_edge

    img = decode(data)
    img = ImageOps.exif_transpose(img)

    if img.mode in ("RGBA", "LA", "P"):
        background = PILImage.new("RGB", img.size, (255, 255, 255))
        converted = img.convert("RGBA")
        background.paste(converted, mask=converted.split()[-1])
        img = background
    elif img.mode != "RGB":
        img = img.convert("RGB")

    img.thumbnail((max_edge, max_edge), PILImage.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82, optimize=True)
    return buf.getvalue()
