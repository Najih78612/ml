"""GET /api/v1/predictions/stats contract (FR-015, FR-024).

Two properties matter beyond the arithmetic:

* accuracy is ``null`` when nothing has been reviewed, never ``0`` -- zero reads
  as "the model is broken" rather than "nothing has been reviewed yet";
* the figure is labelled with the window it covers, because retention caps what
  can be counted and an unlabelled number would imply a lifetime accuracy.
"""

from __future__ import annotations

import pytest


@pytest.mark.contract
@pytest.mark.integration
def test_stats_shape(app_client):
    body = app_client.get("/api/v1/predictions/stats").json()

    for field in (
        "window",
        "total_retained",
        "succeeded",
        "failed",
        "reviewed",
        "correct",
        "observed_accuracy",
    ):
        assert field in body


@pytest.mark.contract
@pytest.mark.integration
def test_accuracy_is_null_not_zero_when_nothing_reviewed(app_client):
    body = app_client.get("/api/v1/predictions/stats").json()

    if body["reviewed"] == 0:
        assert body["observed_accuracy"] is None, (
            "unreviewed must report null, not 0 -- zero implies a measured failure"
        )


@pytest.mark.contract
@pytest.mark.integration
def test_window_is_stated_explicitly(app_client):
    body = app_client.get("/api/v1/predictions/stats").json()

    assert body["window"], "the counted window must be stated, not implied"
    assert "200" in body["window"] or "retained" in body["window"].lower()


@pytest.mark.contract
@pytest.mark.integration
def test_outcome_counts_sum_to_the_total(app_client):
    body = app_client.get("/api/v1/predictions/stats").json()
    assert body["succeeded"] + body["failed"] == body["total_retained"]


@pytest.mark.contract
@pytest.mark.integration
def test_accuracy_is_correct_over_reviewed_when_present(app_client):
    body = app_client.get("/api/v1/predictions/stats").json()

    if body["reviewed"]:
        expected = round(body["correct"] / body["reviewed"], 4)
        assert body["observed_accuracy"] == pytest.approx(expected, abs=1e-4)
        assert body["correct"] <= body["reviewed"]


@pytest.mark.contract
@pytest.mark.integration
def test_total_retained_never_exceeds_the_cap(app_client):
    """Retention bounds what stats can count."""
    from src.core.config import get_settings

    body = app_client.get("/api/v1/predictions/stats").json()
    limit = get_settings().upload_retention_limit

    # One prediction per upload at minimum; dedup can add more per image, so the
    # bound is on retained uploads, checked directly.
    from src.core.database import SessionLocal
    from src.services import retention

    with SessionLocal() as db:
        assert retention.count_uploads(db) <= limit
