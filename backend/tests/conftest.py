"""Shared test fixtures.

Two rules shape this file:

1. GPU tests never run concurrently. Parallel CUDA contexts on the 6 GB RTX 3050
   produce misleading, non-deterministic failures -- the exact class of problem
   this project already spent a session diagnosing. pytest.ini deliberately omits
   xdist; do not add it.
2. Integration tests skip cleanly when MySQL or MinIO is unreachable, rather than
   failing. A missing service is an environment condition, not a defect.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

# backend/ on sys.path so `src.*` resolves.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from PIL import Image as PILImage  # noqa: E402


# --------------------------------------------------------------- helpers
def make_image_bytes(
    color: tuple[int, int, int] = (120, 140, 200),
    size: tuple[int, int] = (240, 180),
    fmt: str = "JPEG",
) -> bytes:
    buf = io.BytesIO()
    PILImage.new("RGB", size, color).save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture
def image_bytes() -> bytes:
    return make_image_bytes()


@pytest.fixture
def other_image_bytes() -> bytes:
    return make_image_bytes(color=(30, 200, 90), size=(200, 200))


@pytest.fixture
def oversize_bytes() -> bytes:
    """Just over the 10 MB limit, without decoding cost."""
    return b"\xff\xd8\xff\xe0" + b"\x00" * (10 * 1024 * 1024 + 1)


@pytest.fixture
def text_bytes() -> bytes:
    return b"this is definitely not an image"


# ------------------------------------------------------- service probes
def mysql_available() -> bool:
    try:
        from src.core.database import database_is_reachable

        return database_is_reachable()
    except Exception:
        return False


def minio_available() -> bool:
    try:
        from src.services import storage

        return storage.storage_is_reachable()
    except Exception:
        return False


@pytest.fixture(scope="session")
def require_services() -> None:
    missing = []
    if not mysql_available():
        missing.append("MySQL")
    if not minio_available():
        missing.append("MinIO")
    if missing:
        pytest.skip(f"integration services unavailable: {', '.join(missing)}")


@pytest.fixture(scope="session")
def app_client(require_services):
    """TestClient with the real application, including lifespan model load."""
    from fastapi.testclient import TestClient

    from src.main import app

    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="session")
def light_client():
    """TestClient WITHOUT lifespan -- no model load, no GPU.

    Used by contract tests that only need routing and error-shape behaviour.
    """
    from fastapi.testclient import TestClient

    from src.main import app

    return TestClient(app)
