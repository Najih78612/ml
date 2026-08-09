"""Model loading and prediction.

CONSTITUTION PRINCIPLE III governs this module:

1. ``core.config`` is imported first, which disables cuDNN before torch is used
   for anything. Do not reorder these imports.
2. Class names are read from the ``*_info.json`` sidecar and nowhere else. The
   model emits an output index; the name for that index comes from the sidecar's
   array order. Reading it from a directory listing does not raise -- it silently
   mislabels every prediction.
3. The model is loaded ONCE. Repeated loads multiply CUDA contexts on a 6 GB card,
   a condition already shown to produce misleading, non-deterministic failures.
"""

from __future__ import annotations

# Must precede any other torch-touching import: sets cudnn.enabled = False.
from ..core.config import get_settings  # isort: skip

import io
import json
from dataclasses import dataclass
from pathlib import Path

import torch
import torch.nn as nn
from PIL import Image as PILImage
from PIL import ImageOps
from torchvision import models, transforms

from ..core.logging import get_logger, log_failure

logger = get_logger("inference")


class ModelNotLoaded(RuntimeError):
    pass


class InferenceFailed(RuntimeError):
    """Inference raised. Recorded as a failed attempt rather than a 500 (FR-023)."""


@dataclass(frozen=True)
class Prediction:
    car_model: str
    confidence: float
    ranked: list[tuple[str, float]]


class InferenceEngine:
    def __init__(self) -> None:
        self.model: nn.Module | None = None
        self.classes: list[str] = []
        self.input_size: tuple[int, int] = (224, 224)
        self.identifier: str | None = None
        self.validation_accuracy: float | None = None
        self._transform: transforms.Compose | None = None
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    # ------------------------------------------------------------ loading
    def load(self) -> None:
        s = get_settings()
        model_path = s.model_absolute_path
        info_path = s.model_info_path

        if not model_path.exists():
            raise ModelNotLoaded(f"Model artifact not found: {model_path}")
        if not info_path.exists():
            raise ModelNotLoaded(
                f"Sidecar not found: {info_path}. Class order must come from the "
                "sidecar -- the output-index-to-name mapping is positional."
            )

        info = json.loads(info_path.read_text(encoding="utf-8"))
        classes = info.get("classes")
        if not classes:
            raise ModelNotLoaded(f"Sidecar {info_path} has no 'classes' array.")

        self.classes = list(classes)
        size = info.get("input_size") or [224, 224]
        self.input_size = (int(size[0]), int(size[1]))

        self.model = self._build(s.model_architecture, len(self.classes))
        state = torch.load(model_path, map_location=self.device)
        self.model.load_state_dict(state)
        self.model.to(self.device)
        self.model.eval()

        self._transform = transforms.Compose(
            [
                transforms.Resize(self.input_size),
                transforms.ToTensor(),
                transforms.Normalize(
                    mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]
                ),
            ]
        )

        self.identifier = f"{Path(model_path).name}@{len(self.classes)}c"
        logger.info(
            "model loaded: %s on %s, %d classes, cudnn_enabled=%s",
            self.identifier,
            self.device,
            len(self.classes),
            torch.backends.cudnn.enabled,
        )

    @staticmethod
    def _build(architecture: str, num_classes: int) -> nn.Module:
        """Rebuild the architecture that produced the artifact.

        Mirrors gurulearn's _build_vgg16 head exactly; a different head shape
        makes load_state_dict fail rather than silently mispredict.
        """
        arch = (architecture or "vgg16").lower()
        if arch == "vgg16":
            model = models.vgg16(weights=None)
            model.classifier = nn.Sequential(
                nn.Linear(512 * 7 * 7, 4096),
                nn.ReLU(),
                nn.Dropout(0.5),
                nn.Linear(4096, 1024),
                nn.ReLU(),
                nn.Dropout(0.5),
                nn.Linear(1024, num_classes),
            )
            return model
        if arch == "resnet50":
            model = models.resnet50(weights=None)
            model.fc = nn.Linear(model.fc.in_features, num_classes)
            return model
        raise ModelNotLoaded(f"Unsupported architecture: {architecture}")

    # --------------------------------------------------------- prediction
    @property
    def is_loaded(self) -> bool:
        return self.model is not None

    def predict(self, data: bytes, top_k: int | None = None) -> Prediction:
        if self.model is None or self._transform is None:
            raise ModelNotLoaded("Model is not loaded.")

        if top_k is None:
            top_k = get_settings().top_k

        try:
            img = PILImage.open(io.BytesIO(data))
            img = ImageOps.exif_transpose(img).convert("RGB")
            tensor = self._transform(img).unsqueeze(0).to(self.device)

            with torch.no_grad():
                logits = self.model(tensor)
                probs = torch.nn.functional.softmax(logits, dim=1)[0]

            k = min(top_k, len(self.classes))
            top_probs, top_idx = torch.topk(probs, k)

            ranked = [
                # Positional mapping: index -> self.classes[index], from the sidecar.
                (self.classes[int(i)], float(p))
                for p, i in zip(top_probs.cpu().numpy(), top_idx.cpu().numpy(), strict=True)
            ]
            return Prediction(car_model=ranked[0][0], confidence=ranked[0][1], ranked=ranked)

        except Exception as exc:
            category = "cuda_error" if "CUDA" in str(exc) or "cuDNN" in str(exc) else "inference_error"
            log_failure(
                logger,
                operation="classify",
                failure_category=category,
                detail=str(exc),
                exc_info=True,
            )
            raise InferenceFailed(category) from exc


_engine: InferenceEngine | None = None


def get_engine() -> InferenceEngine:
    global _engine
    if _engine is None:
        _engine = InferenceEngine()
    return _engine
