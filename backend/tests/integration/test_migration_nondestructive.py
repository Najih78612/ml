"""The migration must never touch its source (FR-010).

"Shift the train/test folders to MinIO" was deliberately implemented as
copy-then-verify. A migration that deleted as it went, then failed partway,
would destroy 4,164 irreplaceable files. Removing the local folders stays a
separate, explicit decision taken only after verification passes.
"""

from __future__ import annotations

import pytest

from src.core.config import get_settings

EXPECTED_TRAIN = 3352
EXPECTED_TEST = 812


def _count_files(root) -> int:
    if not root.exists():
        return 0
    return sum(1 for p in root.rglob("*") if p.is_file())


@pytest.mark.integration
def test_source_directories_still_exist():
    settings = get_settings()
    assert settings.train_absolute_dir.exists(), "train/ was removed by the migration"
    assert settings.test_absolute_dir.exists(), "test/ was removed by the migration"


@pytest.mark.integration
def test_source_file_counts_are_unchanged():
    settings = get_settings()

    train = _count_files(settings.train_absolute_dir)
    test = _count_files(settings.test_absolute_dir)

    assert train == EXPECTED_TRAIN, f"train/ holds {train} files, expected {EXPECTED_TRAIN}"
    assert test == EXPECTED_TEST, f"test/ holds {test} files, expected {EXPECTED_TEST}"


@pytest.mark.integration
def test_source_class_folders_are_intact():
    settings = get_settings()
    expected = {
        "Audi",
        "Hyundai Creta",
        "Mahindra Scorpio",
        "Rolls Royce",
        "Swift",
        "Tata Safari",
        "Toyota Innova",
    }

    for root in (settings.train_absolute_dir, settings.test_absolute_dir):
        found = {p.name for p in root.iterdir() if p.is_dir()}
        assert found == expected, f"{root.name}/ class folders changed: {found}"


@pytest.mark.integration
def test_migration_script_contains_no_delete_of_sources():
    """Static guard: the script must not call unlink/rmtree on the dataset."""
    from src.core.config import REPO_ROOT

    source = (REPO_ROOT / "scripts" / "migrate_dataset.py").read_text(encoding="utf-8")

    for forbidden in ("shutil.rmtree", ".unlink(", "os.remove", "os.rmdir"):
        assert forbidden not in source, (
            f"migrate_dataset.py contains {forbidden!r}; FR-010 forbids the "
            "migration from deleting or modifying its source"
        )
