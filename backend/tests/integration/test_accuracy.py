"""Observed accuracy matches a manual recount (FR-015, SC-007)."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from src.core.database import SessionLocal
from src.models.orm import Correction, Prediction


@pytest.mark.integration
def test_accuracy_matches_a_hand_recount(app_client, require_services):
    """Recompute independently of the endpoint's SQL and compare."""
    with SessionLocal() as db:
        pairs = db.execute(
            select(Prediction.predicted_car_model_id, Correction.correct_car_model_id).join(
                Correction, Correction.prediction_id == Prediction.id
            )
        ).all()

    reviewed = len(pairs)
    correct = sum(1 for predicted, actual in pairs if predicted == actual)

    stats = app_client.get("/api/v1/predictions/stats").json()

    assert stats["reviewed"] == reviewed
    assert stats["correct"] == correct

    if reviewed == 0:
        assert stats["observed_accuracy"] is None
    else:
        assert stats["observed_accuracy"] == pytest.approx(round(correct / reviewed, 4), abs=1e-4)


@pytest.mark.integration
def test_accuracy_counts_only_reviewed_predictions(app_client, require_services):
    """Unreviewed predictions must not be assumed correct or incorrect."""
    stats = app_client.get("/api/v1/predictions/stats").json()

    assert stats["reviewed"] <= stats["total_retained"]
    assert stats["correct"] <= stats["reviewed"]


@pytest.mark.integration
def test_window_label_is_present_so_the_figure_is_not_overread(app_client, require_services):
    stats = app_client.get("/api/v1/predictions/stats").json()
    assert stats["window"]
    assert "retained" in stats["window"].lower()
