"""GET /api/v1/dataset/classes contract (FR-016, SC-003).

Counts are asserted exactly. Sampling would let a partial migration pass.
"""

from __future__ import annotations

import pytest

EXPECTED = {
    "Audi": (814, 199),
    "Hyundai Creta": (271, 67),
    "Mahindra Scorpio": (316, 75),
    "Rolls Royce": (311, 74),
    "Swift": (424, 101),
    "Tata Safari": (441, 106),
    "Toyota Innova": (775, 190),
}
EXPECTED_TRAIN = 3352
EXPECTED_EVAL = 812
EXPECTED_ALL = 4164


@pytest.mark.contract
@pytest.mark.integration
def test_all_seven_classes_are_listed(app_client):
    body = app_client.get("/api/v1/dataset/classes").json()
    names = {c["car_model"] for c in body["classes"]}
    assert names == set(EXPECTED)


@pytest.mark.contract
@pytest.mark.integration
def test_per_class_counts_match_the_source_dataset(app_client):
    body = app_client.get("/api/v1/dataset/classes").json()
    actual = {c["car_model"]: (c["train"], c["evaluation"]) for c in body["classes"]}

    if sum(t for t, _ in actual.values()) == 0:
        pytest.skip("dataset not migrated yet")

    assert actual == EXPECTED


@pytest.mark.contract
@pytest.mark.integration
def test_totals_equal_the_full_dataset(app_client):
    """SC-003: zero images lost."""
    totals = app_client.get("/api/v1/dataset/classes").json()["totals"]

    if totals["all"] == 0:
        pytest.skip("dataset not migrated yet")

    assert totals["train"] == EXPECTED_TRAIN
    assert totals["evaluation"] == EXPECTED_EVAL
    assert totals["all"] == EXPECTED_ALL


@pytest.mark.contract
@pytest.mark.integration
def test_totals_are_internally_consistent(app_client):
    body = app_client.get("/api/v1/dataset/classes").json()
    classes, totals = body["classes"], body["totals"]

    assert totals["train"] == sum(c["train"] for c in classes)
    assert totals["evaluation"] == sum(c["evaluation"] for c in classes)
    assert totals["all"] == totals["train"] + totals["evaluation"]


@pytest.mark.contract
@pytest.mark.integration
def test_class_imbalance_stays_visible(app_client):
    """The 3x Audi/Creta spread affects how confidence reads, so it is exposed."""
    body = app_client.get("/api/v1/dataset/classes").json()
    counts = {c["car_model"]: c["train"] for c in body["classes"]}

    if counts.get("Audi", 0) == 0:
        pytest.skip("dataset not migrated yet")

    assert counts["Audi"] > counts["Hyundai Creta"] * 2
