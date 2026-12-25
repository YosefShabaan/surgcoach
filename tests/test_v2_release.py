"""Unit tests for SurgCoach Data Release v2.1-rc1, alignment policy, and MultiTaskSurgicalDataset."""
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
    load_t50_black_keys,
    validate_v2_manifest_records,
)
from surgcoach.data.alignment_policy import (
    HISTORICAL_RGB_PROBED_CASES,
    check_causal_subsecond_availability,
    evaluate_calibration_eligibility,
    evaluate_offset_decision,
)
from surgcoach.data.multitask_v2 import (
    check_domain_cache_availability,
    compute_masked_task_denominators,
    derive_key_window_mask,
)


def test_alignment_policy_calibration_and_subsecond_causality() -> None:
    assert len(HISTORICAL_RGB_PROBED_CASES) == 12
    # Triple-train, unheld, verified, fresh case -> eligible
    ok, reasons = evaluate_calibration_eligibility(
        video_id="video03",
        v1_split="train",
        c80_reference_split="train",
        source_reference_split="train",
    )
    assert ok is True and reasons == []

    # Prior RGB-probed case, split mismatch, held, unverified, black, vid56, gap, tie -> rejected
    ok2, reasons2 = evaluate_calibration_eligibility(
        video_id="video02",
        v1_split="train",
        c80_reference_split="val",
        source_reference_split="test",
        is_held_surgery=True,
        identity_verified=False,
        is_black_frame=True,
        is_vid56=True,
        is_internal_gap=True,
        has_tie_or_contradiction=True,
    )
    assert ok2 is False
    for expected in (
        "c80_reference_not_train:val",
        "source_reference_not_train:test",
        "held_surgery",
        "unverified_identity",
        "black_frame",
        "vid56_quarantined",
        "internal_gap",
        "tie_or_contradiction",
        "prior_rgb_probed_case",
    ):
        assert expected in reasons2

    # +2 frame (+80 ms) positive offset at sec=10 must stay masked at frame 250 and 251, visible at 252
    assert check_causal_subsecond_availability(10, 2, 250, fps=25) == (False, 252)
    assert check_causal_subsecond_availability(10, 2, 251, fps=25) == (False, 252)
    assert check_causal_subsecond_availability(10, 2, 252, fps=25) == (True, 252)

    # Ties and contradictions rejected; no global shift fallback
    assert evaluate_offset_decision({0: 0.9, 1: 0.9})["accepted"] is False
    assert evaluate_offset_decision({0: 0.95}, has_contradiction=True)["accepted"] is False
    assert evaluate_offset_decision({})["accepted"] is False
    assert evaluate_offset_decision({-1: 0.2, 2: 0.8})["offset_frames"] == 2


