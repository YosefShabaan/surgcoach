"""One pinned evaluation transform for the cache and the replay (K03).

The settings match ``get_default_transforms("val")`` and the cache extractor: RGB,
resize to a square without keeping the aspect ratio, bilinear with antialiasing,
scale to 0..1, then fixed ImageNet statistics. They are never fitted on project data.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import io
import json

import numpy as np
from PIL import Image


@dataclass(frozen=True)
class PreprocessSpec:
    size: int = 256
    aspect: str = "stretch"
    interpolation: str = "bilinear_antialias"
    color: str = "RGB"
    mean: tuple[float, float, float] = (0.485, 0.456, 0.406)
    std: tuple[float, float, float] = (0.229, 0.224, 0.225)
    layout: str = "CHW"

    def digest(self) -> str:
        """Store this with every cache and checkpoint. A different digest means no parity."""
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()


def resize_rgb(rgb: np.ndarray, spec: PreprocessSpec = PreprocessSpec()) -> np.ndarray:
    if not isinstance(rgb, np.ndarray) or rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError("Expected an HxWx3 uint8 RGB array")
    if spec.aspect != "stretch" or spec.interpolation != "bilinear_antialias" or spec.color != "RGB" or spec.layout != "CHW":
        raise ValueError("Unsupported preprocessing setting")
    if rgb.shape[:2] == (spec.size, spec.size):
        return rgb.copy()
    return np.asarray(Image.fromarray(rgb).resize((spec.size, spec.size), Image.Resampling.BILINEAR))


def to_tensor_array(rgb: np.ndarray, spec: PreprocessSpec = PreprocessSpec()) -> np.ndarray:
    """Return float32 CHW. The input may be a source frame or a cached frame."""
    small = resize_rgb(rgb, spec).astype(np.float32) / 255.0
    mean = np.asarray(spec.mean, dtype=np.float32)
    std = np.asarray(spec.std, dtype=np.float32)
    return ((small - mean) / std).transpose(2, 0, 1)


def jpeg_round_trip(rgb: np.ndarray, quality: int = 95) -> np.ndarray:
    """Encode and decode as the cache extractor does."""
    stream = io.BytesIO()
    Image.fromarray(rgb).save(stream, format="JPEG", quality=quality)
    stream.seek(0)
    with Image.open(stream) as image:
        return np.asarray(image.convert("RGB"))


def compare_rgb(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    if a.shape != b.shape or a.dtype != np.uint8 or b.dtype != np.uint8:
        raise ValueError("Expected two uint8 images of the same shape")
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
    return {"max": int(diff.max()), "mean": float(diff.mean()), "p99": float(np.percentile(diff, 99))}
