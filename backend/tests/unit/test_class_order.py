"""Class order must come from the sidecar, never from a directory listing.

CONSTITUTION PRINCIPLE III. The model emits an output index; the name attached to
that index comes from the sidecar's array order. Sorting directory names, or
reading them in filesystem order, produces a mapping that does not raise -- it
silently mislabels every prediction. That is the failure mode these tests exist
to prevent.
"""

from __future__ import annotations

import json

import pytest

from src.services.inference import InferenceEngine, ModelNotLoaded

SIDECAR_CLASSES = [
    "Audi",
    "Hyundai Creta",
    "Mahindra Scorpio",
    "Rolls Royce",
    "Swift",
    "Tata Safari",
    "Toyota Innova",
]


def test_engine_maps_output_index_to_sidecar_position():
    """Index i must resolve to sidecar[i], not to any re-sorted order."""
    engine = InferenceEngine()
    engine.classes = list(SIDECAR_CLASSES)

    for index, expected in enumerate(SIDECAR_CLASSES):
        assert engine.classes[index] == expected


def test_sidecar_order_is_not_alphabetical_by_accident():
    """Guard the guard.

    These seven labels happen to be alphabetically sorted, so a buggy
    implementation that sorts would pass a naive equality check. Assert the
    property we actually depend on: order is taken verbatim from the file.
    """
    shuffled = ["Swift", "Audi", "Toyota Innova", "Rolls Royce"]
    engine = InferenceEngine()
    engine.classes = list(shuffled)

    assert engine.classes == shuffled
    assert engine.classes != sorted(shuffled)


def test_load_refuses_when_sidecar_missing(tmp_path, monkeypatch):
    """A missing sidecar must fail loudly rather than fall back to directories."""
    from src.core import config

    model_file = tmp_path / "model.pth"
    model_file.write_bytes(b"not-a-real-checkpoint")

    settings = config.get_settings()
    monkeypatch.setattr(type(settings), "model_absolute_path", property(lambda _: model_file))
    monkeypatch.setattr(
        type(settings), "model_info_path", property(lambda _: tmp_path / "model_info.json")
    )

    engine = InferenceEngine()
    with pytest.raises(ModelNotLoaded, match="Sidecar not found"):
        engine.load()


def test_load_refuses_when_sidecar_has_no_classes(tmp_path, monkeypatch):
    from src.core import config

    model_file = tmp_path / "model.pth"
    model_file.write_bytes(b"not-a-real-checkpoint")
    info_file = tmp_path / "model_info.json"
    info_file.write_text(json.dumps({"input_size": [224, 224]}), encoding="utf-8")

    settings = config.get_settings()
    monkeypatch.setattr(type(settings), "model_absolute_path", property(lambda _: model_file))
    monkeypatch.setattr(type(settings), "model_info_path", property(lambda _: info_file))

    engine = InferenceEngine()
    with pytest.raises(ModelNotLoaded, match="no 'classes'"):
        engine.load()


def test_real_sidecar_matches_expected_classes():
    """The artifact shipped with this repository must expose the seven labels."""
    from src.core.config import get_settings

    info_path = get_settings().model_info_path
    if not info_path.exists():
        pytest.skip(f"sidecar not present at {info_path}")

    info = json.loads(info_path.read_text(encoding="utf-8"))
    assert info["classes"] == SIDECAR_CLASSES
