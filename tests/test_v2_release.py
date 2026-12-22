"""Unit tests for SurgCoach Data Release v2.0 builder and MultiTaskSurgicalDataset."""
from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path
import zipfile

import pytest

from scripts.build_v2_release import (
    ACTION_NAMES,
    MANIFEST_V2_COLUMNS,
    RAW_ACTION_MAP,
    SENTINEL_INT,
    SENTINEL_TOOL_VEC,
    SENTINEL_TRIPLET_IDS,
    build_v2_manifest,
    load_cholect50_targets,
    load_cross_choleact,
    validate_v2_manifest_records,
)


def test_raw_action_map_contiguous_bijection() -> None:
    assert sorted(RAW_ACTION_MAP.values()) == list(range(len(ACTION_NAMES)))
    assert RAW_ACTION_MAP[(0, "Dissecting")] == 0
    assert RAW_ACTION_MAP[(1, "Exposing")] == 1
    assert RAW_ACTION_MAP[(2, "Cutting")] == 2
    assert RAW_ACTION_MAP[(3, "Suctioning_Irrigating")] == 3
    assert RAW_ACTION_MAP[(5, "Coagulating")] == 4
    assert RAW_ACTION_MAP[(6, "Clipping_Unclipping")] == 5
    assert RAW_ACTION_MAP[(7, "Idle")] == 6
    assert 4 not in {raw_id for raw_id, _ in RAW_ACTION_MAP}


def test_load_cross_choleact_and_gap_detection(tmp_path: Path) -> None:
    meta_root = tmp_path / "metadata" / "cross_CholeAct"
    c80_csvs = meta_root / "Cholec80_Action" / "csvs"
    cane_csvs = meta_root / "CholeCANE_Action" / "csvs"
    c80_csvs.mkdir(parents=True)
    cane_csvs.mkdir(parents=True)

    (c80_csvs / "train.csv").write_text(
        "/path/video01/00_00_Dissecting.mp4 0\n"
        "/path/video01/00_03_Coagulating.mp4 5\n",
        encoding="utf-8",
    )
    (c80_csvs / "val.csv").write_text("", encoding="utf-8")
    (c80_csvs / "test.csv").write_text("", encoding="utf-8")
    (meta_root / "Cholec80_Action" / "metadata_actions.csv").write_text(
        "video,action,action_initial_minute,action_initial_second,action_final_minute,action_final_second\n"
        "video01,Dissecting,0,0,0,1\n"
        "video01,Clutching,0,1,0,3\n"
        "video01,Coagulating,0,3,0,4\n",
        encoding="utf-8",
    )
    (cane_csvs / "train.csv").write_text(
        "/path/CholeCANE_01/01_05_Idle.mp4 7\n",
        encoding="utf-8",
    )
    (cane_csvs / "val.csv").write_text("", encoding="utf-8")
    (cane_csvs / "test.csv").write_text("", encoding="utf-8")

    c80_acts, cane_acts, gap_audit = load_cross_choleact(tmp_path)
    assert c80_acts == {("video01", 0): 0, ("video01", 3): 4}
    assert cane_acts == {"CholeCANE_01": {65: 6}}
    assert gap_audit == {
        "total_gap_seconds": 2,
        "by_action": {"Clutching": 2},
        "affected_videos": ["video01"],
    }

    # Invalid (raw_id, action_name) pair must raise
    (c80_csvs / "test.csv").write_text("/path/video02/00_01_Coagulating.mp4 4\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unexpected"):
        load_cross_choleact(tmp_path)