def test_raw_action_map_and_mandatory_black_keys(tmp_path: Path) -> None:
    assert sorted(RAW_ACTION_MAP.values()) == list(range(len(ACTION_NAMES)))
    assert 4 not in {raw_id for raw_id, _ in RAW_ACTION_MAP}

    with pytest.raises(FileNotFoundError):
        load_t50_black_keys(tmp_path / "missing_black.csv")

    empty_csv = tmp_path / "empty_black.csv"
    empty_csv.write_text("vid,source_key,target_observed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        load_t50_black_keys(empty_csv)


def test_load_cross_choleact_and_cholect50_targets(tmp_path: Path) -> None:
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
    (cane_csvs / "train.csv").write_text("/path/CholeCANE_01/01_05_Idle.mp4 7\n", encoding="utf-8")
    (cane_csvs / "val.csv").write_text("", encoding="utf-8")
    (cane_csvs / "test.csv").write_text("", encoding="utf-8")

    c80_acts, cane_acts, gap_audit = load_cross_choleact(tmp_path)
    assert c80_acts == {("video01", 0): 0, ("video01", 3): 4}
    assert cane_acts == {"CholeCANE_01": {65: 6}}
    assert gap_audit["total_gap_seconds"] == 2
    assert gap_audit["by_action"] == {"Clutching": 2}

    gz_path = tmp_path / "frame_targets.csv.gz"
    with gzip.open(gz_path, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["vid", "source_key", "target_status", "triplet_ids"])
        w.writerow(["VID01", "0", "ASSIGNED", "[7, 14]"])
    assert load_cholect50_targets(gz_path) == [
        {"vid": "VID01", "source_key": 0, "target_status": "ASSIGNED", "triplet_ids": [7, 14]}
    ]

    zip_path = tmp_path / "CholecT50.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("CholecT50/labels/VID01.json", json.dumps({"annotations": {"0": [[14, 0, 1], [7, 1, 2]]}}))
    assert load_cholect50_targets(zip_path) == load_cholect50_targets(gz_path)


def _build_synthetic_v2_1():
    splits_v1 = {"train": ["video01", "video15"], "val": ["video02"], "test": ["video56"]}
    vid_to_split = {"video01": "train", "video15": "train", "video02": "val", "video56": "test"}
    phases = {
        "video01": {0: 0, 1: 1, 2: 1, 3: 1},
        "video15": {0: 0, 1: 1},
        "video02": {0: 0, 1: 2},
        "video56": {0: 0, 1: 1},
    }
    tools = {
        "video01": {0: "1;0;0;0;0;0;0", 1: "1;0;1;0;0;0;0", 2: "0;0;0;0;0;0;0"},
        "video15": {0: "1;0;0;0;0;0;0"},
        "video02": {0: "0;1;0;0;0;0;0"},
        "video56": {0: "0;0;1;0;0;0;0"},
    }
    durations = {"video01": 3, "video15": 1, "video02": 1, "video56": 1}
    cvs_info = {
        ("video01", 1): {"target_valid": 0, "label": -1, "observed_grade": 2, "has_observation": 1, "origin": "explicit_cvs"},
        ("video01", 2): {"target_valid": 0, "label": -1, "observed_grade": -1, "has_observation": 0, "origin": "background_calot"},
        ("video15", 0): {"target_valid": 0, "label": -1, "observed_grade": 1, "has_observation": 1, "origin": "surgery_hold"},
        ("video02", 0): {"target_valid": 1, "label": 0, "observed_grade": 0, "has_observation": 1, "origin": "explicit_zero"},
    }
    t50_targets = [
        {"vid": "VID01", "source_key": 0, "target_status": "ASSIGNED", "triplet_ids": [7, 3]},
        {"vid": "VID01", "source_key": 1, "target_status": "ASSIGNED", "triplet_ids": [12]},  # black observed!
        {"vid": "VID15", "source_key": 0, "target_status": "ASSIGNED", "triplet_ids": [9]},   # held surgery!
        {"vid": "VID56", "source_key": 0, "target_status": "ASSIGNED", "triplet_ids": [5]},   # quarantined VID56
        {"vid": "VID92", "source_key": 0, "target_status": "ASSIGNED", "triplet_ids": [99]},  # extra unverified
    ]
    t50_black = {("VID01", 1), ("VID56", 0)}
    c80_actions = {("video01", 0): 0, ("video01", 3): 4}
    cane_actions = {"CholeCANE_01": {10: 6}}
    gap_audit = {
        "total_gap_seconds": 2,
        "by_action": {"Clutching": 2},
        "affected_videos": ["video01"],
        "gap_keys": [("video01", 1), ("video01", 2)],
    }
    return build_v2_manifest(
        splits_v1=splits_v1,
        vid_to_split_v1=vid_to_split,
        phases_by_vid=phases,
        tools_by_vid=tools,
        durations_sec=durations,
        trimmed_phase_rows={"video15": 1},
        cvs_info=cvs_info,
        held_surgeries={"video15"},
        excluded_overlap_keys={("video01", 2)},
        t50_targets=t50_targets,
        t50_black_keys=t50_black,
        c80_actions=c80_actions,
        cholecane_actions=cane_actions,
        gap_audit=gap_audit,
    ), splits_v1


def test_build_v2_1_manifest_holds_black_triplets_vid56_and_history() -> None:
    (records, vid56_q, stats), splits_v1 = _build_synthetic_v2_1()
    validate_v2_manifest_records(records, splits_v1, held_surgeries={"video15"}, excluded_overlap_keys={("video01", 2)})
    assert tuple(records[0].keys()) == MANIFEST_V2_COLUMNS
    assert len(vid56_q) == 1 and vid56_q[0]["vid"] == "VID56" and vid56_q[0]["is_black_frame"] == 1

    by_key = {(r["video_id"], r["timestamp_sec"]): r for r in records}
    # Held surgery video15 -> ALL 5 loss-facing masks zeroed, CVS observation preserved
    v15 = by_key[("video15", 0)]
    assert v15["surgery_hold"] == 1
    assert (v15["has_phase"], v15["has_tools"], v15["has_cvs"], v15["has_triplets"], v15["has_action"]) == (0, 0, 0, 0, 0)
    assert v15["cvs_observed_grade"] == 1 and v15["has_cvs_observation"] == 1

    # Observed black shared frame -> recorded_triplet_ids preserved, has_triplets=0, triplet_ids='-1'
    b1 = by_key[("video01", 1)]
    assert b1["is_black_frame"] == 1 and b1["has_triplets"] == 0
    assert b1["triplet_ids"] == SENTINEL_TRIPLET_IDS and b1["recorded_triplet_ids"] == "12"
    assert b1["is_action_gap"] == 1 and b1["has_action"] == 0

    # Excluded overlap key has_cvs=0, two_structures=-1
    assert by_key[("video01", 2)]["has_cvs"] == 0 and by_key[("video01", 2)]["two_structures"] == SENTINEL_INT

    # Action history T=3: sec=0 missing_before_first_listed, sec=3 missing_after_internal_gap
    assert by_key[("video01", 0)]["action_hist3_complete"] == 0
    assert by_key[("video01", 0)]["action_hist3_reason"] == "missing_before_first_listed"
    assert by_key[("video01", 3)]["action_hist3_complete"] == 0
    assert by_key[("video01", 3)]["action_hist3_reason"] == "missing_after_internal_gap"

    # Extra T50 unverified and non-eligible
    v92 = by_key[("VID92", 0)]
    assert v92["split"] == "train" and v92["identity_verified"] == 0 and v92["joint_training_eligible"] == 0

    assert stats["held_surgery_rows_zeroed_all_5_masks"] == 2
    assert stats["joint_training_eligible_rows"] == 0


def test_key_window_mask_denominators_and_domain_cache_check(tmp_path: Path) -> None:
    keys, mask = derive_key_window_mask({0, 1, 3}, 3, 4)
    assert keys == [0, 1, 2, 3] and mask == [True, True, False, True]

    denoms = compute_masked_task_denominators(
        {"has_phase": [True, False, True], "has_tools": [True, True, True], "has_cvs": [False, False, False], "has_triplets": [True], "has_action": False}
    )
    assert denoms == {"has_phase": 2, "has_tools": 3, "has_cvs": 0, "has_triplets": 1, "has_action": 0}

    # Per-domain cache availability reports missing domains independently
    dom_report = check_domain_cache_availability(
        tmp_path / "missing_cache",
        {"cholec80": {"video01": 10}, "cholect50_extra": {"VID92": 10}, "cholecane_tw": {"CholeCANE_01": 10}},
    )
    assert dom_report["overall_status"] == "BLOCKED_OR_INCOMPLETE"
    assert set(dom_report["by_domain"].keys()) == {"cholec80", "cholect50_extra", "cholecane_tw"}


def test_multitask_dataset_v2_1_if_numpy_installed(tmp_path: Path) -> None:
    np = pytest.importorskip("numpy")
    pd = pytest.importorskip("pandas")
    pil_image = pytest.importorskip("PIL.Image")
    from surgcoach.data.multitask_v2 import MultiTaskSurgicalDataset, validate_v2_manifest_df

    (records, _, _), splits_v1 = _build_synthetic_v2_1()
    manifest_csv = tmp_path / "manifest_v2_1.csv"
    pd.DataFrame(records, columns=MANIFEST_V2_COLUMNS).to_csv(manifest_csv, index=False)
    splits_json = tmp_path / "splits_v1.json"
    splits_json.write_text(json.dumps(splits_v1), encoding="utf-8")

    df = pd.read_csv(manifest_csv, dtype={"tool_vec": str, "triplet_ids": str, "recorded_triplet_ids": str})
    validate_v2_manifest_df(df, splits_v1=splits_v1)

    v1_dir = tmp_path / "cache" / "video01"
    v1_dir.mkdir(parents=True)
    for sec, val in ((0, 10), (2, 110), (3, 150)):  # gap at t=1
        pil_image.fromarray(np.full((8, 8, 3), val, dtype=np.uint8)).save(v1_dir / f"{sec:06d}.jpg", format="JPEG", quality=100)

    # Default excludes video15 (held), VID92 (unverified), and (video01, t=1) (black frame)
    ds = MultiTaskSurgicalDataset(
        manifest_csv, tmp_path / "cache", split="train", window_sec=4, splits_v1_json=splits_json, return_torch=False,
        verify_release=False,
    )
    assert len(ds) == 3  # video01 t=0, 2, 3
    s3 = ds[2]
    assert bool(s3["history_mask"][1]) is False  # t=1 missing -> zero-padded, NOT t=3!
    assert float(s3["image"][1].max()) == 0.0
    assert bool(s3["history_mask"][3]) is True
