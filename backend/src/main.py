"""FastAPI application entry point.

    python -m uvicorn backend.src.main:app --reload --port 8000

Import order matters: ``core.config`` is imported first (transitively, before any
torch use) so cuDNN is disabled before a model is ever constructed.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .core.config import cudnn_is_disabled, get_settings
from .core.database import SessionLocal
from .core.logging import configure_logging, get_logger, log_failure
from .services import storage
from .services.inference import get_engine
from .services.registry import sync_from_engine

configure_logging()
logger = get_logger("main")

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load the model exactly once and prepare storage.

    Startup failures are logged and tolerated rather than fatal: /health then
    reports which dependency is down, which is far more useful than a process
    that refuses to boot with a stack trace.
    """
    logger.info("starting up; cuDNN disabled=%s", cudnn_is_disabled())

    try:
        storage.ensure_bucket()
    except Exception as exc:
        log_failure(
            logger,
            operation="startup_storage",
            failure_category="storage_unavailable",
            detail=str(exc),
        )

    try:
        engine = get_engine()
        engine.load()
        with SessionLocal() as db:
            sync_from_engine(db, engine)
    except Exception as exc:
        log_failure(
            logger,
            operation="startup_model_load",
            failure_category="model_load_failed",
            detail=str(exc),
            exc_info=True,
        )

    yield
    logger.info("shutting down")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Car Image Classifier API",
        version="1.0.0",
        description=(
            "Classifies car photographs against a seven-class model. "
            "Image bytes stream through this API; the client never contacts "
            "MySQL or MinIO directly."
        ),
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url="/docs",
        lifespan=lifespan,
    )

    from .api.v1 import corrections, dataset, health, images, predictions
    from .api.v1.errors import register_exception_handlers

    register_exception_handlers(app)

    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(predictions.router, prefix=API_PREFIX)
    app.include_router(corrections.router, prefix=API_PREFIX)
    app.include_router(images.router, prefix=API_PREFIX)
    app.include_router(dataset.router, prefix=API_PREFIX)

    return app


app = create_app()


def _settings_summary() -> str:
    s = get_settings()
    return (
        f"db={s.mysql_db} bucket={s.minio_bucket} "
        f"threshold={s.uncertainty_threshold} upload_cap={s.upload_retention_limit}"
    )
