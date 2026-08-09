"""One-time, resumable migration of train/ and test/ into MinIO.

    python scripts/migrate_dataset.py [--dry-run]

Guarantees, each mapped to a requirement:

* FR-007  every dataset image reaches object storage with its class label and
          split preserved.
* FR-008  the destination is verified and every failure is reported explicitly,
          never skipped silently.
* FR-009  re-runnable and resumable -- existence in the destination is the
          source of truth for "already done", so an interrupted run needs no
          progress file that could itself go stale.
* FR-010  THE SOURCE DIRECTORIES ARE NEVER DELETED OR MODIFIED. This script only
          reads from train/ and test/. Removing them is a separate, deliberate
          decision to be taken after verification passes.
* FR-027  migrated images are dataset scope, never upload scope, so the
          200-upload retention cap can never select them.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from src.core.config import get_settings  # noqa: E402
from src.core.database import session_scope  # noqa: E402
from src.models.orm import CarModel, Image, ImageScope  # noqa: E402
from src.services import dedup, registry, storage, thumbnails  # noqa: E402

ACCEPTED_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}

CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".bmp": "image/bmp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}


def discover(root: Path, scope: ImageScope) -> list[tuple[Path, str, ImageScope]]:
    """Yield (path, class_name, scope) for every image under root/<class>/."""
    found: list[tuple[Path, str, ImageScope]] = []
    if not root.exists():
        return found
    for class_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        for file in sorted(class_dir.iterdir()):
            if file.is_file() and file.suffix.lower() in ACCEPTED_SUFFIXES:
                found.append((file, class_dir.name, scope))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run", action="store_true", help="report what would happen, transfer nothing"
    )
    args = parser.parse_args()

    settings = get_settings()
    train_root = settings.train_absolute_dir
    test_root = settings.test_absolute_dir

    print(f"Source (read-only): {train_root}")
    print(f"Source (read-only): {test_root}")

    entries = discover(train_root, ImageScope.TRAIN) + discover(test_root, ImageScope.EVALUATION)
    if not entries:
        print("ERROR: no images found. Check TRAIN_DIR and TEST_DIR in .env.")
        return 1

    print(f"Discovered {len(entries)} source images.\n")

    if args.dry_run:
        per_class: dict[tuple[str, str], int] = defaultdict(int)
        for _, cls, scope in entries:
            per_class[(cls, scope.value)] += 1
        for (cls, scope), n in sorted(per_class.items()):
            print(f"  {cls:<20} {scope:<12} {n}")
        print("\nDry run: nothing transferred.")
        return 0

    bucket = storage.ensure_bucket()
    print(f"Destination bucket: {bucket}\n")

    transferred = 0
    skipped = 0
    failures: list[tuple[str, str]] = []
    per_class_counts: dict[tuple[str, str], int] = defaultdict(int)

    with session_scope() as db:
        # Race-tolerant: the API's startup registry sync may be creating the same
        # labels concurrently.
        car_models: dict[str, CarModel] = {}
        for _, class_name, _ in entries:
            if class_name not in car_models:
                car_models[class_name] = registry.get_or_create_car_model(db, class_name)

        for index, (path, class_name, scope) in enumerate(entries, start=1):
            key = storage.dataset_key(scope.value, class_name, path.name)
            per_class_counts[(class_name, scope.value)] += 1

            try:
                already_in_db = (
                    db.query(Image).filter(Image.object_key == key).one_or_none()
                )
                # Resumability: the destination itself says what is done.
                if already_in_db is not None and storage.object_exists(key):
                    skipped += 1
                    continue

                data = path.read_bytes()  # READ ONLY -- source is never modified
                checksum = dedup.compute_checksum(data)
                content_type = CONTENT_TYPES.get(path.suffix.lower(), "image/jpeg")

                try:
                    width, height = thumbnails.dimensions(data)
                except Exception as exc:
                    failures.append((str(path), f"undecodable: {exc}"))
                    continue

                thumb_key = storage.thumbnail_key_for(key)
                storage.put_object(key, data, content_type)
                storage.put_object(thumb_key, thumbnails.make_thumbnail(data), "image/jpeg")

                if already_in_db is None:
                    db.add(
                        Image(
                            bucket=bucket,
                            object_key=key,
                            thumbnail_key=thumb_key,
                            scope=scope,  # never ImageScope.UPLOAD -- see FR-027
                            car_model_id=car_models[class_name].id,
                            original_filename=path.name,
                            content_type=content_type,
                            width=width,
                            height=height,
                            size_bytes=len(data),
                            content_sha256=checksum,
                        )
                    )
                    db.flush()

                transferred += 1

            except Exception as exc:  # noqa: BLE001 - every failure is reported
                failures.append((str(path), str(exc)))

            if index % 250 == 0:
                db.commit()
                print(f"  ... {index}/{len(entries)} processed")

    # ------------------------------------------------------------- report
    print("\n" + "=" * 62)
    print("MIGRATION REPORT")
    print("=" * 62)
    for (cls, scope), n in sorted(per_class_counts.items()):
        print(f"  {cls:<20} {scope:<12} {n}")

    train_total = sum(n for (_, s), n in per_class_counts.items() if s == "train")
    eval_total = sum(n for (_, s), n in per_class_counts.items() if s == "evaluation")
    print("-" * 62)
    print(f"  training   : {train_total}")
    print(f"  evaluation : {eval_total}")
    print(f"  total      : {train_total + eval_total}")
    print(f"  transferred: {transferred}")
    print(f"  already present (skipped): {skipped}")

    # FR-008: failures are listed explicitly, never summarised away.
    if failures:
        print(f"\n  FAILURES: {len(failures)}")
        for path, reason in failures:
            print(f"    - {path}: {reason}")
        print("\nMigration INCOMPLETE. Re-run to retry only the failures.")
        return 1

    print("\n  FAILURES: none")
    if transferred == 0 and skipped:
        print("\nDataset already complete; zero duplicates transferred.")
    print("\nSource directories were NOT modified. Verify counts before removing them:")
    print(f"  (Get-ChildItem '{train_root}' -Recurse -File).Count")
    print(f"  (Get-ChildItem '{test_root}' -Recurse -File).Count")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
