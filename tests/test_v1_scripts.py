"""Unit tests for build_v1_release.py split stratification and CVS interval logic."""
from __future__ import annotations

import pandas as pd

from scripts.build_v1_release import (
    build_stratified_splits,
    expand_cvs_intervals,
    parse_clock_to_sec,
    sample_background_frames,
    trim_trailing_phase_row,
)


def test_parse_clock_to_sec() -> None:
    assert parse_clock_to_sec("01:30") == 90
    assert parse_clock_to_sec("01:02:03") == 3723
    assert parse_clock_to_sec("61:46") == 3706
    assert parse_clock_to_sec("10:75") is None


def test_stratified_splits_disjoint_and_balanced() -> None:
    vids = [f"video{i:02d}" for i in range(1, 81)]
    grade2 = set(vids[:32])
    splits = build_stratified_splits(vids, grade2, train_n=50, val_n=14, test_n=16, seed=42)
    assert len(splits["train"]) == 50
    assert len(splits["val"]) == 14
    assert len(splits["test"]) == 16
    assert not (set(splits["train"]) & set(splits["val"]))
    assert not (set(splits["train"]) & set(splits["test"]))
    assert not (set(splits["val"]) & set(splits["test"]))
    # Grade-2 surgeries should be represented in all 3 splits
    assert len(set(splits["val"]) & grade2) >= 4
    assert len(set(splits["test"]) & grade2) >= 5


def test_expand_cvs_excludes_invalid_and_overlaps() -> None:
    cvs_df = pd.DataFrame(
        [
            {"video_id": "video01", "start_sec": "00:10", "end_sec": "00:12", "two_structures": 2},
            {"video_id": "video01", "start_sec": "00:20", "end_sec": "00:21", "two_structures": 0},
            {"video_id": "video03", "start_sec": "61:46", "end_sec": "60:00", "two_structures": 1},  # invalid clock
            {"video_id": "video06", "start_sec": "00:05", "end_sec": "00:08", "two_structures": 1},  # overlap
            {"video_id": "video06", "start_sec": "00:07", "end_sec": "00:10", "two_structures": 2},  # overlap
        ]
    )
    expanded, audit = expand_cvs_intervals(cvs_df, {"video01": 100, "video03": 4000, "video06": 100})
    assert audit["invalid_clock"] == 1
    assert audit["overlaps_excluded"] == 2
    assert audit["accepted_rows"] == 2
    assert len(expanded) == 5  # 3 secs (10..12) + 2 secs (20..21)
    assert set(expanded["source_type"]) == {"explicit_cvs", "explicit_zero"}


def test_trim_trailing_phase_row() -> None:
    df = pd.DataFrame({"Frame": range(51), "Phase": ["Prep"] * 51})
    trimmed, n = trim_trailing_phase_row(df, 50)
    assert n == 1
    assert len(trimmed) == 50


def test_sample_background_frames_avoids_cvs_seconds() -> None:
    expanded = pd.DataFrame(
        [{"video_id": "video01", "frame_idx": 250, "timestamp_sec": 10, "label": 2, "source_type": "explicit_cvs", "img_relpath": "video01/000010.jpg"}]
    )
    phase_df = pd.DataFrame(
        {
            "Frame": [s * 25 for s in range(0, 20)],
            "Phase": ["CalotTriangleDissection"] * 20,
        }
    )
    bg = sample_background_frames(expanded, {"video01": phase_df}, ratio_per_positive=1.0, min_per_video=5, seed=42)
    assert len(bg) == 5
    assert 10 not in set(bg["timestamp_sec"])
    assert set(bg["source_type"]) == {"background_calot"}
