"""Unit tests enforcing SurgCoach Data Release v1.0 contract."""
from __future__ import annotations

from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")
PIL = pytest.importorskip("PIL")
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


def test_dataset_include_background_filter_and_class_weights(tmp_path: Path) -> None:
    df = pd.DataFrame(
        [
            {"video_id": "video01", "frame_idx": 0, "timestamp_sec": 0, "split": "train", "label": 0, "source_type": "background_calot", "img_relpath": "video01/000000.jpg"},
            {"video_id": "video01", "frame_idx": 25, "timestamp_sec": 1, "split": "train", "label": 1, "source_type": "explicit_cvs", "img_relpath": "video01/000001.jpg"},
            {"video_id": "video01", "frame_idx": 50, "timestamp_sec": 2, "split": "train", "label": 2, "source_type": "explicit_cvs", "img_relpath": "video01/000002.jpg"},
            {"video_id": "video01", "frame_idx": 75, "timestamp_sec": 3, "split": "train", "label": 0, "source_type": "explicit_zero", "img_relpath": "video01/000003.jpg"},
            {"video_id": "video02", "frame_idx": 25, "timestamp_sec": 1, "split": "val", "label": 1, "source_type": "explicit_cvs", "img_relpath": "video02/000001.jpg"},
            {"video_id": "video03", "frame_idx": 25, "timestamp_sec": 1, "split": "test", "label": 2, "source_type": "explicit_cvs", "img_relpath": "video03/000001.jpg"},
        ]
    )
    manifest = tmp_path / "manifest.csv"
    df.to_csv(manifest, index=False)

    ds_all = TwoStructuresDataset(manifest, tmp_path / "cache", split="train", include_background=True, return_torch=False)
    ds_cvs = TwoStructuresDataset(manifest, tmp_path / "cache", split="train", include_background=False, return_torch=False)
    assert len(ds_all) == 4
    assert len(ds_cvs) == 3

    weights_all = ds_all.get_class_weights()
    assert len(weights_all) == 3
    assert weights_all[0] < weights_all[1] == weights_all[2]
    assert abs(sum(weights_all) / 3.0 - 1.0) < 1e-3

    weights_cvs = ds_cvs.get_class_weights()
    assert weights_cvs == [1.0, 1.0, 1.0]


def test_dataset_causal_window_no_future_leakage(tmp_path: Path) -> None:
    df = pd.DataFrame(
        [
            {"video_id": "video01", "frame_idx": 0, "timestamp_sec": 0, "split": "train", "label": 0, "source_type": "explicit_zero", "img_relpath": "video01/000000.jpg"},
            {"video_id": "video01", "frame_idx": 25, "timestamp_sec": 1, "split": "train", "label": 1, "source_type": "explicit_cvs", "img_relpath": "video01/000001.jpg"},
            {"video_id": "video02", "frame_idx": 25, "timestamp_sec": 1, "split": "val", "label": 1, "source_type": "explicit_cvs", "img_relpath": "video02/000001.jpg"},
            {"video_id": "video03", "frame_idx": 25, "timestamp_sec": 1, "split": "test", "label": 2, "source_type": "explicit_cvs", "img_relpath": "video03/000001.jpg"},
        ]
    )
    manifest = tmp_path / "manifest.csv"
    df.to_csv(manifest, index=False)

    cache_root = tmp_path / "cache"
    vid_dir = cache_root / "video01"
    vid_dir.mkdir(parents=True, exist_ok=True)
    # Distinct solid intensities at t=0, t=1, and a bright marker at future t=2
    for sec, val in ((0, 10), (1, 100), (2, 250)):
        Image.fromarray(np.full((16, 16, 3), val, dtype=np.uint8)).save(vid_dir / f"{sec:06d}.jpg", format="JPEG", quality=100)

    ds = TwoStructuresDataset(manifest, cache_root, split="train", window_sec=3, return_torch=False)
    sample_t0 = ds[0]  # window [0, 0, 0]
    assert sample_t0["image"].shape == (3, 3, 16, 16)
    assert float(sample_t0["image"].max()) < 0.2

    sample_t1 = ds[1]  # window [0, 0, 1] — must never read t=2 (value ~0.98)
    assert sample_t1["image"].shape == (3, 3, 16, 16)
    means = [float(sample_t1["image"][i].mean()) for i in range(3)]
    assert means[0] < 0.15 and means[1] < 0.15 and 0.30 < means[2] < 0.50
    assert float(sample_t1["image"].max()) < 0.7
