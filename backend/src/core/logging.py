"""Structured logging for failed operations.

FR-022 requires a durable record of every failed operation that survives a restart
of the application. Console output alone does not satisfy that -- closing the
terminal loses the history, which is exactly how an intermittent fault stays
invisible.

Two sinks are written:

* a rotating JSON-lines file under ``logs/`` -- the durable, greppable record;
* a ``diagnostic_records`` row via ``services.diagnostics`` -- so failures are
  countable in the UI without reading files (FR-024).

This module owns the file sink only. The database sink lives in
``services.diagnostics`` to keep this module free of ORM imports.
"""

from __future__ import annotations

import json
import logging
import logging.handlers
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import REPO_ROOT

LOG_DIR = REPO_ROOT / "logs"
LOG_FILE = LOG_DIR / "backend.jsonl"

_configured = False


class JsonLinesFormatter(logging.Formatter):
    """One JSON object per line -- greppable and machine-readable."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("operation", "failure_category", "detail"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: int = logging.INFO) -> None:
    global _configured
    if _configured:
        return

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger("img_classifier")
    root.setLevel(level)
    root.propagate = False

    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(JsonLinesFormatter())
    root.addHandler(file_handler)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    root.addHandler(console)

    _configured = True


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(f"img_classifier.{name}")


def log_failure(
    logger: logging.Logger,
    *,
    operation: str,
    failure_category: str,
    detail: str,
    exc_info: bool = False,
) -> None:
    """Record a failed operation to the durable file sink."""
    logger.error(
        "%s failed: %s",
        operation,
        failure_category,
        extra={
            "operation": operation,
            "failure_category": failure_category,
            "detail": detail,
        },
        exc_info=exc_info,
    )
