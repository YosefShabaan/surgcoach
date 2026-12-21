"""Map-style dataset contract for SurgCoach V1 (Two Structures, Release v1.0).

Features:
- Strict surgery-level split validation (zero leakage across train/val/test).
- Supports both single-frame (window_sec=1) and causal past-only temporal windows
  (window_sec>1: [t-(W-1) .. t], strictly zero future leakage).
- Built-in domain-safe surgical transforms (NO RandomHorizontalFlip).
- Built-in inverse-frequency class weights for imbalanced 0/1/2 training.
- Optional `include_background` filter for pure CVS-segment validation vs full-video evaluation.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd
from PIL import Image

REQUIRED_COLUMNS = (
    "video_id",
    "frame_idx",
    "timestamp_sec",
    "split",
    "label",
    "source_type",
    "img_relpath",
)
VALID_LABELS = {0, 1, 2}
VALID_SPLITS = {"train", "val", "test"}

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def validate_manifest_df(df: pd.DataFrame) -> None:
    """Validate manifest schema, label values, and surgery-level split disjointness."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Manifest missing required columns: {missing}")

    if df[list(REQUIRED_COLUMNS)].isna().any().any():
        raise ValueError("Manifest contains NaN values in required columns.")

    bad_labels = set(df["label"].unique()) - VALID_LABELS
    if bad_labels:
        raise ValueError(f"Invalid labels found: {bad_labels}. Expected subset of {VALID_LABELS}.")

    bad_splits = set(df["split"].unique()) - VALID_SPLITS
    if bad_splits:
        raise ValueError(f"Invalid splits found: {bad_splits}.")

    split_videos = {
        s: set(df.loc[df["split"] == s, "video_id"].unique())
        for s in VALID_SPLITS
    }
    for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
        overlap = split_videos[a] & split_videos[b]
        if overlap:
            raise ValueError(f"Surgery leakage between {a} and {b}: {sorted(overlap)}")


def get_default_transforms(split: str = "train", image_size: int = 256) -> Any:
    """Domain-safe torchvision transforms for laparoscopic cholecystectomy.

    Intentionally omits RandomHorizontalFlip to preserve left/right surgical anatomy.
    """
    from torchvision import transforms as T

    if split == "train":
        return T.Compose(
            [
                T.RandomResizedCrop(image_size, scale=(0.85, 1.0), ratio=(0.9, 1.1)),
                T.RandomRotation(degrees=10),
                T.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.15, hue=0.02),
                T.ToTensor(),
                T.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
            ]
        )
    return T.Compose(
        [
            T.Resize((image_size, image_size)),
            T.ToTensor(),
            T.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )


class TwoStructuresDataset:
    """Map-style dataset reading pre-extracted 1 FPS frames for Two Structures (0/1/2)."""

    def __init__(
        self,
        manifest_csv: str | Path,
        cache_root: str | Path,
        split: str,
        transform: Callable[[Image.Image], Any] | None = None,
        include_background: bool = True,
        window_sec: int = 1,
        return_torch: bool = True,
    ) -> None:
        if split not in VALID_SPLITS:
            raise ValueError(f"Unknown split {split!r}; expected one of {VALID_SPLITS}")
        if window_sec < 1:
            raise ValueError(f"window_sec must be >= 1, got {window_sec}")

        df = pd.read_csv(manifest_csv)
        validate_manifest_df(df)

        sub = df.loc[df["split"] == split].copy()
        if not include_background:
            sub = sub.loc[~sub["source_type"].astype(str).str.startswith("background")].copy()

        self.df = sub.reset_index(drop=True)
        self.cache_root = Path(cache_root)
        self.split = split
        self.transform = transform
        self.include_background = include_background
        self.window_sec = window_sec
        self.return_torch = return_torch

    def __len__(self) -> int:
        return len(self.df)

    def get_class_weights(self) -> list[float]:
        """Inverse-frequency weights for classes [0, 1, 2], normalized to mean 1.0."""
        counts = [int((self.df["label"] == c).sum()) for c in (0, 1, 2)]
        total = sum(counts)
        if total == 0:
            return [1.0, 1.0, 1.0]
        raw = [total / (3.0 * max(c, 1)) for c in counts]
        mean_w = sum(raw) / 3.0
        return [round(w / mean_w, 4) for w in raw]

    def _load_frame(self, video_id: str, sec: int, fallback_path: Path) -> Any:
        # Strictly causal: clamp negative timestamps to 0 and never look into the future
        sec_clamped = max(0, sec)
        candidate = self.cache_root / video_id / f"{sec_clamped:06d}.jpg"
        path = candidate if candidate.exists() else fallback_path
        with Image.open(path) as im:
            img = im.convert("RGB")

        if self.transform is not None:
            return self.transform(img)
        arr = np.asarray(img, dtype=np.float32) / 255.0
        arr = np.transpose(arr, (2, 0, 1))
        if self.return_torch:
            import torch
            return torch.from_numpy(arr)
        return arr

    def __getitem__(self, idx: int) -> dict[str, Any]:
        row = self.df.iloc[idx]
        video_id = str(row["video_id"])
        t_sec = int(row["timestamp_sec"])
        fallback_path = self.cache_root / str(row["img_relpath"])

        if self.window_sec == 1:
            image_out = self._load_frame(video_id, t_sec, fallback_path)
        else:
            # Causal window: [t-(W-1), ..., t-1, t] — zero future frames
            frames = [
                self._load_frame(video_id, t_sec - offset, fallback_path)
                for offset in range(self.window_sec - 1, -1, -1)
            ]
            if self.return_torch:
                import torch
                image_out = torch.stack(frames, dim=0)  # [W, 3, H, W]
            else:
                image_out = np.stack(frames, axis=0)    # [W, 3, H, W]

        label_val = int(row["label"])
        if self.return_torch:
            import torch
            label_out: Any = torch.tensor(label_val, dtype=torch.long)
        else:
            label_out = label_val

        return {
            "image": image_out,
            "label": label_out,
            "video_id": video_id,
            "timestamp_sec": t_sec,
            "source_type": str(row["source_type"]),
        }
