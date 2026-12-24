"""Unit tests enforcing SurgCoach Data Release v1.1-rc1 dataset contract (requires numpy/pandas/PIL)."""
from __future__ import annotations

from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")
PIL = pytest.importorskip("PIL")
from PIL import Image

from surgcoach.data.two_structures import (
    ConsistentClipTransform,
    TwoStructuresDataset,
    validate_manifest_df,
)


def _v1_1_row(
    video_id: str,
    sec: int,
    split: str,
    observed_grade: int,
    source_type: str,
    *,
    eligible: bool = True,
    segment_id: str = "CVS_SEG_0002",
) -> dict[str, object]:
    is_bg = source_type.startswith("background")
    t_valid = 1 if (eligible and not is_bg and split != "test") else 0  # No policy opens the test split.
    return {
        "video_id": video_id,
        "frame_idx": sec * 25,
        "timestamp_sec": sec,
        "split": split,
        "label": observed_grade if t_valid == 1 else -1,
        "observed_grade": -1 if is_bg else observed_grade,
        "source_type": source_type,
        "grade_origin": source_type,
        "segment_id": segment_id,
        "segment_start_sec": sec,
        "segment_end_sec": sec,
        "review_state": "SOURCE_WEAK_POLICY_ACCEPTED" if t_valid == 1 else "PENDING_BOUNDARY_AND_VISIBILITY_REVIEW",
        "visibility_assessability": "unknown",
        "exclusion_reason": "" if t_valid == 1 else "PENDING_BOUNDARY_AND_VISIBILITY_REVIEW",
        "target_valid": t_valid,
        "training_eligible": 1 if (t_valid == 1 and split == "train") else 0,
        "evaluation_eligible": 1 if (t_valid == 1 and split == "val") else 0,
        "img_relpath": f"{video_id}/{sec:06d}.jpg",
    }


def _splits(folder: Path) -> Path:
    path = folder / "splits.json"
    path.write_text('{"train": ["video01"], "val": ["video02"], "test": ["video03"]}')
    return path


def _make_sample_df(leak: bool = False, eligible: bool = True) -> pd.DataFrame:
    rows = [
        _v1_1_row("video01", 1, "train", 0, "explicit_zero", eligible=eligible, segment_id="SEG_A"),
        _v1_1_row("video01", 2, "train", 1, "explicit_cvs", eligible=eligible, segment_id="SEG_B"),
        _v1_1_row("video01", 3, "train", 2, "explicit_cvs", eligible=eligible, segment_id="SEG_C"),
        _v1_1_row("video02", 2, "val", 1, "explicit_cvs", eligible=eligible, segment_id="SEG_D"),
        _v1_1_row("video01" if leak else "video03", 3, "test", 2, "explicit_cvs", eligible=eligible, segment_id="SEG_E"),
    ]
    return pd.DataFrame(rows)


def test_validate_manifest_catches_leakage_and_bad_label() -> None:
    validate_manifest_df(_make_sample_df(leak=False))
    with pytest.raises(ValueError, match="Surgery leakage"):
        validate_manifest_df(_make_sample_df(leak=True, eligible=False))
    df = _make_sample_df(leak=False)
    df.loc[0, "label"] = 3
    with pytest.raises(ValueError, match="Invalid labels"):
        validate_manifest_df(df)


def test_dataset_blocks_when_zero_eligible_and_requires_all_classes(tmp_path: Path) -> None:
    blocked_manifest = tmp_path / "blocked.csv"
    _make_sample_df(eligible=False).to_csv(blocked_manifest, index=False)
    with pytest.raises(RuntimeError, match="blocked"):
        TwoStructuresDataset(blocked_manifest, tmp_path / "cache", split="train", return_torch=False, splits_v1_json=_splits(tmp_path))

    # An eligible manifest without the files behind it is refused.
    _make_sample_df().to_csv(blocked_manifest, index=False)
    with pytest.raises(ValueError, match="no acceptance record"):
        TwoStructuresDataset(blocked_manifest, tmp_path / "cache", split="train", splits_v1_json=_splits(tmp_path))

    missing_cls = tmp_path / "missing_cls.csv"
    df_mc = pd.DataFrame(
        [
            _v1_1_row("video01", 1, "train", 0, "explicit_zero", eligible=True),
            _v1_1_row("video01", 2, "train", 1, "explicit_cvs", eligible=True),
            _v1_1_row("video02", 1, "val", 1, "explicit_cvs", eligible=True),
            _v1_1_row("video03", 1, "test", 2, "explicit_cvs", eligible=True),
        ]
    )
    df_mc.to_csv(missing_cls, index=False)
    with pytest.raises(ValueError, match="Missing required Two Structures classes"):
        TwoStructuresDataset(missing_cls, tmp_path / "cache", split="train", return_torch=False, verify_activation=False, splits_v1_json=_splits(tmp_path))


def test_dataset_shapes_weights_and_no_endpoint_substitution(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.csv"
    _make_sample_df(eligible=True).to_csv(manifest, index=False)
    cache_root = tmp_path / "cache"
    vid_dir = cache_root / "video01"
    vid_dir.mkdir(parents=True, exist_ok=True)
    # Create t=1 and t=3 (gap at t=2), plus bright future marker at t=4
    for sec, val in ((1, 50), (3, 180), (4, 250)):
        Image.fromarray(np.full((32, 32, 3), val, dtype=np.uint8)).save(vid_dir / f"{sec:06d}.jpg", format="JPEG", quality=100)

    ds_1 = TwoStructuresDataset(manifest, cache_root, split="train", window_sec=1, return_torch=False, verify_activation=False, splits_v1_json=_splits(tmp_path))
    assert len(ds_1) == 3
    s0 = ds_1[0]
    assert s0["image"].shape == (3, 32, 32)
    assert s0["history_mask"].tolist() == [True]
    assert ds_1.get_class_weights() == [1.0, 1.0, 1.0]
    assert len(ds_1.get_segment_weights()) == 3

    ds_8 = TwoStructuresDataset(manifest, cache_root, split="train", window_sec=8, return_torch=False, verify_activation=False, splits_v1_json=_splits(tmp_path))
    s_t3 = ds_8[2]  # t=3, missing t=2 -> slot -2 must be zero-padded and masked False
    assert s_t3["image"].shape == (8, 3, 32, 32)
    assert bool(s_t3["history_mask"][6]) is False  # t=2
    assert bool(s_t3["history_mask"][7]) is True   # t=3
    assert float(s_t3["image"][6].max()) == 0.0
    assert float(s_t3["image"][7].mean()) > 0.5


def test_consistent_clip_transform_if_torch_installed() -> None:
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    im1 = Image.fromarray(np.full((64, 64, 3), 120, dtype=np.uint8))
    im2 = Image.fromarray(np.full((64, 64, 3), 120, dtype=np.uint8))
    tf = ConsistentClipTransform(split="train", image_size=32, seed=7)
    out = tf([im1, im2])
    assert len(out) == 2 and tuple(out[0].shape) == (3, 32, 32)
    assert torch.allclose(out[0], out[1])