def test_load_cholect50_targets_csv_gz_and_zip(tmp_path: Path) -> None:
    gz_path = tmp_path / "frame_targets.csv.gz"
    with gzip.open(gz_path, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["vid", "source_key", "target_status", "triplet_ids"])
        w.writerow(["VID01", "0", "ASSIGNED", "[7, 14]"])
        w.writerow(["VID01", "1", "UNASSIGNED", "[]"])
    recs_gz = load_cholect50_targets(gz_path)
    assert recs_gz == [
        {"vid": "VID01", "source_key": 0, "target_status": "ASSIGNED", "triplet_ids": [7, 14]},
        {"vid": "VID01", "source_key": 1, "target_status": "UNASSIGNED", "triplet_ids": []},
    ]

    zip_path = tmp_path / "CholecT50.zip"
    payload = {"annotations": {"0": [[7, 1, 2], [14, 0, 1], [7, 1, 2]], "1": []}}
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("CholecT50/labels/VID01.json", json.dumps(payload))
        zf.writestr("CholecT50/labels/._VID01.json", b"appledouble")
    recs_zip = load_cholect50_targets(zip_path)
    assert recs_zip == recs_gz


def _build_synthetic_v2() -> tuple[list[dict], dict, dict[str, list[str]]]:
    splits_v1 = {"train": ["video01"], "val": ["video02"], "test": ["video56"]}
    vid_to_split = {"video01": "train", "video02": "val", "video56": "test"}
    phases = {
        "video01": {0: 0, 1: 1, 2: 1, 3: 1},
        "video02": {0: 0, 1: 2},
        "video56": {0: 0, 1: 1},
    }
    tools = {
        "video01": {0: "1;0;0;0;0;0;0", 1: "1;0;1;0;0;0;0", 2: "0;0;0;0;0;0;0"},
        "video02": {0: "0;1;0;0;0;0;0"},
        "video56": {0: "0;0;1;0;0;0;0"},
    }
    durations = {"video01": 3, "video02": 1, "video56": 1}
    cvs = {("video01", 1): 2, ("video02", 0): 0}
    t50_targets = [
        {"vid": "VID01", "source_key": 0, "target_status": "ASSIGNED", "triplet_ids": [7, 3]},
        {"vid": "VID01", "source_key": 1, "target_status": "ASSIGNED", "triplet_ids": [12]},  # black observed
        {"vid": "VID01", "source_key": 2, "target_status": "UNASSIGNED", "triplet_ids": []},
        {"vid": "VID56", "source_key": 0, "target_status": "ASSIGNED", "triplet_ids": [5]},  # excluded VID56
        {"vid": "VID92", "source_key": 0, "target_status": "ASSIGNED", "triplet_ids": [99]},
        {"vid": "VID92", "source_key": 1, "target_status": "UNASSIGNED", "triplet_ids": []},  # dropped extra unassigned
        {"vid": "VID92", "source_key": 2, "target_status": "UNASSIGNED", "triplet_ids": []},  # dropped extra black
    ]
    t50_black = {("VID01", 1), ("VID56", 0), ("VID92", 2)}
    c80_actions = {("video01", 0): 0, ("video01", 3): 4}  # seconds 1,2 are gaps
    cane_actions = {"CholeCANE_01": {10: 6}}
    gap_audit = {"total_gap_seconds": 2, "by_action": {"Clutching": 2}, "affected_videos": ["video01"]}

    records, stats = build_v2_manifest(
        splits_v1=splits_v1,
        vid_to_split_v1=vid_to_split,
        phases_by_vid=phases,
        tools_by_vid=tools,
        durations_sec=durations,
        trimmed_phase_rows={},
        cvs_labels=cvs,
        t50_targets=t50_targets,
        t50_black_keys=t50_black,
        c80_actions=c80_actions,
        cholecane_actions=cane_actions,
        gap_audit=gap_audit,
    )
    return records, stats, splits_v1


