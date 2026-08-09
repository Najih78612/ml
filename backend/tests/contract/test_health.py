"""GET /api/v1/health contract.

The load-bearing assertion is ``cudnn_enabled is False``. Constitution Principle
III requires cuDNN to stay disabled; without a test, a regression is silent until
CUDA faults start appearing at random during training or inference.
"""

from __future__ import annotations

import pytest


@pytest.mark.contract
def test_health_reports_cudnn_disabled(light_client):
    response = light_client.get("/api/v1/health")
    body = response.json()

    assert response.status_code in (200, 503)
    assert body["model"]["cudnn_enabled"] is False, (
        "cuDNN is ENABLED. Constitution Principle III requires it disabled; this "
        "configuration produces intermittent CUDA faults on this GPU."
    )


@pytest.mark.contract
def test_health_reports_each_dependency_separately(light_client):
    """A failure must be attributable, not a generic 'degraded'."""
    body = light_client.get("/api/v1/health").json()

    assert body["status"] in ("ok", "degraded")
    for section in ("model", "storage", "database"):
        assert section in body

    assert isinstance(body["model"]["loaded"], bool)
    assert isinstance(body["storage"]["reachable"], bool)
    assert isinstance(body["database"]["reachable"], bool)
    assert body["storage"]["bucket"]
    assert body["database"]["schema"]


@pytest.mark.contract
def test_health_status_reflects_dependencies(light_client):
    body = light_client.get("/api/v1/health").json()
    all_up = (
        body["model"]["loaded"]
        and body["storage"]["reachable"]
        and body["database"]["reachable"]
    )
    assert body["status"] == ("ok" if all_up else "degraded")


@pytest.mark.contract
def test_cudnn_disabled_at_module_import():
    """Belt and braces: assert the live torch flag, not just the API response."""
    import torch

    from src.core.config import cudnn_is_disabled

    assert cudnn_is_disabled() is True
    assert torch.backends.cudnn.enabled is False
