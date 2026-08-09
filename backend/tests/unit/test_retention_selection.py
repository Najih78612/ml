"""Retention selection logic (FR-026, FR-027).

THE HIGHEST-CONSEQUENCE TEST IN THE SUITE.

The 200 cap applies to user uploads only. A selection query that forgets its
upload-scope filter deletes the 3,352 training and 812 evaluation images -- the
only copy, once the local folders are removed. FR-027 forbids this absolutely.

These tests exercise the pure selection function with no database, so the filter
is verified independently of whatever the query layer does.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.models.orm import ImageScope
from src.services.retention import select_uploads_to_purge

NOW = datetime(2026, 8, 9, 12, 0, 0, tzinfo=UTC)


def _candidate(idx: int, scope: ImageScope, minutes_old: int, last_submitted=None):
    """Minimal stand-in for a row: (id, scope, ingested_at, last_submitted_at)."""
    return {
        "id": idx,
        "scope": scope,
        "ingested_at": NOW - timedelta(minutes=minutes_old),
        "last_submitted_at": last_submitted,
    }


def test_nothing_purged_below_the_limit():
    rows = [_candidate(i, ImageScope.UPLOAD, i) for i in range(5)]
    assert select_uploads_to_purge(rows, limit=200) == []


def test_purges_only_the_overflow_oldest_first():
    rows = [_candidate(i, ImageScope.UPLOAD, minutes_old=i) for i in range(1, 6)]
    # limit 3 of 5 -> the two oldest (largest minutes_old: ids 5 and 4) go.
    purged = select_uploads_to_purge(rows, limit=3)
    assert sorted(purged) == [4, 5]


def test_dataset_images_are_never_selected():
    """FR-027: the cap must never touch train or evaluation images."""
    uploads = [_candidate(i, ImageScope.UPLOAD, minutes_old=i) for i in range(1, 4)]
    dataset = [
        _candidate(100, ImageScope.TRAIN, minutes_old=9999),
        _candidate(101, ImageScope.EVALUATION, minutes_old=9998),
        _candidate(102, ImageScope.TRAIN, minutes_old=9997),
    ]

    purged = select_uploads_to_purge(uploads + dataset, limit=1)

    assert 100 not in purged
    assert 101 not in purged
    assert 102 not in purged
    assert set(purged) <= {1, 2, 3}


def test_dataset_only_input_purges_nothing_even_at_limit_zero():
    """The nastiest case: a tiny limit and nothing but dataset rows."""
    dataset = [_candidate(i, ImageScope.TRAIN, minutes_old=i) for i in range(1, 50)]
    assert select_uploads_to_purge(dataset, limit=0) == []


def test_dataset_rows_do_not_count_toward_the_upload_cap():
    """4,164 dataset rows must not push uploads over the limit."""
    uploads = [_candidate(i, ImageScope.UPLOAD, minutes_old=i) for i in range(1, 4)]
    dataset = [_candidate(1000 + i, ImageScope.TRAIN, minutes_old=i) for i in range(4164)]

    purged = select_uploads_to_purge(uploads + dataset, limit=200)

    assert purged == [], "dataset rows were counted toward the upload cap"


def test_reused_upload_is_ranked_by_last_submitted_at():
    """FR-029: a re-submitted image is recent again and must not purge first."""
    rows = [
        # Oldest by ingest, but re-submitted a minute ago -> should survive.
        _candidate(1, ImageScope.UPLOAD, minutes_old=500, last_submitted=NOW - timedelta(minutes=1)),
        _candidate(2, ImageScope.UPLOAD, minutes_old=10),
        _candidate(3, ImageScope.UPLOAD, minutes_old=20),
    ]

    purged = select_uploads_to_purge(rows, limit=2)

    assert purged == [3], "recency must use last_submitted_at when present"
    assert 1 not in purged