def test_build_v2_manifest_exclusions_and_routing() -> None:
    records, stats, splits_v1 = _build_synthetic_v2()
    validate_v2_manifest_records(records, splits_v1)
    assert tuple(records[0].keys()) == MANIFEST_V2_COLUMNS
    # 4 (video01) + 2 (video02) + 2 (video56) + 1 (VID92) + 1 (CholeCANE_01) = 10
    assert stats["total_rows"] == 10
    assert stats["excluded"]["cholect50_vid56_rows"] == 1
    assert stats["excluded"]["cholect50_vid56_black_keys"] == 1
    assert stats["excluded"]["cholect50_black_keys_masked_cholec80"] == 1
    assert stats["excluded"]["cholect50_black_observed_triplets_masked_cholec80"] == 1
    assert stats["excluded"]["cholect50_black_frames_dropped_extra"] == 1
    assert stats["excluded"]["cholect50_extra_unassigned_rows"] == 1
    assert stats["excluded"]["cholect50_shared_unassigned_rows"] == 1
    assert stats["excluded"]["cross_choleact_internal_gap_seconds"] == 2

    by_key = {(r["video_id"], r["timestamp_sec"]): r for r in records}
    # Shared T50 sorted triplet IDs
    assert by_key[("video01", 0)]["triplet_ids"] == "3;7"
    assert by_key[("video01", 0)]["has_triplets"] == 1
    # Black shared T50 key masked, underlying Cholec80 row preserved
    assert by_key[("video01", 1)]["has_triplets"] == 0
    assert by_key[("video01", 1)]["triplet_ids"] == SENTINEL_TRIPLET_IDS
    assert by_key[("video01", 1)]["has_cvs"] == 1
    assert by_key[("video01", 1)]["two_structures"] == 2
    # Internal gap second has_action == 0
    assert by_key[("video01", 1)]["has_action"] == 0
    assert by_key[("video01", 1)]["action_id"] == SENTINEL_INT
    # Unassigned shared key never turned into negative target
    assert by_key[("video01", 2)]["has_triplets"] == 0
    # Terminal second has_tools == 0
    assert by_key[("video01", 3)]["has_tools"] == 0
    assert by_key[("video01", 3)]["tool_vec"] == SENTINEL_TOOL_VEC
    # VID56 excluded from triplets
    assert by_key[("video56", 0)]["has_triplets"] == 0
    assert by_key[("video56", 0)]["split"] == "test"
    # Extra T50 strictly in train
    assert by_key[("VID92", 0)]["split"] == "train"
    assert by_key[("VID92", 0)]["domain"] == "cholect50_extra"
    assert ("VID92", 1) not in by_key and ("VID92", 2) not in by_key
    # CholeCANE strictly in ood_test
    assert by_key[("CholeCANE_01", 10)]["split"] == "ood_test"
    assert by_key[("CholeCANE_01", 10)]["domain"] == "cholecane_tw"
    assert by_key[("CholeCANE_01", 10)]["action_id"] == 6


def test_validate_v2_catches_leakage_and_v1_drift() -> None:
    records, _, splits_v1 = _build_synthetic_v2()

    drifted = [dict(r) for r in records]
    for r in drifted:
        if r["video_id"] == "video02":
            r["split"] = "train"
    with pytest.raises(ValueError, match="split drift"):
        validate_v2_manifest_records(drifted, splits_v1)

    leaked = [dict(r) for r in records]
    leaked_row = dict(leaked[0])
    leaked_row["video_id"] = "CholeCANE_01"
    leaked_row["domain"] = "cholecane_tw"
    leaked_row["split"] = "ood_test"
    leaked_row["timestamp_sec"] = 999
    leaked_row["frame_idx"] = 999 * 25
    leaked.append(leaked_row)
    # Force duplicate video across train and ood_test
    bad = [dict(r) for r in records]
    extra_dup = dict(bad[-1])
    extra_dup["video_id"] = "VID92"
    extra_dup["domain"] = "cholect50_extra"
    extra_dup["split"] = "ood_test"
    with pytest.raises(ValueError, match="must be in 'train'"):
        validate_v2_manifest_records(bad + [extra_dup], splits_v1)

    bad2 = [dict(r) for r in records]
    leak_row = {
        "video_id": "video01",
        "frame_idx": 2500,
        "timestamp_sec": 100,
        "split": "val",
        "domain": "cholec80",
        "img_relpath": "video01/000100.jpg",
        "phase_id": 0,
        "has_phase": 1,
        "tool_vec": SENTINEL_TOOL_VEC,
        "has_tools": 0,
        "two_structures": SENTINEL_INT,
        "has_cvs": 0,
        "triplet_ids": SENTINEL_TRIPLET_IDS,
        "has_triplets": 0,
        "action_id": SENTINEL_INT,
        "has_action": 0,
    }
    bad2.append(leak_row)
    with pytest.raises(ValueError, match="split drift"):
        validate_v2_manifest_records(bad2, splits_v1)


