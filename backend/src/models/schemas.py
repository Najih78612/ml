"""Pydantic request/response models matching contracts/api.md."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# ----------------------------------------------------------------- errors
class ErrorBody(BaseModel):
    code: str
    message: str
    detail: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


# ----------------------------------------------------------------- health
class ModelHealth(BaseModel):
    loaded: bool
    identifier: str | None = None
    classes: int = 0
    # Constitution Principle III requires this to be False. Exposing it makes a
    # regression observable instead of silent.
    cudnn_enabled: bool


class StorageHealth(BaseModel):
    reachable: bool
    bucket: str


class DatabaseHealth(BaseModel):
    reachable: bool
    schema_name: str = Field(serialization_alias="schema")


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    model: ModelHealth
    storage: StorageHealth
    database: DatabaseHealth


# ------------------------------------------------------------ predictions
class RankedResult(BaseModel):
    car_model: str
    confidence: float


class PredictionCreated(BaseModel):
    prediction_id: int
    image_id: int
    outcome: Literal["succeeded", "failed"]
    predicted_car_model: str | None = None
    confidence: float | None = None
    uncertain: bool | None = None
    ranked_results: list[RankedResult] | None = None
    failure_reason: str | None = None
    model_version: str
    deduplicated: bool = False
    created_at: datetime


class CorrectionOut(BaseModel):
    correct_car_model: str
    created_at: datetime


class PredictionListItem(BaseModel):
    prediction_id: int
    image_id: int
    thumbnail_url: str
    outcome: Literal["succeeded", "failed"]
    predicted_car_model: str | None = None
    confidence: float | None = None
    uncertain: bool | None = None
    failure_reason: str | None = None
    correction: CorrectionOut | None = None
    created_at: datetime


class PredictionListResponse(BaseModel):
    items: list[PredictionListItem]
    page: int
    page_size: int
    total: int


class PredictionDetail(BaseModel):
    prediction_id: int
    image_id: int
    image_url: str
    thumbnail_url: str
    original_filename: str | None = None
    outcome: Literal["succeeded", "failed"]
    predicted_car_model: str | None = None
    confidence: float | None = None
    uncertain: bool | None = None
    ranked_results: list[RankedResult] | None = None
    failure_reason: str | None = None
    correction: CorrectionOut | None = None
    model_version: str
    created_at: datetime


class StatsResponse(BaseModel):
    window: str
    total_retained: int
    succeeded: int
    failed: int
    reviewed: int
    correct: int
    # null -- never 0 -- when nothing has been reviewed. Zero would read as
    # "the model is broken" rather than "nothing has been reviewed yet".
    observed_accuracy: float | None = None


# ----------------------------------------------------------- corrections
class CorrectionRequest(BaseModel):
    correct_car_model: str


# -------------------------------------------------------------- dataset
class ClassCount(BaseModel):
    car_model: str
    train: int
    evaluation: int


class ClassTotals(BaseModel):
    train: int
    evaluation: int
    all: int


class DatasetClassesResponse(BaseModel):
    classes: list[ClassCount]
    totals: ClassTotals


class DatasetImageItem(BaseModel):
    image_id: int
    thumbnail_url: str
    car_model: str | None = None
    split: str


class DatasetImagesResponse(BaseModel):
    items: list[DatasetImageItem]
    page: int
    page_size: int
    total: int
