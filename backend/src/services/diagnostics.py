"""Durable diagnostic records with a hard 200-row cap (FR-022, FR-028).

The cap here is one of two INDEPENDENT counters of 200. The other governs user
uploads. Neither ever applies to the migrated training/evaluation dataset
(FR-027).
"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.logging import get_logger
from ..models.orm import DiagnosticRecord

logger = get_logger("diagnostics")


def record_failure(
    db: Session,
    *,
    operation: str,
    failure_category: str,
    detail: str | None = None,
    commit: bool = True,
) -> DiagnosticRecord | None:
    """Persist a failure so it is countable in the UI without reading log files.

    Never raises: a diagnostics write failing must not mask the original error
    that we are trying to record.
    """
    try:
        row = DiagnosticRecord(
            operation=operation,
            failure_category=failure_category,
            detail=(detail or "")[:65535] or None,
        )
        db.add(row)
        db.flush()
        enforce_cap(db)
        if commit:
            db.commit()
        return row
    except Exception as exc:
        logger.warning("could not persist diagnostic record: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass
        return None


def enforce_cap(db: Session, limit: int | None = None) -> int:
    """Trim to the newest ``limit`` rows. Returns how many were deleted."""
    if limit is None:
        limit = get_settings().diagnostic_retention_limit

    keep_ids = db.execute(
        select(DiagnosticRecord.id)
        .order_by(DiagnosticRecord.occurred_at.desc(), DiagnosticRecord.id.desc())
        .limit(limit)
    ).scalars().all()

    if not keep_ids:
        return 0

    result = db.execute(
        delete(DiagnosticRecord).where(DiagnosticRecord.id.notin_(keep_ids))
    )
    return int(result.rowcount or 0)


def count(db: Session) -> int:
    from sqlalchemy import func

    return int(db.execute(select(func.count(DiagnosticRecord.id))).scalar_one())
