"""The 0.70 uncertainty boundary (FR-004).

The model has no way to say "none of these" -- a photo of a bicycle still returns
one of seven car models. The uncertainty flag is the only thing standing between
a weak guess and a confidently wrong identification, so the boundary is pinned
from both sides.
"""

from __future__ import annotations

import pytest

from src.api.v1.predictions import _is_uncertain
from src.core.config import get_settings


@pytest.mark.contract
def test_threshold_is_seventy_percent():
    assert get_settings().uncertainty_threshold == 0.70


@pytest.mark.contract
@pytest.mark.parametrize(
    ("confidence", "expected"),
    [
        (0.0, True),
        (0.5, True),
        (0.6999, True),
        (0.70, False),   # at the threshold -> confident
        (0.7001, False),
        (0.95, False),
        (1.0, False),
    ],
)
def test_flag_flips_exactly_at_the_boundary(confidence, expected):
    assert _is_uncertain(confidence) is expected


@pytest.mark.contract
def test_failed_prediction_has_no_uncertainty_verdict():
    """A failed attempt has no confidence, so 'uncertain' is undefined, not False."""
    assert _is_uncertain(None) is None


@pytest.mark.contract
@pytest.mark.integration
@pytest.mark.gpu
@pytest.mark.serial
def test_response_uncertain_flag_agrees_with_its_confidence(app_client, image_bytes):
    body = app_client.post(
        "/api/v1/predictions",
        files={"file": ("car.jpg", image_bytes, "image/jpeg")},
    ).json()

    assert body["uncertain"] is (body["confidence"] < 0.70)
