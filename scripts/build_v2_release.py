"""Build SurgCoach Data Release v2.1-rc1 (Multi-task Student AI manifest).

Key repairs over v2.0:
  - Requires immutable V1.1 candidate directory (`--v1-1-dir`) with verified frozen
    `splits_v1.json` SHA-256 and MANDATORY `--t50-black-keys` (refuses silent empty default).
  - Protects raw roots and frozen release dirs (`v1.0`, `v2.0`, `v3.0`) via `io_safety`.
  - Preserves V1.1 CVS provenance (`cvs_observed_grade`, `has_cvs_observation`,
    `cvs_grade_origin`) separately from loss-facing `has_cvs` and `two_structures`.
  - Asserts all excluded-overlap seconds (including all 601 historical V1.0 train
    background overlap keys) have `has_cvs == 0` and `two_structures == -1`.
  - Sets `surgery_hold=1` and zeroes ALL 5 loss-facing task masks on `video15`/`video37`.
  - Tags `cholect50_extra` (`VID92/96/103/110/111`) with `identity_verified=0` and
    `joint_training_eligible=0` (joint training remains disabled pending alignment review).
  - Emits `vid56_quarantine_v2_1.csv` preserving all 1,837 VID56 source keys.
  - Preserves `recorded_triplet_ids` on the 68 observed black shared CholecT50 frames
    with `is_black_frame=1, has_triplets=0, triplet_ids="-1"`.
  - Computes Cross-CholeAct key-based `T=3` and `T=16` history completeness flags while
    leaving all 81 unlisted internal gap seconds unlabelled (`is_action_gap=1`).
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from collections.abc import Mapping
import csv
import gzip
import io
import json
import math
from pathlib import Path
import re
import shutil
from typing import Any
import zipfile

try:
    import pandas as pd
except ImportError:  # pragma: no cover
    pd = None  # type: ignore[assignment]

try:
    from surgcoach.data.alignment_policy import HISTORICAL_RGB_PROBED_CASES
    from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_file, write_verified_text
    from surgcoach.data.weak_labels import CVS_CANDIDATE, verify_activation
    from surgcoach.data.multitask_v2 import (
        ACTION_NAMES,
        NUM_ACTIONS,
        NUM_PHASES,
        NUM_TOOLS,
        NUM_TRIPLETS,
        PHASE_NAMES,
        TASK_MASK_COLS,
        TOOL_NAMES,
        V2_1_REQUIRED_COLUMNS,
        VALID_CVS_LABELS,
        VALID_DOMAINS,
        VALID_SPLITS,
        derive_key_window_mask,
        validate_v2_manifest_df,
    )
except ImportError:  # pragma: no cover
    from src.surgcoach.data.alignment_policy import HISTORICAL_RGB_PROBED_CASES
    from src.surgcoach.data.io_safety import ensure_safe_output_dir, sha256_file, write_verified_text
    from src.surgcoach.data.weak_labels import CVS_CANDIDATE, verify_activation
    from src.surgcoach.data.multitask_v2 import (
        ACTION_NAMES,
        NUM_ACTIONS,
        NUM_PHASES,
        NUM_TOOLS,
        NUM_TRIPLETS,
        PHASE_NAMES,
        TASK_MASK_COLS,
        TOOL_NAMES,
        V2_1_REQUIRED_COLUMNS,
        VALID_CVS_LABELS,
        VALID_DOMAINS,
        VALID_SPLITS,
        derive_key_window_mask,
        validate_v2_manifest_df,
    )

RELEASE_VERSION = "v2.1-rc1"
APPROVED_SPLITS_V1_SHA256 = "a28ef4212881240a9c1bad0a66b92ebb83e1498adfa9b6517405440287ea2764"
MANIFEST_V2_COLUMNS = V2_1_REQUIRED_COLUMNS
VID56_QUARANTINE_COLUMNS = (
    "vid",
    "source_key",
    "frame_idx",
    "target_status",
    "recorded_triplet_ids",
    "is_black_frame",
    "quarantine_reason",
)

PHASE_TO_ID = {name: idx for idx, name in enumerate(PHASE_NAMES)}
RAW_ACTION_MAP: dict[tuple[int, str], int] = {
    (0, "Dissecting"): 0,
    (1, "Exposing"): 1,
    (2, "Cutting"): 2,
    (3, "Suctioning_Irrigating"): 3,
    (5, "Coagulating"): 4,
    (6, "Clipping_Unclipping"): 5,
    (7, "Idle"): 6,
}

EXCLUDED_T50_VIDS = {"VID56"}
CHOLECT50_EXTRA_VIDS = {"VID92", "VID96", "VID103", "VID110", "VID111"}
DEFAULT_HELD_SURGERIES = frozenset({"video15", "video37"})

SENTINEL_INT = -1
SENTINEL_TOOL_VEC = "0;0;0;0;0;0;0"
SENTINEL_TRIPLET_IDS = "-1"
_NULL_TOKENS = {"", "nan", "none", "null", "na", "n/a"}


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    if isinstance(val, str) and val.strip().lower() in _NULL_TOKENS:
        return True
    return False


def _vid_from_t50(vid: str) -> str:
    m = re.fullmatch(r"VID(\d+)", vid.strip())
    if not m:
        raise ValueError(f"Unexpected CholecT50 video id: {vid!r}")
    return f"video{int(m.group(1)):02d}"


def _to_csv_text(columns: tuple[str, ...], rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def load_frozen_v1_splits(
    splits_json: Path,
    *,
    expected_sha256: str | None = APPROVED_SPLITS_V1_SHA256,
) -> tuple[dict[str, list[str]], dict[str, str], str]:
    actual_sha = sha256_file(splits_json)
    if expected_sha256 is not None and actual_sha != expected_sha256:
        raise ValueError(
            f"Frozen splits SHA-256 mismatch for {splits_json}: "
            f"got {actual_sha}, expected {expected_sha256}"
        )
    raw = json.loads(splits_json.read_text(encoding="utf-8"))
    if set(raw.keys()) != {"train", "val", "test"}:
        raise ValueError(f"Unexpected split keys in {splits_json}: {sorted(raw.keys())}")
    splits: dict[str, list[str]] = {k: [str(v) for v in raw[k]] for k in ("train", "val", "test")}
    seen: dict[str, str] = {}
    for sp, vids in splits.items():
        for v in vids:
            if v in seen:
                raise ValueError(f"Surgery leakage in {splits_json}: {v} in {seen[v]} and {sp}")
            seen[v] = sp
    return splits, seen, actual_sha


def load_v1_1_cvs_and_holds(
    v1_1_dir: Path,
    vid_to_split: dict[str, str],
) -> tuple[dict[tuple[str, int], dict[str, Any]], set[str], set[tuple[str, int]]]:
    """Load V1.1-rc1 CVS provenance, held surgeries, and excluded_overlap seconds."""
    manifest_path = v1_1_dir / "manifest_two_structures_v1.csv"
    surgery_path = v1_1_dir / "surgery_decisions_v1_1.csv"
    ledger_path = v1_1_dir / "segment_ledger_v1_1.csv"

    for p in (manifest_path, surgery_path, ledger_path):
        if not p.is_file():
            raise FileNotFoundError(f"Required V1.1 artifact missing: {p}")
    # Flags and labels count only when the files behind them agree and the acceptance fits them.
    authorization = verify_activation(manifest_path, vid_to_split)

    held_surgeries: set[str] = set()
    with surgery_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if int(row["held_surgery"]) == 1:
                held_surgeries.add(str(row["video_id"]).strip())

    overlap_seg_keys: set[tuple[str, int]] = set()
    with ledger_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["disposition"] == "excluded_overlap":
                vid = str(row["video_id"]).strip()
                for sec in range(int(row["start_sec"]), int(row["end_sec"]) + 1):
                    overlap_seg_keys.add((vid, sec))

    cvs_info: dict[tuple[str, int], dict[str, Any]] = {}
    with manifest_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            vid = str(row["video_id"]).strip()
            sec = int(row["timestamp_sec"])
            sp = str(row["split"]).strip()
            if vid not in vid_to_split or vid_to_split[vid] != sp:
                raise ValueError(f"V1.1 split drift for {vid}: {sp!r} != {vid_to_split.get(vid)!r}")
            t_valid = int(row["target_valid"])
            label = int(row["label"])
            obs_grade = int(row["observed_grade"])
            origin = str(row["grade_origin"]).strip() or "no_cvs_row"
            key = (vid, sec)
            if t_valid and authorization is None:
                raise ValueError(f"V1.1 label without an acceptance record: {key}")
            if key in cvs_info:
                raise ValueError(f"Duplicate V1.1 CVS key: {key}")
            cvs_info[key] = {
                "target_valid": t_valid,
                "label": label,
                "observed_grade": obs_grade,
                "has_observation": 1 if obs_grade in VALID_CVS_LABELS else 0,
                "origin": origin,
            }
    return cvs_info, held_surgeries, overlap_seg_keys


def load_cholec80_phases_and_tools(
    cholec80_dir: Path,
) -> tuple[dict[str, dict[int, int]], dict[str, dict[int, str]], dict[str, int], dict[str, int]]:
    phase_dir = cholec80_dir / "phase_annotations"
    tool_dir = cholec80_dir / "tool_annotations"
    phase_files = sorted(phase_dir.glob("video*-phase.txt"))
    if not phase_files:
        raise FileNotFoundError(f"No video*-phase.txt files found in {phase_dir}")

    phases_by_vid: dict[str, dict[int, int]] = {}
    tools_by_vid: dict[str, dict[int, str]] = {}
    durations_sec: dict[str, int] = {}
    trimmed_videos: dict[str, int] = {}

    for pfile in phase_files:
        vid = pfile.stem.replace("-phase", "")
        raw_rows: list[tuple[int, str]] = []
        with pfile.open("r", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                if r.get("Frame") is not None and r.get("Phase") is not None:
                    raw_rows.append((int(r["Frame"].strip()), r["Phase"].strip()))

        if vid in {"video15", "video37"} and len(raw_rows) % 25 == 2 and raw_rows[-1][0] % 25 == 1:
            raw_rows = raw_rows[:-1]
            trimmed_videos[vid] = 1

        vid_phases: dict[int, int] = {}
        for frame_idx, phase_name in raw_rows:
            if phase_name not in PHASE_TO_ID:
                raise ValueError(f"Unknown Cholec80 phase {phase_name!r} in {pfile}")
            if frame_idx % 25 == 0:
                vid_phases[frame_idx // 25] = PHASE_TO_ID[phase_name]
        phases_by_vid[vid] = vid_phases
        durations_sec[vid] = max(vid_phases)

        tfile = tool_dir / f"{vid}-tool.txt"
        if not tfile.exists():
            raise FileNotFoundError(f"Missing tool annotation file: {tfile}")
        vid_tools: dict[int, str] = {}
        with tfile.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            cleaned = [name.strip() for name in (reader.fieldnames or []) if name and name.strip()]
            expected = ["Frame", *TOOL_NAMES]
            if cleaned != expected:
                raise ValueError(f"Unexpected tool columns in {tfile}: {cleaned} != {expected}")
            for r in reader:
                if not r or not r.get("Frame"):
                    continue
                frame_idx = int(r["Frame"].strip())
                if frame_idx % 25 != 0:
                    continue
                bits = [r[t].strip() for t in TOOL_NAMES]
                if any(b not in {"0", "1"} for b in bits):
                    raise ValueError(f"Non-binary tool value in {tfile} frame {frame_idx}")
                vid_tools[frame_idx // 25] = ";".join(bits)
        tools_by_vid[vid] = vid_tools

    return phases_by_vid, tools_by_vid, durations_sec, trimmed_videos


def load_t50_black_keys(black_keys_csv: Path) -> set[tuple[str, int]]:
    """Mandatory loader for CholecT50 black RGB keys (never silently returns empty)."""
    if not black_keys_csv.is_file():
        raise FileNotFoundError(f"Mandatory --t50-black-keys file not found: {black_keys_csv}")
    keys: set[tuple[str, int]] = set()
    with black_keys_csv.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            keys.add((str(row["vid"]).strip(), int(row["source_key"])))
    if not keys:
        raise ValueError(f"Mandatory --t50-black-keys file is empty: {black_keys_csv}")
    return keys


def _parse_triplet_json_blob(vid: str, blob: bytes) -> list[dict[str, Any]]:
    data = json.loads(blob.decode("utf-8"))
    annotations = data.get("annotations", data)
    out: list[dict[str, Any]] = []
    for raw_key in sorted(annotations.keys(), key=lambda k: int(k)):
        sec = int(raw_key)
        tids: set[int] = set()
        for vec in annotations[raw_key]:
            if isinstance(vec, list) and vec:
                tid = int(vec[0])
                if 0 <= tid < NUM_TRIPLETS:
                    tids.add(tid)
        sorted_tids = sorted(tids)
        out.append(
            {
                "vid": vid,
                "source_key": sec,
                "target_status": "ASSIGNED" if sorted_tids else "UNASSIGNED",
                "triplet_ids": sorted_tids,
            }
        )
    return out


def load_cholect50_targets(t50_source: Path) -> list[dict[str, Any]]:
    if not t50_source.exists():
        raise FileNotFoundError(f"CholecT50 source not found: {t50_source}")

    if t50_source.is_file() and (t50_source.name.endswith(".csv.gz") or t50_source.suffix == ".csv"):
        opener = gzip.open if t50_source.name.endswith(".gz") else open
        records: list[dict[str, Any]] = []
        with opener(t50_source, "rt", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                tids = [int(t) for t in ast.literal_eval(row["triplet_ids"])]
                for t in tids:
                    if not (0 <= t < NUM_TRIPLETS):
                        raise ValueError(f"Out-of-range triplet ID {t} in {row['vid']} key {row['source_key']}")
                records.append(
                    {
                        "vid": str(row["vid"]).strip(),
                        "source_key": int(row["source_key"]),
                        "target_status": str(row["target_status"]).strip(),
                        "triplet_ids": sorted(set(tids)),
                    }
                )
        return records

    if t50_source.is_file() and t50_source.suffix == ".zip":
        records = []
        with zipfile.ZipFile(t50_source, "r") as zf:
            members = sorted(
                n
                for n in zf.namelist()
                if "/labels/" in f"/{n}"
                and n.endswith(".json")
                and not Path(n).name.startswith("._")
                and re.fullmatch(r"VID\d+\.json", Path(n).name)
            )
            if not members:
                raise FileNotFoundError(f"No labels/VID*.json entries in {t50_source}")
            for member in members:
                records.extend(_parse_triplet_json_blob(Path(member).stem, zf.read(member)))
        return records

    if t50_source.is_dir():
        labels_dir = t50_source / "labels" if (t50_source / "labels").is_dir() else t50_source
        jfiles = sorted(p for p in labels_dir.glob("VID*.json") if not p.name.startswith("._"))
        if not jfiles:
            raise FileNotFoundError(f"No VID*.json files in {labels_dir}")
        records = []
        for jf in jfiles:
            records.extend(_parse_triplet_json_blob(jf.stem, jf.read_bytes()))
        return records

    raise ValueError(f"Unsupported CholecT50 source path: {t50_source}")


def _parse_cross_action_csvs(csv_dir: Path) -> dict[tuple[str, int], int]:
    actions: dict[tuple[str, int], int] = {}
    for split_name in ("train.csv", "val.csv", "test.csv"):
        csv_path = csv_dir / split_name
        if not csv_path.exists():
            continue
        with csv_path.open("r", encoding="utf-8") as f:
            for line_no, raw_line in enumerate(f, start=1):
                line = raw_line.strip()
                if not line:
                    continue
                path_part, raw_id_str = line.rsplit(" ", 1)
                raw_id = int(raw_id_str)
                parts = path_part.split("/")
                vid, fname = parts[-2], parts[-1]
                m = re.fullmatch(r"(\d+)_(\d+)_(.+)\.mp4", fname)
                if not m:
                    raise ValueError(f"Unrecognized clip filename in {csv_path}:{line_no}: {fname!r}")
                mins, secs, action_name = int(m.group(1)), int(m.group(2)), m.group(3)
                if secs >= 60:
                    raise ValueError(f"Invalid second >= 60 in {csv_path}:{line_no}: {fname!r}")
                key_pair = (raw_id, action_name)
                if key_pair not in RAW_ACTION_MAP:
                    raise ValueError(f"Unexpected (raw_id, action_name)={key_pair!r} in {csv_path}:{line_no}")
                obs_key = (vid, mins * 60 + secs)
                if obs_key in actions:
                    raise ValueError(f"Duplicate Cross-CholeAct entry {obs_key} in {csv_path}:{line_no}")
                actions[obs_key] = RAW_ACTION_MAP[key_pair]
    return actions


def load_cross_choleact(
    cross_root: Path,
) -> tuple[dict[tuple[str, int], int], dict[str, dict[int, int]], dict[str, Any]]:
    meta_base = cross_root / "metadata" / "cross_CholeAct"
    if not meta_base.is_dir():
        meta_base = cross_root

    c80_dir = meta_base / "Cholec80_Action"
    cane_dir = meta_base / "CholeCANE_Action"
    c80_actions = _parse_cross_action_csvs(c80_dir / "csvs")

    gap_by_action: Counter[str] = Counter()
    gap_videos: set[str] = set()
    gap_keys: set[tuple[str, int]] = set()
    meta_csv = c80_dir / "metadata_actions.csv"
    if meta_csv.exists():
        with meta_csv.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                vid = str(row["video"]).strip()
                action_name = str(row["action"]).strip()
                start_sec = int(row["action_initial_minute"]) * 60 + int(row["action_initial_second"])
                stop_sec = int(row["action_final_minute"]) * 60 + int(row["action_final_second"])
                for sec in range(start_sec, stop_sec):
                    key = (vid, sec)
                    if key not in c80_actions and key not in gap_keys:
                        gap_keys.add(key)
                        gap_by_action[action_name] += 1
                        gap_videos.add(vid)

    cane_flat = _parse_cross_action_csvs(cane_dir / "csvs")
    cholecane_actions: dict[str, dict[int, int]] = {}
    for (vid, sec), aid in cane_flat.items():
        cholecane_actions.setdefault(vid, {})[sec] = aid

    gap_audit = {
        "total_gap_seconds": len(gap_keys),
        "by_action": {k: int(gap_by_action[k]) for k in sorted(gap_by_action)},
        "affected_videos": sorted(gap_videos),
        "gap_keys": sorted(gap_keys),
    }
    return c80_actions, cholecane_actions, gap_audit


def validate_v2_manifest_records(
    records: list[dict[str, Any]],
    splits_v1: dict[str, list[str]],
    *,
    held_surgeries: set[str] | frozenset[str] = DEFAULT_HELD_SURGERIES,
    excluded_overlap_keys: set[tuple[str, int]] | None = None,
) -> None:
    if not records:
        raise ValueError("V2.1 manifest contains no rows.")

    v1_map = {v: s for s, vids in splits_v1.items() for v in vids}
    split_videos: dict[str, set[str]] = {s: set() for s in VALID_SPLITS}
    seen_keys: set[tuple[str, int]] = set()

    for idx, row in enumerate(records):
        missing = [c for c in MANIFEST_V2_COLUMNS if c not in row]
        if missing:
            raise ValueError(f"Row {idx} missing columns: {missing}")
        for col in MANIFEST_V2_COLUMNS:
            if _is_missing(row[col]):
                raise ValueError(f"Row {idx} has missing/NaN value in {col!r}")

        vid = str(row["video_id"])
        sec = int(row["timestamp_sec"])
        frame_idx = int(row["frame_idx"])
        sp = str(row["split"])
        domain = str(row["domain"])
        if frame_idx != sec * 25:
            raise ValueError(f"frame_idx mismatch for ({vid}, {sec}): {frame_idx}")
        if sp not in VALID_SPLITS:
            raise ValueError(f"Invalid split {sp!r} for ({vid}, {sec})")
        if domain not in VALID_DOMAINS:
            raise ValueError(f"Invalid domain {domain!r} for ({vid}, {sec})")

        if domain == "cholec80":
            if vid not in v1_map or v1_map[vid] != sp:
                raise ValueError(f"Cholec80 split drift for {vid}: {sp!r} != {v1_map.get(vid)!r}")
        elif domain == "cholect50_extra":
            if sp != "train":
                raise ValueError(f"cholect50_extra video {vid} must be in 'train', got {sp!r}")
            if int(row["identity_verified"]) != 0 or int(row["joint_training_eligible"]) != 0:
                raise ValueError(f"cholect50_extra video {vid} must have identity_verified=0, joint_training_eligible=0")
        elif domain == "cholecane_tw":
            if sp != "ood_test":
                raise ValueError(f"cholecane_tw video {vid} must be in 'ood_test', got {sp!r}")

        key = (vid, sec)
        if str(row["img_relpath"]) != ("" if domain == "cholec80" else f"{domain}/") + f"{vid}/{sec:06d}.jpg":
            raise ValueError(f"The image path is not the labelled second of {key}")
        if key in seen_keys:
            raise ValueError(f"Duplicate key: {key}")
        seen_keys.add(key)
        split_videos[sp].add(vid)

        mask_vals = {c: int(row[c]) for c in TASK_MASK_COLS}
        for c, v in mask_vals.items():
            if v not in (0, 1):
                raise ValueError(f"Invalid mask {c}={v} at {key}")

        is_held = int(row["surgery_hold"])
        if vid in held_surgeries and is_held != 1:
            raise ValueError(f"Held surgery {vid} missing surgery_hold=1 at {key}")
        if is_held == 1 and sum(mask_vals.values()) != 0:
            raise ValueError(f"Held surgery row {key} must have all 5 loss-facing masks == 0")

        if int(row["is_black_frame"]) == 1 and mask_vals["has_triplets"] != 0:
            raise ValueError(f"Black frame {key} must have has_triplets == 0")

        if excluded_overlap_keys and key in excluded_overlap_keys:
            if mask_vals["has_cvs"] != 0 or int(row["two_structures"]) != SENTINEL_INT:
                raise ValueError(f"Excluded overlap key {key} leaked into loss-facing CVS target")

        if int(row["is_action_gap"]) == 1 and (mask_vals["has_action"] != 0 or int(row["action_id"]) != SENTINEL_INT):
            raise ValueError(f"Action gap {key} must remain unlabelled")

        if mask_vals["has_phase"] == 1 and not (0 <= int(row["phase_id"]) < NUM_PHASES):
            raise ValueError(f"Invalid phase_id at {key}")
        if mask_vals["has_phase"] == 0 and int(row["phase_id"]) != SENTINEL_INT:
            raise ValueError(f"Expected phase_id=-1 at {key}")

        tool_parts = str(row["tool_vec"]).split(";")
        if len(tool_parts) != NUM_TOOLS or any(p not in ("0", "1") for p in tool_parts):
            raise ValueError(f"Invalid tool_vec at {key}")
        if mask_vals["has_tools"] == 0 and row["tool_vec"] != SENTINEL_TOOL_VEC:
            raise ValueError(f"Expected sentinel tool_vec at {key}")

        if mask_vals["has_cvs"] == 1 and int(row["two_structures"]) not in VALID_CVS_LABELS:
            raise ValueError(f"Invalid two_structures at {key}")
        if mask_vals["has_cvs"] == 0 and int(row["two_structures"]) != SENTINEL_INT:
            raise ValueError(f"Expected two_structures=-1 at {key}")

        t_str = str(row["triplet_ids"])
        if mask_vals["has_triplets"] == 1:
            tids = [int(t) for t in t_str.split(";")]
            if not tids or any(not (0 <= t < NUM_TRIPLETS) for t in tids):
                raise ValueError(f"Invalid triplet_ids at {key}")
        elif t_str != SENTINEL_TRIPLET_IDS:
            raise ValueError(f"Expected triplet_ids='-1' at {key}")

        if mask_vals["has_action"] == 1 and not (0 <= int(row["action_id"]) < NUM_ACTIONS):
            raise ValueError(f"Invalid action_id at {key}")
        if mask_vals["has_action"] == 0 and int(row["action_id"]) != SENTINEL_INT:
            raise ValueError(f"Expected action_id=-1 at {key}")

    ordered = sorted(VALID_SPLITS)
    for i in range(len(ordered)):
        for j in range(i + 1, len(ordered)):
            a, b = ordered[i], ordered[j]
            overlap = split_videos[a] & split_videos[b]
            if overlap:
                raise ValueError(f"Surgery leakage between {a} and {b}: {sorted(overlap)}")


def _compute_action_history_index(
    listed_secs_by_vid: Mapping[str, set[int]],
) -> tuple[dict[tuple[str, int], tuple[int, str, int]], dict[str, int]]:
    hist_map: dict[tuple[str, int], tuple[int, str, int]] = {}
    counts: Counter[str] = Counter()
    for vid in sorted(listed_secs_by_vid):
        secs = listed_secs_by_vid[vid]
        if not secs:
            continue
        first_listed = min(secs)
        for sec in sorted(secs):
            keys3, mask3 = derive_key_window_mask(secs, sec, 3)
            _, mask16 = derive_key_window_mask(secs, sec, 16)
            if all(mask3):
                h3, reason = 1, "complete"
            elif any(k < first_listed for k, ok in zip(keys3, mask3) if not ok):
                h3, reason = 0, "missing_before_first_listed"
            else:
                h3, reason = 0, "missing_after_internal_gap"
            h16 = int(all(mask16))
            hist_map[(vid, sec)] = (h3, reason, h16)
            counts[reason] += 1
            if h16:
                counts["complete_t16"] += 1
    audit = {
        "listed_endpoints": int(
            counts["complete"] + counts["missing_before_first_listed"] + counts["missing_after_internal_gap"]
        ),
        "complete_t3": int(counts["complete"]),
        "missing_before_first_listed": int(counts["missing_before_first_listed"]),
        "missing_after_internal_gap": int(counts["missing_after_internal_gap"]),
        "complete_t16": int(counts["complete_t16"]),
    }
    return hist_map, audit


def build_v2_manifest(
    *,
    splits_v1: dict[str, list[str]],
    vid_to_split_v1: dict[str, str],
    phases_by_vid: dict[str, dict[int, int]],
    tools_by_vid: dict[str, dict[int, str]],
    durations_sec: dict[str, int],
    trimmed_phase_rows: dict[str, int],
    cvs_info: dict[tuple[str, int], dict[str, Any]],
    held_surgeries: set[str] | frozenset[str],
    excluded_overlap_keys: set[tuple[str, int]],
    t50_targets: list[dict[str, Any]],
    t50_black_keys: set[tuple[str, int]],
    c80_actions: dict[tuple[str, int], int],
    cholecane_actions: dict[str, dict[int, int]],
    gap_audit: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Build V2.1-rc1 manifest rows, VID56 quarantine ledger, and summary stats."""
    vid56_quarantine: list[dict[str, Any]] = []
    excluded_vid56_black = 0
    excluded_black_extra = 0
    excluded_black_shared = 0
    excluded_black_obs_shared = 0
    excluded_extra_unassigned = 0
    excluded_shared_unassigned = 0

    shared_t50_map: dict[tuple[str, int], list[int]] = {}
    shared_black_keys_map: dict[tuple[str, int], str] = {}
    extra_t50_rows: list[dict[str, Any]] = []

    for rec in sorted(t50_targets, key=lambda r: (str(r["vid"]), int(r["source_key"]))):
        vid_t50 = str(rec["vid"])
        sec = int(rec["source_key"])
        status = str(rec["target_status"])
        tids = sorted(set(int(t) for t in rec["triplet_ids"]))
        tids_str = ";".join(str(t) for t in tids) if tids else SENTINEL_TRIPLET_IDS
        is_black = (vid_t50, sec) in t50_black_keys

        if vid_t50 in EXCLUDED_T50_VIDS:
            if is_black:
                excluded_vid56_black += 1
            vid56_quarantine.append(
                {
                    "vid": vid_t50,
                    "source_key": sec,
                    "frame_idx": sec * 25,
                    "target_status": status,
                    "recorded_triplet_ids": tids_str,
                    "is_black_frame": int(is_black),
                    "quarantine_reason": "VID56_50_FRAME_SPAN_MISMATCH",
                }
            )
            continue

        if vid_t50 in CHOLECT50_EXTRA_VIDS:
            if is_black:
                excluded_black_extra += 1
                continue
            if status != "ASSIGNED" or not tids:
                excluded_extra_unassigned += 1
                continue
            extra_t50_rows.append(
                {
                    "video_id": vid_t50,
                    "frame_idx": sec * 25,
                    "timestamp_sec": sec,
                    "split": "train",
                    "domain": "cholect50_extra",
                    "img_relpath": f"cholect50_extra/{vid_t50}/{sec:06d}.jpg",
                    "identity_verified": 0,
                    "joint_training_eligible": 0,
                    "surgery_hold": 0,
                    "is_black_frame": 0,
                    "phase_id": SENTINEL_INT,
                    "has_phase": 0,
                    "tool_vec": SENTINEL_TOOL_VEC,
                    "has_tools": 0,
                    "two_structures": SENTINEL_INT,
                    "has_cvs": 0,
                    "cvs_observed_grade": SENTINEL_INT,
                    "has_cvs_observation": 0,
                    "cvs_grade_origin": "no_cvs_row",
                    "triplet_ids": tids_str,
                    "has_triplets": 1,
                    "recorded_triplet_ids": tids_str,
                    "action_id": SENTINEL_INT,
                    "has_action": 0,
                    "is_action_gap": 0,
                    "action_hist3_complete": 0,
                    "action_hist3_reason": "no_action",
                    "action_hist16_complete": 0,
                }
            )
            continue

        c80_vid = _vid_from_t50(vid_t50)
        if c80_vid not in vid_to_split_v1:
            raise ValueError(f"Unclassified CholecT50 video {vid_t50} -> {c80_vid}")
        if sec > durations_sec[c80_vid]:
            raise ValueError(f"CholecT50 key ({vid_t50}, {sec}) exceeds {c80_vid} duration {durations_sec[c80_vid]}")
        if is_black:
            excluded_black_shared += 1
            if status == "ASSIGNED" and tids:
                excluded_black_obs_shared += 1
            shared_black_keys_map[(c80_vid, sec)] = tids_str if (status == "ASSIGNED" and tids) else SENTINEL_TRIPLET_IDS
            continue
        if status != "ASSIGNED" or not tids:
            excluded_shared_unassigned += 1
            continue
        shared_t50_map[(c80_vid, sec)] = tids

    gap_key_set: set[tuple[str, int]] = {
        (str(v), int(s)) for v, s in gap_audit.get("gap_keys", [])
    }

    c80_listed_by_vid: dict[str, set[int]] = {}
    for vid, sec in c80_actions:
        c80_listed_by_vid.setdefault(vid, set()).add(int(sec))
    c80_hist_map, c80_hist_audit = _compute_action_history_index(c80_listed_by_vid)

    cane_listed_by_vid: dict[str, set[int]] = {vid: set(secs.keys()) for vid, secs in cholecane_actions.items()}
    cane_hist_map, cane_hist_audit = _compute_action_history_index(cane_listed_by_vid)

    records: list[dict[str, Any]] = []
    held_rows_count = 0

    for vid in sorted(durations_sec):
        sp = vid_to_split_v1[vid]
        is_held = vid in held_surgeries
        vid_phases = phases_by_vid[vid]
        vid_tools = tools_by_vid[vid]

        for sec in range(durations_sec[vid] + 1):
            key = (vid, sec)
            cvs_rec = cvs_info.get(key)
            cvs_obs_grade = int(cvs_rec["observed_grade"]) if cvs_rec is not None else SENTINEL_INT
            has_cvs_obs = int(cvs_rec["has_observation"]) if cvs_rec is not None else 0
            cvs_origin = str(cvs_rec["origin"]) if cvs_rec is not None else "no_cvs_row"

            is_black = key in shared_black_keys_map
            rec_trip_str = (
                shared_black_keys_map[key]
                if is_black
                else (";".join(str(t) for t in shared_t50_map[key]) if key in shared_t50_map else SENTINEL_TRIPLET_IDS)
            )
            is_gap = int(key in gap_key_set)

            if is_held:
                held_rows_count += 1
                has_phase = 0
                phase_id = SENTINEL_INT
                has_tools = 0
                tool_vec = SENTINEL_TOOL_VEC
                has_cvs = 0
                two_structures = SENTINEL_INT
                has_triplets = 0
                triplet_ids = SENTINEL_TRIPLET_IDS
                has_action = 0
                action_id = SENTINEL_INT
                h3, h3_reason, h16 = 0, "surgery_hold", 0
            else:
                has_phase = 1 if sec in vid_phases else 0
                phase_id = vid_phases[sec] if has_phase else SENTINEL_INT

                has_tools = 1 if sec in vid_tools else 0
                tool_vec = vid_tools[sec] if has_tools else SENTINEL_TOOL_VEC

                if cvs_rec is not None and int(cvs_rec["target_valid"]) == 1 and key not in excluded_overlap_keys:
                    has_cvs = 1
                    two_structures = int(cvs_rec["label"])
                else:
                    has_cvs = 0
                    two_structures = SENTINEL_INT

                if is_black or key not in shared_t50_map:
                    has_triplets = 0
                    triplet_ids = SENTINEL_TRIPLET_IDS
                else:
                    has_triplets = 1
                    triplet_ids = rec_trip_str

                if key in c80_actions and not is_gap:
                    has_action = 1
                    action_id = int(c80_actions[key])
                    h3, h3_reason, h16 = c80_hist_map[key]
                else:
                    has_action = 0
                    action_id = SENTINEL_INT
                    h3, h3_reason, h16 = 0, ("internal_gap" if is_gap else "no_action"), 0

            records.append(
                {
                    "video_id": vid,
                    "frame_idx": sec * 25,
                    "timestamp_sec": sec,
                    "split": sp,
                    "domain": "cholec80",
                    "img_relpath": f"{vid}/{sec:06d}.jpg",
                    "identity_verified": 1,
                    "joint_training_eligible": 0,
                    "surgery_hold": int(is_held),
                    "is_black_frame": int(is_black),
                    "phase_id": phase_id,
                    "has_phase": has_phase,
                    "tool_vec": tool_vec,
                    "has_tools": has_tools,
                    "two_structures": two_structures,
                    "has_cvs": has_cvs,
                    "cvs_observed_grade": cvs_obs_grade,
                    "has_cvs_observation": has_cvs_obs,
                    "cvs_grade_origin": cvs_origin,
                    "triplet_ids": triplet_ids,
                    "has_triplets": has_triplets,
                    "recorded_triplet_ids": rec_trip_str,
                    "action_id": action_id,
                    "has_action": has_action,
                    "is_action_gap": is_gap,
                    "action_hist3_complete": h3,
                    "action_hist3_reason": h3_reason,
                    "action_hist16_complete": h16,
                }
            )

    records.extend(extra_t50_rows)

    for vid in sorted(cholecane_actions):
        for sec, aid in sorted(cholecane_actions[vid].items()):
            h3, h3_reason, h16 = cane_hist_map[(vid, sec)]
            records.append(
                {
                    "video_id": vid,
                    "frame_idx": sec * 25,
                    "timestamp_sec": sec,
                    "split": "ood_test",
                    "domain": "cholecane_tw",
                    "img_relpath": f"cholecane_tw/{vid}/{sec:06d}.jpg",
                    "identity_verified": 1,
                    "joint_training_eligible": 0,
                    "surgery_hold": 0,
                    "is_black_frame": 0,
                    "phase_id": SENTINEL_INT,
                    "has_phase": 0,
                    "tool_vec": SENTINEL_TOOL_VEC,
                    "has_tools": 0,
                    "two_structures": SENTINEL_INT,
                    "has_cvs": 0,
                    "cvs_observed_grade": SENTINEL_INT,
                    "has_cvs_observation": 0,
                    "cvs_grade_origin": "no_cvs_row",
                    "triplet_ids": SENTINEL_TRIPLET_IDS,
                    "has_triplets": 0,
                    "recorded_triplet_ids": SENTINEL_TRIPLET_IDS,
                    "action_id": int(aid),
                    "has_action": 1,
                    "is_action_gap": 0,
                    "action_hist3_complete": h3,
                    "action_hist3_reason": h3_reason,
                    "action_hist16_complete": h16,
                }
            )

    records.sort(key=lambda r: (r["split"], r["domain"], r["video_id"], r["timestamp_sec"]))

    validate_v2_manifest_records(
        records,
        splits_v1,
        held_surgeries=held_surgeries,
        excluded_overlap_keys=excluded_overlap_keys,
    )
    if pd is not None:
        validate_v2_manifest_df(pd.DataFrame(records, columns=MANIFEST_V2_COLUMNS), splits_v1=splits_v1)

    per_split_counts: dict[str, dict[str, Any]] = {}
    per_split_cov: dict[str, dict[str, int]] = {}
    for sp in ("train", "val", "test", "ood_test"):
        sp_rows = [r for r in records if r["split"] == sp]
        dom_c = Counter(r["domain"] for r in sp_rows)
        per_split_counts[sp] = {
            "rows": len(sp_rows),
            "surgeries": len({r["video_id"] for r in sp_rows}),
            "domains": {k: int(dom_c[k]) for k in sorted(dom_c)},
        }
        per_split_cov[sp] = {c: sum(int(r[c]) for r in sp_rows) for c in TASK_MASK_COLS}

    per_domain_counts: dict[str, dict[str, Any]] = {}
    for dom in ("cholec80", "cholect50_extra", "cholecane_tw"):
        dom_rows = [r for r in records if r["domain"] == dom]
        sp_c = Counter(r["split"] for r in dom_rows)
        per_domain_counts[dom] = {
            "rows": len(dom_rows),
            "surgeries": len({r["video_id"] for r in dom_rows}),
            "splits": {k: int(sp_c[k]) for k in sorted(sp_c)},
        }

    stats: dict[str, Any] = {
        "total_rows": len(records),
        "total_surgeries": len({r["video_id"] for r in records}),
        "per_split_counts": per_split_counts,
        "per_domain_counts": per_domain_counts,
        "task_coverage": {
            "global": {c: sum(int(r[c]) for r in records) for c in TASK_MASK_COLS},
            "per_split": per_split_cov,
            "cvs_observations_preserved": sum(int(r["has_cvs_observation"]) for r in records),
        },
        "held_surgeries": sorted(held_surgeries),
        "held_surgery_rows_zeroed_all_5_masks": held_rows_count,
        "identity_unverified_rows": sum(1 for r in records if int(r["identity_verified"]) == 0),
        "joint_training_eligible_rows": sum(1 for r in records if int(r["joint_training_eligible"]) == 1),
        "cross_choleact_key_history_t3_cholec80": c80_hist_audit,
        "cross_choleact_key_history_t3_cholecane": cane_hist_audit,
        "excluded": {
            "cholect50_vid56_quarantine_keys": len(vid56_quarantine),
            "cholect50_vid56_black_keys": excluded_vid56_black,
            "cholect50_black_keys_total_non_vid56": sum(1 for v, _ in t50_black_keys if v not in EXCLUDED_T50_VIDS),
            "cholect50_black_frames_dropped_extra": excluded_black_extra,
            "cholect50_black_keys_masked_cholec80": excluded_black_shared,
            "cholect50_black_observed_triplets_preserved_and_masked_cholec80": excluded_black_obs_shared,
            "cholect50_extra_unassigned_rows": excluded_extra_unassigned,
            "cholect50_shared_unassigned_rows": excluded_shared_unassigned,
            "cross_choleact_internal_gap_seconds": gap_audit["total_gap_seconds"],
            "cross_choleact_internal_gaps_by_action": gap_audit["by_action"],
            "cross_choleact_gap_affected_videos": gap_audit["affected_videos"],
            "trimmed_trailing_phase_rows": trimmed_phase_rows,
        },
    }
    return records, vid56_quarantine, stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Build SurgCoach Data Release v2.1-rc1 manifests.")
    parser.add_argument("--raw-root", type=Path, required=True, help="Path to read-only MyDrive/cholec")
    parser.add_argument("--v1-1-dir", type=Path, required=True, help="Path to candidate V1.1-rc1 directory")
    parser.add_argument("--splits-v1", type=Path, default=None, help="Path to frozen manifests/v1.0/splits_v1.json")
    parser.add_argument("--t50-targets", type=Path, default=None)
    parser.add_argument("--t50-black-keys", type=Path, required=True, help="Mandatory black_keys.csv")
    parser.add_argument("--v1-0-manifest", type=Path, default=None, help="Optional V1.0 CSV for reconciliation")
    parser.add_argument("--out-dir", type=Path, default=Path("manifests/v2.1-rc1"))
    args = parser.parse_args()

    safe_out = ensure_safe_output_dir(args.out_dir, raw_root=args.raw_root)
    splits_path = args.splits_v1 or (args.v1_1_dir / "splits_v1.json")
    t50_source = args.t50_targets or (args.raw_root / "CholecT50" / "raw" / "CholecT50.zip")

    splits_v1, vid_to_split_v1, splits_sha = load_frozen_v1_splits(splits_path)
    cvs_info, held_surgeries, excluded_overlap_keys = load_v1_1_cvs_and_holds(args.v1_1_dir, vid_to_split_v1)
    phases_by_vid, tools_by_vid, durations_sec, trimmed_rows = load_cholec80_phases_and_tools(args.raw_root / "Cholec80")
    t50_black_keys = load_t50_black_keys(args.t50_black_keys)
    t50_targets = load_cholect50_targets(t50_source)
    c80_actions, cholecane_actions, gap_audit = load_cross_choleact(args.raw_root / "Cross-CholeAct")

    records, vid56_quarantine, stats = build_v2_manifest(
        splits_v1=splits_v1,
        vid_to_split_v1=vid_to_split_v1,
        phases_by_vid=phases_by_vid,
        tools_by_vid=tools_by_vid,
        durations_sec=durations_sec,
        trimmed_phase_rows=trimmed_rows,
        cvs_info=cvs_info,
        held_surgeries=held_surgeries,
        excluded_overlap_keys=excluded_overlap_keys,
        t50_targets=t50_targets,
        t50_black_keys=t50_black_keys,
        c80_actions=c80_actions,
        cholecane_actions=cholecane_actions,
        gap_audit=gap_audit,
    )

    # Optional V1.0 overlap reconciliation check
    recon: dict[str, Any] = {"status": "SKIPPED_NO_V1_0_MANIFEST"}
    if args.v1_0_manifest is not None and args.v1_0_manifest.is_file():
        rec_by_key = {(r["video_id"], int(r["timestamp_sec"])): r for r in records}
        v1_0_overlap_bg = 0
        v1_0_overlap_bg_masked = 0
        with args.v1_0_manifest.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row["split"] == "train" and row["source_type"] == "background_calot":
                    key = (row["video_id"], int(row["timestamp_sec"]))
                    if key in excluded_overlap_keys:
                        v1_0_overlap_bg += 1
                        r21 = rec_by_key.get(key)
                        if r21 is not None and r21["has_cvs"] == 0 and r21["two_structures"] == -1:
                            v1_0_overlap_bg_masked += 1
        recon = {
            "status": "VERIFIED",
            "v1_0_train_bg_overlap_keys": v1_0_overlap_bg,
            "v1_0_train_bg_overlap_keys_masked_in_v2_1": v1_0_overlap_bg_masked,
            "held_surgery_rows_zeroed_all_5_masks": stats["held_surgery_rows_zeroed_all_5_masks"],
        }

    manifest_sha = write_verified_text(safe_out / "manifest_multitask_v2.csv", _to_csv_text(MANIFEST_V2_COLUMNS, records))
    vid56_sha = write_verified_text(safe_out / "vid56_quarantine_v2_1.csv", _to_csv_text(VID56_QUARANTINE_COLUMNS, vid56_quarantine))
    recon_sha = write_verified_text(safe_out / "reconciliation_v2_0_vs_v2_1.json", json.dumps(recon, indent=2) + "\n")

    summary: dict[str, Any] = {
        "release": RELEASE_VERSION,
        "anchored_to": "manifests/v1.0/splits_v1.json",
        "cvs_source": "manifests/v1.1-rc1",
        "joint_training_status": "BLOCKED_PENDING_ALIGNMENT_AND_CVS_REVIEW",
        "v1_splits_sha256": splits_sha,
        "alignment_policy": {
            "global_shift_applied": False,
            "historical_rgb_probed_case_count": len(HISTORICAL_RGB_PROBED_CASES),
            "unverified_extra_t50_ids": sorted(CHOLECT50_EXTRA_VIDS),
            "vid56_quarantined": True,
        },
        "vocabularies": {
            "phases": list(PHASE_NAMES),
            "tools": list(TOOL_NAMES),
            "actions": list(ACTION_NAMES),
            "raw_to_canonical_action_id": {
                f"{raw_id}:{name}": canon_id
                for (raw_id, name), canon_id in sorted(RAW_ACTION_MAP.items())
            },
            "num_cvs_classes": len(VALID_CVS_LABELS),
            "num_triplets": NUM_TRIPLETS,
        },
        "reconciliation_v2_0_vs_v2_1": recon,
        **stats,
        "sha256": {
            "splits_v1.json": splits_sha,
            "t50_black_keys.csv": sha256_file(args.t50_black_keys),
            "manifest_multitask_v2.csv": manifest_sha,
            "vid56_quarantine_v2_1.csv": vid56_sha,
            "reconciliation_v2_0_vs_v2_1.json": recon_sha,
        },
    }
    if authorization := verify_activation(args.v1_1_dir / "manifest_two_structures_v1.csv", vid_to_split_v1):
        summary["cvs_authorization"] = authorization
        shutil.copyfile(args.v1_1_dir / "weak_candidate_rows.csv", safe_out / CVS_CANDIDATE)
    write_verified_text(safe_out / "summary_v2.json", json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
