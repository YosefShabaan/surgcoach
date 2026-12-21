"""Unit tests enforcing SurgCoach Data Release v1.0 contract."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image

from surgcoach.data.two_structures import TwoStructuresDataset, validate_manifest_df


def _make_sample_df(leak: bool = False) -> pd.DataFrame:
    rows = [
        {"video_id": "video01", "frame_idx": 25, "timestamp_sec": 1, "split": "train", "label": 0, "source_type": "explicit_zero", "img_relpath": "video01/000001.jpg"},
        {"video_id": "video02", "frame_idx": 50, "timestamp_sec": 2, "split": "val", "label": 1, "source_type": "explicit_cvs", "img_relpath": "video02/000002.jpg"},
        {"video_id": "video01" if leak else "video03", "frame_idx": 75, "timestamp_sec": 3, "split": "test", "label": 2, "source_type": "explicit_cvs", "img_relpath": "video03/000003.jpg"},
    ]
    return pd.DataFrame(rows)


def test_validate_manifest_passes_clean() -> None:
    validate_manifest_df(_make_sample_df(leak=False))


def test_validate_manifest_catches_leakage() -> None:
    with pytest.raises(ValueError, match="Surgery leakage"):
        validate_manifest_df(_make_sample_df(leak=True))


def test_validate_manifest_catches_invalid_label() -> None:
    df = _make_sample_df(leak=False)
    df.loc[0, "label"] = 3
    with pytest.raises(ValueError, match="Invalid labels"):
        validate_manifest_df(df)


def test_dataset_reads_cached_frame(tmp_path: Path) -> None:
    df = _make_sample_df(leak=False)
    manifest = tmp_path / "manifest.csv"
    df.to_csv(manifest, index=False)

    cache_root = tmp_path / "cache"
    img_path = cache_root / "video01" / "000001.jpg"
    img_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.zeros((256, 256, 3), dtype=np.uint8)).save(img_path)

    ds = TwoStructuresDataset(manifest, cache_root, split="train", return_torch=False)
    assert len(ds) == 1
    sample = ds[0]
    assert set(sample.keys()) == {"image", "label", "video_id", "timestamp_sec", "source_type"}
    assert sample["image"].shape == (3, 256, 256)
    assert sample["label"] == 0
    assert sample["video_id"] == "video01"
