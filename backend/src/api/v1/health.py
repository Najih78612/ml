"""Dependency reachability.

Reports each dependency separately so a failure is attributable rather than a
generic "it's broken".

``model.cudnn_enabled`` is surfaced deliberately: Constitution Principle III
requires it to be false, and exposing it turns a silent regression into something
a test can assert (see tests/contract/test_health.py).
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from ...core.config import cudnn_is_disabled, get_settings
from ...core.database import database_is_reachable
from ...models.schemas import (
    DatabaseHealth,
    HealthResponse,
    ModelHealth,
    StorageHealth,
)
from ...services import storage
from ...services.inference import get_engine

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, response_model_by_alias=True)
def health(response: Response) -> HealthResponse:
    s = get_settings()
    engine = get_engine()

    model = ModelHealth(
        loaded=engine.is_loaded,
        identifier=engine.identifier,
        classes=len(engine.classes),
        cudnn_enabled=not cudnn_is_disabled(),
    )
    store = StorageHealth(reachable=storage.storage_is_reachable(), bucket=s.minio_bucket)
    database = DatabaseHealth(reachable=database_is_reachable(), schema_name=s.mysql_db)

    healthy = model.loaded and store.reachable and database.reachable
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if healthy else "degraded",
        model=model,
        storage=store,
        database=database,
    )
