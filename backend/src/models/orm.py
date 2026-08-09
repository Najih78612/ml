"""ORM entities for the img_classifier schema.

Mirrors specs/001-image-classifier-webapp/data-model.md.

CONSTITUTION PRINCIPLE II: no table holds image bytes. Every image is referenced
by bucket plus object key; there is deliberately no BLOB/VARBINARY column here.
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.mysql import DATETIME as MySQLDateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base


class ImageScope(str, enum.Enum):
    TRAIN = "train"
    EVALUATION = "evaluation"
    UPLOAD = "upload"


class PredictionOutcome(str, enum.Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class CarModel(Base):
    """A recognized car label. Seeded from the model's sidecar, never hardcoded."""

    __tablename__ = "car_models"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        MySQLDateTime(fsp=6), nullable=False, server_default=func.now(6)
    )

    images: Mapped[list["Image"]] = relationship(
        back_populates="car_model", foreign_keys="Image.car_model_id"
    )


class ModelVersion(Base):
    """A trained artifact available for inference."""

    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    identifier: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    artifact_path: Mapped[str] = mapped_column(String(512), nullable=False)
    input_width: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    input_height: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    validation_accuracy: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        MySQLDateTime(fsp=6), nullable=False, server_default=func.now(6)
    )

    classes: Mapped[list["ModelVersionClass"]] = relationship(
        back_populates="model_version",
        cascade="all, delete-orphan",
        order_by="ModelVersionClass.position",
    )


class ModelVersionClass(Base):
    """Positional output-index to car-label mapping.

    This table is the reason predictions stay correct. The model emits an index;
    the name attached to that index comes from the sidecar's array order. A
    mismatch does not raise -- it silently relabels every prediction.
    """

    __tablename__ = "model_version_classes"

    model_version_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("model_versions.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    car_model_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("car_models.id"), nullable=False
    )

    model_version: Mapped[ModelVersion] = relationship(back_populates="classes")
    car_model: Mapped[CarModel] = relationship()

    __table_args__ = (
        UniqueConstraint("model_version_id", "car_model_id", name="uq_mvc_model_car"),
    )


class Image(Base):
    """A stored picture: migrated dataset image or user upload."""

    __tablename__ = "images"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    bucket: Mapped[str] = mapped_column(String(63), nullable=False)
    object_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    thumbnail_key: Mapped[str | None] = mapped_column(String(512), nullable=True, unique=True)
    scope: Mapped[ImageScope] = mapped_column(
        Enum(ImageScope, values_callable=lambda e: [m.value for m in e]), nullable=False
    )
    car_model_id: Mapped[int | None] = mapped_column(
        SmallInteger, ForeignKey("car_models.id"), nullable=True
    )
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        MySQLDateTime(fsp=6), nullable=False, server_default=func.now(6)
    )
    last_submitted_at: Mapped[datetime | None] = mapped_column(MySQLDateTime(fsp=6), nullable=True)

    # Deduplication is scoped to uploads only (FR-025). The dataset may legitimately
    # contain byte-identical files under different classes, so a plain unique index
    # on content_sha256 would break migration. MySQL has no partial index, so the
    # constraint rides on a generated column that is NULL outside upload scope --
    # and MySQL unique indexes ignore NULLs.
    upload_dedup_key: Mapped[str | None] = mapped_column(
        String(64),
        Computed("(IF(scope = 'upload', content_sha256, NULL))", persisted=True),
        nullable=True,
    )

    car_model: Mapped[CarModel | None] = relationship(
        back_populates="images", foreign_keys=[car_model_id]
    )
    predictions: Mapped[list["Prediction"]] = relationship(
        back_populates="image", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("upload_dedup_key", name="uq_images_upload_dedup"),
        Index("ix_images_scope_ingested", "scope", "ingested_at"),
        Index("ix_images_class_scope", "car_model_id", "scope", "id"),
        Index("ix_images_sha", "content_sha256"),
    )


class Prediction(Base):
    """One classification attempt -- succeeded or failed (FR-012, FR-023)."""

    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    image_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("images.id", ondelete="CASCADE"), nullable=False
    )
    model_version_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("model_versions.id"), nullable=False
    )
    outcome: Mapped[PredictionOutcome] = mapped_column(
        Enum(PredictionOutcome, values_callable=lambda e: [m.value for m in e]), nullable=False
    )
    predicted_car_model_id: Mapped[int | None] = mapped_column(
        SmallInteger, ForeignKey("car_models.id"), nullable=True
    )
    confidence: Mapped[float | None] = mapped_column(Numeric(6, 5), nullable=True)
    ranked_results: Mapped[list | None] = mapped_column(JSON, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        MySQLDateTime(fsp=6), nullable=False, server_default=func.now(6)
    )

    image: Mapped[Image] = relationship(back_populates="predictions")
    predicted_car_model: Mapped[CarModel | None] = relationship(
        foreign_keys=[predicted_car_model_id]
    )
    correction: Mapped["Correction | None"] = relationship(
        back_populates="prediction", cascade="all, delete-orphan", uselist=False
    )

    __table_args__ = (
        CheckConstraint(
            "("
            "  outcome = 'succeeded'"
            "  AND predicted_car_model_id IS NOT NULL"
            "  AND confidence IS NOT NULL"
            "  AND failure_reason IS NULL"
            ") OR ("
            "  outcome = 'failed'"
            "  AND predicted_car_model_id IS NULL"
            "  AND confidence IS NULL"
            "  AND failure_reason IS NOT NULL"
            ")",
            name="ck_predictions_outcome",
        ),
        Index("ix_predictions_created", "created_at"),
        Index("ix_predictions_outcome", "outcome"),
        Index("ix_predictions_predicted", "predicted_car_model_id"),
    )


class Correction(Base):
    """User-supplied true label for a prediction judged wrong (FR-014)."""

    __tablename__ = "corrections"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    prediction_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("predictions.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    correct_car_model_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("car_models.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        MySQLDateTime(fsp=6), nullable=False, server_default=func.now(6)
    )
    updated_at: Mapped[datetime] = mapped_column(
        MySQLDateTime(fsp=6), nullable=False, server_default=func.now(6), onupdate=func.now(6)
    )

    prediction: Mapped[Prediction] = relationship(back_populates="correction")
    correct_car_model: Mapped[CarModel] = relationship()


class DiagnosticRecord(Base):
    """Durable, capped record of a failed operation (FR-022, FR-028)."""

    __tablename__ = "diagnostic_records"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(
        MySQLDateTime(fsp=6), nullable=False, server_default=func.now(6)
    )
    operation: Mapped[str] = mapped_column(String(100), nullable=False)
    failure_category: Mapped[str] = mapped_column(String(100), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (Index("ix_diagnostics_occurred", "occurred_at"),)


__all__ = [
    "Base",
    "CarModel",
    "Correction",
    "DiagnosticRecord",
    "Image",
    "ImageScope",
    "ModelVersion",
    "ModelVersionClass",
    "Prediction",
    "PredictionOutcome",
]
