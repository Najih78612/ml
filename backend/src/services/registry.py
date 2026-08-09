"""Seed the class registry from the model's sidecar.

FR-020: the recognized car models come from stored data and model metadata, never
from hardcoded application logic -- so adding a class is a data operation.

FR-021 / Constitution III: the ORDER comes from the sidecar's array, and is stored
positionally in model_version_classes. That order is how an output index becomes a
name; getting it wrong mislabels every prediction without raising.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.logging import get_logger
from ..models.orm import CarModel, ModelVersion, ModelVersionClass
from .inference import InferenceEngine

logger = get_logger("registry")


def get_or_create_car_model(db: Session, name: str) -> CarModel:
    """Race-tolerant get-or-create.

    The API's startup sync and the dataset migration script can run at the same
    time and both try to insert the same label. A plain SELECT-then-INSERT loses
    that race with a duplicate-key error, so the insert runs inside a SAVEPOINT:
    if it collides, the savepoint rolls back without poisoning the surrounding
    transaction and the existing row is re-read.
    """
    existing = db.execute(select(CarModel).where(CarModel.name == name)).scalar_one_or_none()
    if existing is not None:
        return existing

    try:
        with db.begin_nested():
            created = CarModel(name=name)
            db.add(created)
            db.flush()
        logger.info("registered car model %r", name)
        return created
    except IntegrityError:
        # Another process inserted it between our SELECT and INSERT.
        return db.execute(select(CarModel).where(CarModel.name == name)).scalar_one()


def sync_from_engine(db: Session, engine: InferenceEngine) -> ModelVersion:
    """Ensure car_models, model_versions and the positional map reflect the engine."""
    if not engine.classes:
        raise ValueError("Engine has no classes loaded; cannot seed the registry.")

    car_models = {name: get_or_create_car_model(db, name) for name in engine.classes}

    identifier = engine.identifier or "unknown"
    version = db.execute(
        select(ModelVersion).where(ModelVersion.identifier == identifier)
    ).scalar_one_or_none()

    if version is None:
        version = ModelVersion(
            identifier=identifier,
            artifact_path=str(engine_artifact_path()),
            input_width=engine.input_size[0],
            input_height=engine.input_size[1],
            validation_accuracy=engine.validation_accuracy,
            is_active=True,
        )
        db.add(version)
        db.flush()
    else:
        version.is_active = True

    # Exactly one active version.
    for other in db.execute(
        select(ModelVersion).where(ModelVersion.id != version.id)
    ).scalars():
        other.is_active = False

    # Rewrite the positional map so it always matches the sidecar exactly.
    db.query(ModelVersionClass).filter(
        ModelVersionClass.model_version_id == version.id
    ).delete()
    for position, name in enumerate(engine.classes):
        db.add(
            ModelVersionClass(
                model_version_id=version.id,
                position=position,
                car_model_id=car_models[name].id,
            )
        )

    db.commit()
    logger.info("registry synced: %s with %d classes", identifier, len(engine.classes))
    return version


def engine_artifact_path() -> str:
    from ..core.config import get_settings

    return str(get_settings().model_absolute_path)


def get_active_version(db: Session) -> ModelVersion | None:
    return db.execute(
        select(ModelVersion).where(ModelVersion.is_active.is_(True))
    ).scalar_one_or_none()


def car_model_by_name(db: Session, name: str) -> CarModel | None:
    return db.execute(select(CarModel).where(CarModel.name == name)).scalar_one_or_none()


def all_class_names(db: Session) -> list[str]:
    """Canonical class list in the active model's positional order."""
    version = get_active_version(db)
    if version is None:
        return [c.name for c in db.execute(select(CarModel).order_by(CarModel.name)).scalars()]
    rows = db.execute(
        select(CarModel.name)
        .join(ModelVersionClass, ModelVersionClass.car_model_id == CarModel.id)
        .where(ModelVersionClass.model_version_id == version.id)
        .order_by(ModelVersionClass.position)
    ).scalars().all()
    return list(rows)
