"""Upload rejection contract (FR-003, FR-019).

Each rejection has its own status code so the client can tell the cases apart,
and none of them may leave a prediction row behind -- a rejected file was never
classified.
"""

from __future__ import annotations

import pytest


def _count_predictions(client) -> int:
    return client.get("/api/v1/predictions?page_size=1").json()["total"]


@pytest.mark.contract
@pytest.mark.integration
def test_non_image_is_rejected_with_415(app_client, text_bytes):
    before = _count_predictions(app_client)

    response = app_client.post(
        "/api/v1/predictions",
        files={"file": ("notes.txt", text_bytes, "text/plain")},
    )

    assert response.status_code == 415
    body = response.json()
    assert body["error"]["code"] == "unsupported_media_type"
    assert "JPEG" in body["error"]["message"]
    assert _count_predictions(app_client) == before, "a rejected file must not create a row"


@pytest.mark.contract
@pytest.mark.integration
def test_oversize_upload_is_rejected_with_413(app_client, oversize_bytes):
    before = _count_predictions(app_client)

    response = app_client.post(
        "/api/v1/predictions",
        files={"file": ("huge.jpg", oversize_bytes, "image/jpeg")},
    )

    assert response.status_code == 413
    body = response.json()
    assert body["error"]["code"] == "file_too_large"
    assert "10 MB" in body["error"]["message"]
    assert _count_predictions(app_client) == before


@pytest.mark.contract
@pytest.mark.integration
def test_undecodable_image_is_rejected_with_400(app_client):
    """Declaring image/jpeg proves nothing; the bytes must actually decode."""
    before = _count_predictions(app_client)

    response = app_client.post(
        "/api/v1/predictions",
        files={"file": ("broken.jpg", b"\xff\xd8\xff\xe0 not really a jpeg", "image/jpeg")},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "undecodable_image"
    assert _count_predictions(app_client) == before


@pytest.mark.contract
@pytest.mark.integration
def test_every_error_uses_the_same_envelope(app_client, text_bytes):
    """One shape for all failures so the client renders them from one component."""
    response = app_client.post(
        "/api/v1/predictions",
        files={"file": ("notes.txt", text_bytes, "text/plain")},
    )
    body = response.json()

    assert set(body) == {"error"}
    assert "code" in body["error"]
    assert "message" in body["error"]


@pytest.mark.contract
@pytest.mark.integration
def test_error_message_never_leaks_a_stack_trace(app_client, text_bytes):
    response = app_client.post(
        "/api/v1/predictions",
        files={"file": ("notes.txt", text_bytes, "text/plain")},
    )
    message = response.json()["error"]["message"]

    assert "Traceback" not in message
    assert "File \"" not in message
