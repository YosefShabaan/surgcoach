"""Map-style dataset contract for SurgCoach V1 (Two Structures)."""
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


class TwoStructuresDataset:
    """Map-style dataset reading pre-extracted 1 FPS frames for Two Structures (0/1/2)."""

    def __init__(
        self,
        manifest_csv: str | Path,
        cache_root: str | Path,
        split: str,
        transform: Callable[[Image.Image], Any] | None = None,
        return_torch: bool = True,
    ) -> None:
        if split not in VALID_SPLITS:
            raise ValueError(f"Unknown split {split!r}; expected one of {VALID_SPLITS}")

        df = pd.read_csv(manifest_csv)
        validate_manifest_df(df)

        self.df = df.loc[df["split"] == split].reset_index(drop=True)
        self.cache_root = Path(cache_root)
        self.split = split
        self.transform = transform
        self.return_torch = return_torch

    def __len__(self) -> int:
        return len(self.df)

    def __getitem__(self, idx: int) -> dict[str, Any]:
        row = self.df.iloc[idx]
        img_path = self.cache_root / str(row["img_relpath"])
        with Image.open(img_path) as im:
            img = im.convert("RGB")

        if self.transform is not None:
            image_out = self.transform(img)
        else:
            arr = np.asarray(img, dtype=np.float32) / 255.0
            arr = np.transpose(arr, (2, 0, 1))
            if self.return_torch:
                import torch
                image_out = torch.from_numpy(arr)
            else:
                image_out = arr

        label_val = int(row["label"])
        if self.return_torch:
            import torch
            label_out: Any = torch.tensor(label_val, dtype=torch.long)
        else:
            label_out = label_val

        return {
            "image": image_out,
            "label": label_out,
            "video_id": str(row["video_id"]),
            "timestamp_sec": int(row["timestamp_sec"]),
            "source_type": str(row["source_type"]),
        }
