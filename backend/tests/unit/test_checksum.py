"""Content checksum behaviour (FR-025).

SHA-256 over the raw bytes gives an exact-match test. Perceptual hashing was
rejected in research.md Decision 7 precisely because it matches *similar* images
-- it would silently collapse two genuinely different cars into one record.
"""

from __future__ import annotations

import hashlib

from src.services.dedup import compute_checksum, extension_for
from tests.conftest import make_image_bytes


def test_checksum_is_sha256_hex():
    data = b"abc"
    assert compute_checksum(data) == hashlib.sha256(data).hexdigest()
    assert len(compute_checksum(data)) == 64


def test_identical_bytes_produce_identical_checksums():
    data = make_image_bytes()
    assert compute_checksum(data) == compute_checksum(bytes(data))


def test_different_images_produce_different_checksums():
    a = make_image_bytes(color=(10, 20, 30))
    b = make_image_bytes(color=(200, 100, 50))
    assert compute_checksum(a) != compute_checksum(b)


def test_single_byte_difference_changes_the_checksum():
    """Exact matching: near-identical must NOT collide."""
    a = make_image_bytes()
    b = bytearray(a)
    b[-1] = (b[-1] + 1) % 256
    assert compute_checksum(a) != compute_checksum(bytes(b))


def test_extension_mapping_covers_accepted_types():
    assert extension_for("image/jpeg") == ".jpg"
    assert extension_for("image/png") == ".png"
    assert extension_for("image/bmp") == ".bmp"
    assert extension_for("image/tiff") == ".tiff"


def test_extension_falls_back_for_unknown_type():
    assert extension_for("application/octet-stream") == ".bin"
