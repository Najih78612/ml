"""Application configuration.

CONSTITUTION PRINCIPLE III (NON-NEGOTIABLE)
===========================================
This module disables cuDNN's convolution kernels the moment it is imported, and it
is imported before any other module in this package touches ``torch`` or
``gurulearn``.

This is not a performance tweak. On this GPU/driver/cuDNN combination, leaving
cuDNN enabled produces intermittent, non-deterministic CUDA faults in the
convolution path -- three distinct failure signatures were observed on identical
code before the cause was isolated:

    RuntimeError: CUDA error: an illegal memory access was encountered
    RuntimeError: CUDA error: misaligned address
    RuntimeError: cuDNN error: CUDNN_STATUS_EXECUTION_FAILED

Disabling cuDNN falls back to PyTorch's native convolution kernels. Still on the
GPU, measurably slower per step than a *working* cuDNN would be, but stable across
repeated full training and inference runs.

Do not move, reorder, or remove the block below.
"""

from __future__ import annotations

import torch

# ---------------------------------------------------------------------------
# Must execute at import time, before any model is constructed or loaded.
# ---------------------------------------------------------------------------
torch.backends.cudnn.enabled = False

from functools import lru_cache  # noqa: E402
from pathlib import Path  # noqa: E402

from pydantic_settings import BaseSettings, SettingsConfigDict  # noqa: E402

# Repository root: backend/src/core/config.py -> up four levels.
REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Every value is read from the environment or a git-ignored .env file.

    Constitution Principle V: no credential is ever hardcoded here. The tracked
    template listing each variable lives in infra/.env.example.
    """

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # 'model_' is a protected namespace in pydantic v2; our MODEL_PATH and
        # MODEL_ARCHITECTURE settings are legitimate and must not warn.
        protected_namespaces=(),
    )

    # -- MySQL ------------------------------------------------------------
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_db: str = "img_classifier"

    # -- MinIO ------------------------------------------------------------
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "img-classifier"
    minio_secure: bool = False

    # -- Model ------------------------------------------------------------
    model_path: str = "model.pth"
    model_architecture: str = "vgg16"

    # -- Behaviour --------------------------------------------------------
    uncertainty_threshold: float = 0.70
    max_upload_bytes: int = 10 * 1024 * 1024
    upload_retention_limit: int = 200
    diagnostic_retention_limit: int = 200
    top_k: int = 3
    thumbnail_max_edge: int = 256

    # -- Dataset ----------------------------------------------------------
    train_dir: str = "train"
    test_dir: str = "test"

    # -- Derived ----------------------------------------------------------
    @property
    def database_url(self) -> str:
        from urllib.parse import quote_plus

        pwd = quote_plus(self.mysql_password)
        user = quote_plus(self.mysql_user)
        return (
            f"mysql+pymysql://{user}:{pwd}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}?charset=utf8mb4"
        )

    @property
    def model_absolute_path(self) -> Path:
        p = Path(self.model_path)
        return p if p.is_absolute() else REPO_ROOT / p

    @property
    def model_info_path(self) -> Path:
        """Sidecar holding the class order and input size.

        Constitution Principle III: class names come from here and nowhere else.
        The model's output-index-to-class-name mapping is positional, so reading
        it from a directory listing silently mislabels every prediction instead
        of failing loudly.
        """
        model = self.model_absolute_path
        return model.with_name(f"{model.stem}_info.json")

    @property
    def train_absolute_dir(self) -> Path:
        p = Path(self.train_dir)
        return p if p.is_absolute() else REPO_ROOT / p

    @property
    def test_absolute_dir(self) -> Path:
        p = Path(self.test_dir)
        return p if p.is_absolute() else REPO_ROOT / p


@lru_cache
def get_settings() -> Settings:
    return Settings()


def cudnn_is_disabled() -> bool:
    """Report the live cuDNN state.

    Surfaced through /api/v1/health so a regression of Principle III is
    observable rather than silent.
    """
    return not torch.backends.cudnn.enabled


ACCEPTED_CONTENT_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/bmp": ".bmp",
    "image/tiff": ".tiff",
}
