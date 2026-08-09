"""MinIO object storage.

CONSTITUTION PRINCIPLE II: this is the single source of truth for image bytes.
CONSTITUTION PRINCIPLE I: the browser never talks to MinIO. Bytes are streamed
back through the API, which is why this module exposes get_object rather than a
presigned-URL helper. See research.md Decision 2.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from minio import Minio
from minio.error import S3Error

from ..core.config import get_settings
from ..core.logging import get_logger, log_failure

logger = get_logger("storage")


class StorageUnavailable(RuntimeError):
    """MinIO could not be reached."""


class ObjectMissing(LookupError):
    """The object key does not exist in the bucket."""


@dataclass(frozen=True)
class StoredObject:
    bucket: str
    object_key: str
    size_bytes: int


_client: Minio | None = None


def get_client() -> Minio:
    global _client
    if _client is None:
        s = get_settings()
        _client = Minio(
            s.minio_endpoint,
            access_key=s.minio_access_key,
            secret_key=s.minio_secret_key,
            secure=s.minio_secure,
        )
    return _client


def ensure_bucket() -> str:
    """Create the bucket if absent. Returns the bucket name."""
    s = get_settings()
    try:
        client = get_client()
        if not client.bucket_exists(s.minio_bucket):
            client.make_bucket(s.minio_bucket)
            logger.info("created bucket %s", s.minio_bucket)
        return s.minio_bucket
    except S3Error as exc:
        log_failure(
            logger,
            operation="ensure_bucket",
            failure_category="storage_unavailable",
            detail=str(exc),
        )
        raise StorageUnavailable(str(exc)) from exc
    except Exception as exc:
        log_failure(
            logger,
            operation="ensure_bucket",
            failure_category="storage_unavailable",
            detail=str(exc),
        )
        raise StorageUnavailable(str(exc)) from exc


def storage_is_reachable() -> bool:
    try:
        get_client().bucket_exists(get_settings().minio_bucket)
        return True
    except Exception:
        return False


# ------------------------------------------------------------- key layout
def dataset_key(split: str, car_model: str, filename: str) -> str:
    """Deterministic key so migration can test destination existence to resume."""
    safe = car_model.replace(" ", "_")
    return f"dataset/{split}/{safe}/{filename}"


def upload_key(sha256: str, extension: str) -> str:
    """Content-addressed: identical bytes always map to the same key."""
    return f"uploads/{sha256[:2]}/{sha256}{extension}"


def thumbnail_key_for(object_key: str) -> str:
    return f"thumbnails/{object_key}.jpg"


# ------------------------------------------------------------- operations
def put_object(object_key: str, data: bytes, content_type: str) -> StoredObject:
    s = get_settings()
    try:
        get_client().put_object(
            s.minio_bucket,
            object_key,
            io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
        return StoredObject(bucket=s.minio_bucket, object_key=object_key, size_bytes=len(data))
    except Exception as exc:
        log_failure(
            logger,
            operation="put_object",
            failure_category="storage_unavailable",
            detail=f"{object_key}: {exc}",
        )
        raise StorageUnavailable(str(exc)) from exc


def object_exists(object_key: str) -> bool:
    s = get_settings()
    try:
        get_client().stat_object(s.minio_bucket, object_key)
        return True
    except S3Error as exc:
        if exc.code in ("NoSuchKey", "NoSuchObject", "NotFound"):
            return False
        raise StorageUnavailable(str(exc)) from exc
    except Exception as exc:
        raise StorageUnavailable(str(exc)) from exc


def get_object(object_key: str) -> bytes:
    """Fetch bytes. Raises ObjectMissing (-> 404) or StorageUnavailable (-> 503).

    Distinguishing the two matters: a missing object is a per-item placeholder in
    the UI (FR-018), while unreachable storage is a service-level failure.
    """
    s = get_settings()
    response = None
    try:
        response = get_client().get_object(s.minio_bucket, object_key)
        return response.read()
    except S3Error as exc:
        if exc.code in ("NoSuchKey", "NoSuchObject", "NotFound"):
            raise ObjectMissing(object_key) from exc
        log_failure(
            logger,
            operation="get_object",
            failure_category="storage_unavailable",
            detail=f"{object_key}: {exc}",
        )
        raise StorageUnavailable(str(exc)) from exc
    except ObjectMissing:
        raise
    except Exception as exc:
        log_failure(
            logger,
            operation="get_object",
            failure_category="storage_unavailable",
            detail=f"{object_key}: {exc}",
        )
        raise StorageUnavailable(str(exc)) from exc
    finally:
        if response is not None:
            response.close()
            response.release_conn()


def delete_object(object_key: str) -> None:
    """Best-effort delete.

    Retention commits the database delete first, so a failure here leaves an
    orphaned object -- reclaimable waste -- rather than a row pointing at nothing.
    See research.md Decision 8.
    """
    s = get_settings()
    try:
        get_client().remove_object(s.minio_bucket, object_key)
    except Exception as exc:
        log_failure(
            logger,
            operation="delete_object",
            failure_category="storage_orphan",
            detail=f"{object_key} left orphaned: {exc}",
        )