def test_multitask_dataset_causal_window16_and_masks(tmp_path: Path) -> None:
    np = pytest.importorskip("numpy")
    pd = pytest.importorskip("pandas")
    pil_image = pytest.importorskip("PIL.Image")

    from surgcoach.data.multitask_v2 import MultiTaskSurgicalDataset, validate_v2_manifest_df

    records, _, splits_v1 = _build_synthetic_v2()
    manifest_csv = tmp_path / "manifest_multitask_v2.csv"
    pd.DataFrame(records, columns=MANIFEST_V2_COLUMNS).to_csv(manifest_csv, index=False)
    splits_json = tmp_path / "splits_v1.json"
    splits_json.write_text(json.dumps(splits_v1), encoding="utf-8")

    df = pd.read_csv(manifest_csv, dtype={"tool_vec": str, "triplet_ids": str})
    validate_v2_manifest_df(df, splits_v1=splits_v1)

    cache_root = tmp_path / "cache"
    v1_dir = cache_root / "video01"
    v1_dir.mkdir(parents=True)
    # Distinct solid colors at t=0,1,2,3 and bright future marker at t=4
    for sec, val in ((0, 10), (1, 60), (2, 110), (3, 150), (4, 250)):
        pil_image.fromarray(np.full((8, 8, 3), val, dtype=np.uint8)).save(
            v1_dir / f"{sec:06d}.jpg", format="JPEG", quality=100
        )

    ds1 = MultiTaskSurgicalDataset(
        manifest_csv,
        cache_root,
        split="train",
        window_sec=1,
        domains={"cholec80"},
        splits_v1_json=splits_json,
        return_torch=False,
    )
    assert len(ds1) == 4
    s0 = ds1[0]
    assert s0["image"].shape == (3, 8, 8)
    assert s0["has_phase"] is True and s0["phase_id"] == 0
    assert s0["has_tools"] is True and s0["tool_vec"].shape == (7,) and s0["tool_vec"][0] == 1.0
    assert s0["has_triplets"] is True and s0["triplet_vec"].shape == (100,)
    assert s0["triplet_vec"][3] == 1.0 and s0["triplet_vec"][7] == 1.0 and s0["triplet_vec"].sum() == 2.0
    assert s0["has_cvs"] is False and s0["two_structures"] == -1
    assert s0["has_action"] is True and s0["action_id"] == 0

    ds16 = MultiTaskSurgicalDataset(
        manifest_csv,
        cache_root,
        split="train",
        window_sec=16,
        domains={"cholec80"},
        splits_v1_json=splits_json,
        return_torch=False,
    )
    s3 = ds16[3]  # t=3 -> window [0,0,...,0,1,2,3], must NEVER read t=4 (value ~0.98)
    assert s3["image"].shape == (16, 3, 8, 8)
    means = [float(s3["image"][i].mean()) for i in range(16)]
    assert all(m < 0.1 for m in means[:13])
    assert 0.18 < means[13] < 0.30
    assert 0.38 < means[14] < 0.50
    assert 0.54 < means[15] < 0.65
    assert float(s3["image"].max()) < 0.7
    assert s3["has_tools"] is False
    assert s3["has_action"] is True and s3["action_id"] == 4
