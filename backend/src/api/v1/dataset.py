"""Dataset browsing (FR-016, FR-017).

Per-class counts stay visible because the dataset is materially imbalanced --
Audi has 814 training images against Hyundai Creta's 271, a 3x spread. That
affects how a confidence value should be read, so hiding the counts would hide
the caveat.

Paging is mandatory: the largest class holds 814 images and SC-005 allows 2
seconds for a first page.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.database import get_db
from ...models.orm import CarModel, Image, ImageScope
from ...models.schemas import (
    ClassCount,
    ClassTotals,
    DatasetClassesResponse,
    DatasetImageItem,
    DatasetImagesResponse,
)
from ...services import registry
from . import errors

router = APIRouter(tags=["dataset"])

DATASET_SCOPES = (ImageScope.TRAIN, ImageScope.EVALUATION)


@router.get("/dataset/classes", response_model=DatasetClassesResponse)
def dataset_classes(db: Session = Depends(get_db)) -> DatasetClassesResponse:
    rows = db.execute(
        select(CarModel.name, Image.scope, func.count(Image.id))
        .join(Image, Image.car_model_id == CarModel.id)
        .where(Image.scope.in_(DATASET_SCOPES))
        .group_by(CarModel.name, Image.scope)
    ).all()

    counts: dict[str, dict[str, int]] = {}
    for name, scope, total in rows:
        bucket = counts.setdefault(name, {"train": 0, "evaluation": 0})
        key = scope.value if hasattr(scope, "value") else str(scope)
        bucket[key] = int(total)

    # Every known class appears, even at zero, so a class missing from the
    # migration is visible rather than silently absent.
    for name in registry.all_class_names(db):
        counts.setdefault(name, {"train": 0, "evaluation": 0})

    classes = [
        ClassCount(car_model=name, train=v["train"], evaluation=v["evaluation"])
        for name, v in sorted(counts.items())
    ]
    train_total = sum(c.train for c in classes)
    eval_total = sum(c.evaluation for c in classes)

    return DatasetClassesResponse(
        classes=classes,
        totals=ClassTotals(
            train=train_total, evaluation=eval_total, all=train_total + eval_total
        ),
    )


@router.get("/dataset/images", response_model=DatasetImagesResponse)
def dataset_images(
    car_model: str = Query(..., description="Car model name to filter by"),
    split: Literal["train", "evaluation"] | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> DatasetImagesResponse:
    target = registry.car_model_by_name(db, car_model)
    if target is None:
        raise errors.not_found(f"Car model '{car_model}'")

    scopes = [ImageScope(split)] if split else list(DATASET_SCOPES)

    base = select(Image).where(Image.car_model_id == target.id, Image.scope.in_(scopes))
    total = int(
        db.execute(
            select(func.count(Image.id)).where(
                Image.car_model_id == target.id, Image.scope.in_(scopes)
            )
        ).scalar_one()
    )

    rows = db.execute(
        base.order_by(Image.id).offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()

    items = [
        DatasetImageItem(
            image_id=img.id,
            thumbnail_url=f"/api/v1/images/{img.id}/thumbnail",
            car_model=car_model,
            split=img.scope.value,
        )
        for img in rows
    ]
    return DatasetImagesResponse(items=items, page=page, page_size=page_size, total=total)
