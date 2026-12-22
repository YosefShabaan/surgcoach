"""Build SurgCoach Data Release v2.0 (Multi-task Student AI manifest).

Combines at 1 FPS anchored strictly to frozen manifests/v1.0/splits_v1.json:
  - Cholec80 phases (7 classes) + tools (7 binary instruments)
  - SurgCoach V1.0 Two Structures CVS (0/1/2)
  - CholecT50 triplets (100 classes; excludes VID56 and masks/drops black RGB frames)
  - Cross-CholeAct actions (7 canonical classes; Cholec80 anchored to V1 splits,
    81 unlisted internal gap seconds excluded, 30 CholeCANE-Action Taiwan surgeries
    routed strictly to split="ood_test", domain="cholecane_tw")
  - Non-Cholec80 CholecT50 surgeries (VID92/96/103/110/111) routed strictly to
    split="train", domain="cholect50_extra".

Outputs:
  - manifests/v2.0/manifest_multitask_v2.csv
  - manifests/v2.0/summary_v2.json

Uses Python 3.12 stdlib with optional pandas validation when installed.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any
import zipfile

try:
    import pandas as pd
except ImportError:  # pragma: no cover - exercised in offline environments
    pd = None  # type: ignore[assignment]

try:
    from surgcoach.data.multitask_v2 import validate_v2_manifest_df
except ImportError:
    try:
        from multitask_v2 import validate_v2_manifest_df
    except ImportError:  # pragma: no cover - exercised when pandas/numpy are absent
        validate_v2_manifest_df = None  # type: ignore[assignment]

MANIFEST_V2_COLUMNS = (
    "video_id",
    "frame_idx",
    "timestamp_sec",
    "split",
    "domain",
    "img_relpath",
    "phase_id",
    "has_phase",
    "tool_vec",
    "has_tools",
    "two_structures",
    "has_cvs",
    "triplet_ids",
    "has_triplets",
    "action_id",
    "has_action",
)

PHASE_NAMES = (
    "Preparation",
    "CalotTriangleDissection",
    "ClippingCutting",
    "GallbladderDissection",
    "GallbladderPackaging",
    "CleaningCoagulation",
    "GallbladderRetraction",
)
PHASE_TO_ID = {name: idx for idx, name in enumerate(PHASE_NAMES)}

TOOL_NAMES = (
    "Grasper",
    "Bipolar",
    "Hook",
    "Scissors",
    "Clipper",
    "Irrigator",
    "SpecimenBag",
)

ACTION_NAMES = (
    "Dissecting",
    "Exposing",
    "Cutting",
    "Suctioning_Irrigating",
    "Coagulating",
    "Clipping_Unclipping",
    "Idle",
)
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
VALID_SPLITS = {"train", "val", "test", "ood_test"}
VALID_DOMAINS = {"cholec80", "cholect50_extra", "cholecane_tw"}
VALID_CVS_LABELS = {0, 1, 2}
NUM_TRIPLETS = 100

SENTINEL_INT = -1
SENTINEL_TOOL_VEC = "0;0;0;0;0;0;0"
SENTINEL_TRIPLET_IDS = "-1"
_NULL_TOKENS = {"", "nan", "none", "null", "na", "n/a"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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


def load_frozen_v1_splits(splits_json: Path) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Load and validate frozen V1 surgery-level splits (train/val/test)."""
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
    return splits, seen


def load_v1_cvs_labels(
    manifest_v1_csv: Path,
    vid_to_split: dict[str, str],
) -> dict[tuple[str, int], int]:
    """Load Two Structures (0/1/2) labels from V1 manifest and verify split parity."""
    cvs_labels: dict[tuple[str, int], int] = {}
    with manifest_v1_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            vid = str(row["video_id"]).strip()
            sec = int(row["timestamp_sec"])
            sp = str(row["split"]).strip()
            label = int(row["label"])
            if vid not in vid_to_split or vid_to_split[vid] != sp:
                raise ValueError(
                    f"V1 manifest split mismatch for {vid}: {sp!r} != {vid_to_split.get(vid)!r}"
                )
            if label not in VALID_CVS_LABELS:
                raise ValueError(f"Invalid V1 CVS label {label} for ({vid}, {sec})")
            key = (vid, sec)
            if key in cvs_labels:
                raise ValueError(f"Duplicate V1 CVS key: {key}")
            cvs_labels[key] = label
    return cvs_labels


def load_cholec80_phases_and_tools(
    cholec80_dir: Path,
) -> tuple[dict[str, dict[int, int]], dict[str, dict[int, str]], dict[str, int], dict[str, int]]:
    """Load Cholec80 1 FPS phase IDs (0..6) and 7-tool binary vectors ('0;1;...')."""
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
            reader = csv.DictReader(f, delimiter="\t")
            for r in reader:
                frame_val = r.get("Frame")
                phase_val = r.get("Phase")
                if frame_val is None or phase_val is None:
                    continue
                raw_rows.append((int(frame_val.strip()), phase_val.strip()))

        # Cholec80 videos have 25*N+1 frames; video15/video37 carry 1 extra trailing row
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
            if reader.fieldnames is None:
                raise ValueError(f"Empty tool annotation file: {tfile}")
            cleaned_fields = [name.strip() for name in reader.fieldnames if name and name.strip()]
            expected_fields = ["Frame", *TOOL_NAMES]
            if cleaned_fields != expected_fields:
                raise ValueError(
                    f"Unexpected tool columns in {tfile}: {cleaned_fields} != {expected_fields}"
                )
            for r in reader:
                if not r or not r.get("Frame"):
                    continue
                frame_idx = int(r["Frame"].strip())
                if frame_idx % 25 != 0:
                    continue
                sec = frame_idx // 25
                bits: list[str] = []
                for tool_name in TOOL_NAMES:
                    raw_bit = r[tool_name].strip()
                    if raw_bit not in {"0", "1"}:
                        raise ValueError(
                            f"Non-binary tool value {raw_bit!r} for {tool_name} in {tfile} frame {frame_idx}"
                        )
                    bits.append(raw_bit)
                vid_tools[sec] = ";".join(bits)
        tools_by_vid[vid] = vid_tools

    return phases_by_vid, tools_by_vid, durations_sec, trimmed_videos


def load_t50_black_keys(black_keys_csv: Path | None) -> set[tuple[str, int]]:
    """Load (vid, source_key) pairs flagged as fully black RGB frames in CholecT50."""
    if black_keys_csv is None:
        return set()
    keys: set[tuple[str, int]] = set()
    with black_keys_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            keys.add((str(row["vid"]).strip(), int(row["source_key"])))
    return keys


def _parse_triplet_json_blob(vid: str, blob: bytes) -> list[dict[str, Any]]:
    data = json.loads(blob.decode("utf-8"))
    annotations = data.get("annotations", data)
    out: list[dict[str, Any]] = []
    for raw_key in sorted(annotations.keys(), key=lambda k: int(k)):
        sec = int(raw_key)
        instances = annotations[raw_key]
        tids: set[int] = set()
        for vec in instances:
            if not isinstance(vec, list) or not vec:
                continue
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
    """Load CholecT50 frame-level triplet targets from report CSV/CSV.GZ, ZIP, or labels dir."""
    if not t50_source.exists():
        raise FileNotFoundError(f"CholecT50 source not found: {t50_source}")

    if t50_source.is_file() and (t50_source.name.endswith(".csv.gz") or t50_source.suffix == ".csv"):
        opener = gzip.open if t50_source.name.endswith(".gz") else open
        records: list[dict[str, Any]] = []
        with opener(t50_source, "rt", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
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
            label_members = sorted(
                name
                for name in zf.namelist()
                if "/labels/" in f"/{name}"
                and name.endswith(".json")
                and not Path(name).name.startswith("._")
                and re.fullmatch(r"VID\d+\.json", Path(name).name)
            )
            if not label_members:
                raise FileNotFoundError(f"No labels/VID*.json entries found in {t50_source}")
            for member in label_members:
                vid = Path(member).stem
                records.extend(_parse_triplet_json_blob(vid, zf.read(member)))
        return records

    if t50_source.is_dir():
        labels_dir = t50_source / "labels" if (t50_source / "labels").is_dir() else t50_source
        json_files = sorted(
            p for p in labels_dir.glob("VID*.json") if not p.name.startswith("._")
        )
        if not json_files:
            raise FileNotFoundError(f"No VID*.json files found in {labels_dir}")
        records = []
        for jf in json_files:
            records.extend(_parse_triplet_json_blob(jf.stem, jf.read_bytes()))
        return records

    raise ValueError(f"Unsupported CholecT50 source path: {t50_source}")


def _parse_cross_action_csvs(csv_dir: Path) -> dict[tuple[str, int], int]:
    """Parse Cross-CholeAct {train,val,test}.csv into {(video_id, sec): canonical_action_id}."""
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
                vid = parts[-2]
                fname = parts[-1]
                m = re.fullmatch(r"(\d+)_(\d+)_(.+)\.mp4", fname)
                if not m:
                    raise ValueError(f"Unrecognized clip filename in {csv_path}:{line_no}: {fname!r}")
                mins, secs, action_name = int(m.group(1)), int(m.group(2)), m.group(3)
                if secs >= 60:
                    raise ValueError(f"Invalid second >= 60 in {csv_path}:{line_no}: {fname!r}")
                key_pair = (raw_id, action_name)
                if key_pair not in RAW_ACTION_MAP:
                    raise ValueError(
                        f"Unexpected (raw_id, action_name)={key_pair!r} in {csv_path}:{line_no}"
                    )
                sec = mins * 60 + secs
                obs_key = (vid, sec)
                if obs_key in actions:
                    raise ValueError(f"Duplicate Cross-CholeAct entry {obs_key} in {csv_path}:{line_no}")
                actions[obs_key] = RAW_ACTION_MAP[key_pair]
    return actions


def load_cross_choleact(
    cross_root: Path,
) -> tuple[dict[tuple[str, int], int], dict[str, dict[int, int]], dict[str, Any]]:
    """Load Cross-CholeAct Cholec80 and CholeCANE action labels plus Cholec80 gap audit."""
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
            reader = csv.DictReader(f)
            for row in reader:
                vid = str(row["video"]).strip()
                action_name = str(row["action"]).strip()
                start_sec = int(row["action_initial_minute"]) * 60 + int(row["action_initial_second"])
                stop_sec = int(row["action_final_minute"]) * 60 + int(row["action_final_second"])
                for sec in range(start_sec, stop_sec):
                    key = (vid, sec)
                    if key not in c80_actions:
                        if key not in gap_keys:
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
    }
    return c80_actions, cholecane_actions, gap_audit


def validate_v2_manifest_records(
    records: list[dict[str, Any]],
    splits_v1: dict[str, list[str]],
) -> None:
    """Validate V2 multi-task manifest schema, masks, split anchoring, and zero leakage."""
    if not records:
        raise ValueError("V2 manifest contains no rows.")

    v1_vid_to_split = {v: s for s, vids in splits_v1.items() for v in vids}
    split_videos: dict[str, set[str]] = {s: set() for s in VALID_SPLITS}
    seen_keys: set[tuple[str, int]] = set()

    for idx, row in enumerate(records):
        missing = [c for c in MANIFEST_V2_COLUMNS if c not in row]
        if missing:
            raise ValueError(f"Row {idx} missing required columns: {missing}")
        for col in MANIFEST_V2_COLUMNS:
            if _is_missing(row[col]):
                raise ValueError(f"Row {idx} has missing/NaN value in column {col!r}")

        vid = str(row["video_id"])
        frame_idx = int(row["frame_idx"])
        sec = int(row["timestamp_sec"])
        sp = str(row["split"])
        domain = str(row["domain"])
        if frame_idx != sec * 25:
            raise ValueError(f"frame_idx mismatch for ({vid}, {sec}): {frame_idx}")
        if sp not in VALID_SPLITS:
            raise ValueError(f"Invalid split {sp!r} for ({vid}, {sec})")
        if domain not in VALID_DOMAINS:
            raise ValueError(f"Invalid domain {domain!r} for ({vid}, {sec})")

        if domain == "cholec80":
            if vid not in v1_vid_to_split or v1_vid_to_split[vid] != sp:
                raise ValueError(
                    f"Cholec80 split drift for {vid}: {sp!r} != frozen V1 {v1_vid_to_split.get(vid)!r}"
                )
        elif domain == "cholect50_extra":
            if sp != "train":
                raise ValueError(f"cholect50_extra video {vid} must be in 'train', got {sp!r}")
        elif domain == "cholecane_tw":
            if sp != "ood_test":
                raise ValueError(f"cholecane_tw video {vid} must be in 'ood_test', got {sp!r}")

        key = (vid, sec)
        if key in seen_keys:
            raise ValueError(f"Duplicate (video_id, timestamp_sec): {key}")
        seen_keys.add(key)
        split_videos[sp].add(vid)

        has_phase = int(row["has_phase"])
        has_tools = int(row["has_tools"])
        has_cvs = int(row["has_cvs"])
        has_triplets = int(row["has_triplets"])
        has_action = int(row["has_action"])
        for flag_name, flag_val in (
            ("has_phase", has_phase),
            ("has_tools", has_tools),
            ("has_cvs", has_cvs),
            ("has_triplets", has_triplets),
            ("has_action", has_action),
        ):
            if flag_val not in (0, 1):
                raise ValueError(f"Invalid mask {flag_name}={flag_val} for {key}")
        if has_phase + has_tools + has_cvs + has_triplets + has_action < 1:
            raise ValueError(f"Row {key} has zero task supervision flags.")

        phase_id = int(row["phase_id"])
        if has_phase == 1 and not (0 <= phase_id < len(PHASE_NAMES)):
            raise ValueError(f"Invalid phase_id={phase_id} for {key}")
        if has_phase == 0 and phase_id != SENTINEL_INT:
            raise ValueError(f"Expected sentinel phase_id=-1 when has_phase=0 for {key}")

        tool_parts = str(row["tool_vec"]).split(";")
        if len(tool_parts) != len(TOOL_NAMES) or any(p not in ("0", "1") for p in tool_parts):
            raise ValueError(f"Invalid tool_vec={row['tool_vec']!r} for {key}")
        if has_tools == 0 and row["tool_vec"] != SENTINEL_TOOL_VEC:
            raise ValueError(f"Expected sentinel tool_vec when has_tools=0 for {key}")

        two_struct = int(row["two_structures"])
        if has_cvs == 1 and two_struct not in VALID_CVS_LABELS:
            raise ValueError(f"Invalid two_structures={two_struct} for {key}")
        if has_cvs == 0 and two_struct != SENTINEL_INT:
            raise ValueError(f"Expected sentinel two_structures=-1 when has_cvs=0 for {key}")

        trip_str = str(row["triplet_ids"])
        if has_triplets == 1:
            tids = [int(t) for t in trip_str.split(";")]
            if not tids or any(not (0 <= t < NUM_TRIPLETS) for t in tids):
                raise ValueError(f"Invalid triplet_ids={trip_str!r} for {key}")
        else:
            if trip_str != SENTINEL_TRIPLET_IDS:
                raise ValueError(f"Expected sentinel triplet_ids='-1' when has_triplets=0 for {key}")

        action_id = int(row["action_id"])
        if has_action == 1 and not (0 <= action_id < len(ACTION_NAMES)):
            raise ValueError(f"Invalid action_id={action_id} for {key}")
        if has_action == 0 and action_id != SENTINEL_INT:
            raise ValueError(f"Expected sentinel action_id=-1 when has_action=0 for {key}")

    all_splits = tuple(sorted(VALID_SPLITS))
    for i in range(len(all_splits)):
        for j in range(i + 1, len(all_splits)):
            a, b = all_splits[i], all_splits[j]
            overlap = split_videos[a] & split_videos[b]
            if overlap:
                raise ValueError(f"Surgery leakage between {a} and {b}: {sorted(overlap)}")


def build_v2_manifest(
    *,
    splits_v1: dict[str, list[str]],
    vid_to_split_v1: dict[str, str],
    phases_by_vid: dict[str, dict[int, int]],
    tools_by_vid: dict[str, dict[int, str]],
    durations_sec: dict[str, int],
    trimmed_phase_rows: dict[str, int],
    cvs_labels: dict[tuple[str, int], int],
    t50_targets: list[dict[str, Any]],
    t50_black_keys: set[tuple[str, int]],
    c80_actions: dict[tuple[str, int], int],
    cholecane_actions: dict[str, dict[int, int]],
    gap_audit: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Assemble and validate V2 multi-task manifest records and aggregate summary stats."""
    excluded_vid56_rows = 0
    excluded_vid56_black = sum(1 for v, _ in t50_black_keys if v in EXCLUDED_T50_VIDS)
    excluded_black_non_vid56 = sum(1 for v, _ in t50_black_keys if v not in EXCLUDED_T50_VIDS)
    excluded_black_extra = 0
    excluded_black_shared = 0
    excluded_black_obs_shared = 0
    excluded_extra_unassigned = 0
    excluded_shared_unassigned = 0

    shared_t50_map: dict[tuple[str, int], list[int]] = {}
    extra_t50_rows: list[dict[str, Any]] = []

    for rec in t50_targets:
        vid_t50 = str(rec["vid"])
        sec = int(rec["source_key"])
        status = str(rec["target_status"])
        tids = [int(t) for t in rec["triplet_ids"]]

        if vid_t50 in EXCLUDED_T50_VIDS:
            excluded_vid56_rows += 1
            continue

        is_black = (vid_t50, sec) in t50_black_keys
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
                    "phase_id": SENTINEL_INT,
                    "has_phase": 0,
                    "tool_vec": SENTINEL_TOOL_VEC,
                    "has_tools": 0,
                    "two_structures": SENTINEL_INT,
                    "has_cvs": 0,
                    "triplet_ids": ";".join(str(t) for t in sorted(set(tids))),
                    "has_triplets": 1,
                    "action_id": SENTINEL_INT,
                    "has_action": 0,
                }
            )
            continue

        c80_vid = _vid_from_t50(vid_t50)
        if c80_vid not in vid_to_split_v1:
            raise ValueError(
                f"Unclassified CholecT50 video {vid_t50} -> {c80_vid} not in frozen V1 splits"
            )
        if sec > durations_sec[c80_vid]:
            raise ValueError(
                f"CholecT50 key ({vid_t50}, {sec}) exceeds {c80_vid} duration {durations_sec[c80_vid]}"
            )
        if is_black:
            excluded_black_shared += 1
            if status == "ASSIGNED" and tids:
                excluded_black_obs_shared += 1
            continue
        if status != "ASSIGNED" or not tids:
            excluded_shared_unassigned += 1
            continue
        shared_t50_map[(c80_vid, sec)] = sorted(set(tids))

    records: list[dict[str, Any]] = []

    # 1. Cholec80 backbone (80 surgeries, strictly anchored to frozen splits_v1.json)
    for vid in sorted(durations_sec):
        sp = vid_to_split_v1[vid]
        vid_phases = phases_by_vid[vid]
        vid_tools = tools_by_vid[vid]
        for sec in range(durations_sec[vid] + 1):
            has_phase = 1 if sec in vid_phases else 0
            phase_id = vid_phases[sec] if has_phase else SENTINEL_INT

            has_tools = 1 if sec in vid_tools else 0
            tool_vec = vid_tools[sec] if has_tools else SENTINEL_TOOL_VEC

            key = (vid, sec)
            has_cvs = 1 if key in cvs_labels else 0
            two_structures = cvs_labels[key] if has_cvs else SENTINEL_INT

            has_triplets = 1 if key in shared_t50_map else 0
            triplet_ids = ";".join(str(t) for t in shared_t50_map[key]) if has_triplets else SENTINEL_TRIPLET_IDS

            has_action = 1 if key in c80_actions else 0
            action_id = c80_actions[key] if has_action else SENTINEL_INT

            records.append(
                {
                    "video_id": vid,
                    "frame_idx": sec * 25,
                    "timestamp_sec": sec,
                    "split": sp,
                    "domain": "cholec80",
                    "img_relpath": f"{vid}/{sec:06d}.jpg",
                    "phase_id": phase_id,
                    "has_phase": has_phase,
                    "tool_vec": tool_vec,
                    "has_tools": has_tools,
                    "two_structures": two_structures,
                    "has_cvs": has_cvs,
                    "triplet_ids": triplet_ids,
                    "has_triplets": has_triplets,
                    "action_id": action_id,
                    "has_action": has_action,
                }
            )

    # 2. Extra non-Cholec80 CholecT50 videos -> strictly train
    records.extend(extra_t50_rows)

    # 3. CholeCANE-Action Taiwan surgeries -> strictly ood_test
    for vid in sorted(cholecane_actions):
        for sec, aid in sorted(cholecane_actions[vid].items()):
            records.append(
                {
                    "video_id": vid,
                    "frame_idx": sec * 25,
                    "timestamp_sec": sec,
                    "split": "ood_test",
                    "domain": "cholecane_tw",
                    "img_relpath": f"cholecane_tw/{vid}/{sec:06d}.jpg",
                    "phase_id": SENTINEL_INT,
                    "has_phase": 0,
                    "tool_vec": SENTINEL_TOOL_VEC,
                    "has_tools": 0,
                    "two_structures": SENTINEL_INT,
                    "has_cvs": 0,
                    "triplet_ids": SENTINEL_TRIPLET_IDS,
                    "has_triplets": 0,
                    "action_id": int(aid),
                    "has_action": 1,
                }
            )

    records.sort(key=lambda r: (r["split"], r["domain"], r["video_id"], r["timestamp_sec"]))

    validate_v2_manifest_records(records, splits_v1)
    if pd is not None and validate_v2_manifest_df is not None:
        validate_v2_manifest_df(pd.DataFrame(records, columns=MANIFEST_V2_COLUMNS), splits_v1=splits_v1)

    task_flags = ("has_phase", "has_tools", "has_cvs", "has_triplets", "has_action")
    per_split_counts: dict[str, dict[str, Any]] = {}
    per_split_task_coverage: dict[str, dict[str, int]] = {}
    for sp in ("train", "val", "test", "ood_test"):
        sp_rows = [r for r in records if r["split"] == sp]
        sp_vids = {r["video_id"] for r in sp_rows}
        sp_domains = Counter(r["domain"] for r in sp_rows)
        per_split_counts[sp] = {
            "rows": len(sp_rows),
            "surgeries": len(sp_vids),
            "domains": {k: int(sp_domains[k]) for k in sorted(sp_domains)},
        }
        per_split_task_coverage[sp] = {
            flag: sum(int(r[flag]) for r in sp_rows) for flag in task_flags
        }

    per_domain_counts: dict[str, dict[str, Any]] = {}
    for dom in ("cholec80", "cholect50_extra", "cholecane_tw"):
        dom_rows = [r for r in records if r["domain"] == dom]
        dom_vids = {r["video_id"] for r in dom_rows}
        dom_splits = Counter(r["split"] for r in dom_rows)
        per_domain_counts[dom] = {
            "rows": len(dom_rows),
            "surgeries": len(dom_vids),
            "splits": {k: int(dom_splits[k]) for k in sorted(dom_splits)},
        }

    stats: dict[str, Any] = {
        "total_rows": len(records),
        "total_surgeries": len({r["video_id"] for r in records}),
        "per_split_counts": per_split_counts,
        "per_domain_counts": per_domain_counts,
        "task_coverage": {
            "global": {flag: sum(int(r[flag]) for r in records) for flag in task_flags},
            "per_split": per_split_task_coverage,
        },
        "excluded": {
            "cholect50_vid56_rows": excluded_vid56_rows,
            "cholect50_vid56_black_keys": excluded_vid56_black,
            "cholect50_black_keys_total_non_vid56": excluded_black_non_vid56,
            "cholect50_black_frames_dropped_extra": excluded_black_extra,
            "cholect50_black_keys_masked_cholec80": excluded_black_shared,
            "cholect50_black_observed_triplets_masked_cholec80": excluded_black_obs_shared,
            "cholect50_extra_unassigned_rows": excluded_extra_unassigned,
            "cholect50_shared_unassigned_rows": excluded_shared_unassigned,
            "cross_choleact_internal_gap_seconds": gap_audit["total_gap_seconds"],
            "cross_choleact_internal_gaps_by_action": gap_audit["by_action"],
            "cross_choleact_gap_affected_videos": gap_audit["affected_videos"],
            "trimmed_trailing_phase_rows": trimmed_phase_rows,
        },
    }
    return records, stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Build SurgCoach Data Release v2.0 manifests.")
    parser.add_argument("--raw-root", type=Path, required=True, help="Path to read-only MyDrive/cholec")
    parser.add_argument(
        "--v1-dir",
        type=Path,
        required=True,
        help="Path to frozen manifests/v1.0 containing splits_v1.json and manifest_two_structures_v1.csv",
    )
    parser.add_argument(
        "--t50-targets",
        type=Path,
        default=None,
        help="Path to frame_targets.csv.gz, CholecT50.zip, or labels dir (defaults to <raw-root>/CholecT50/raw/CholecT50.zip)",
    )
    parser.add_argument(
        "--t50-black-keys",
        type=Path,
        default=None,
        help="Optional path to t50_black_keys_*/black_keys.csv",
    )
    parser.add_argument("--out-dir", type=Path, default=Path("manifests/v2.0"))
    args = parser.parse_args()

    splits_path = args.v1_dir / "splits_v1.json"
    manifest_v1_path = args.v1_dir / "manifest_two_structures_v1.csv"
    t50_source = args.t50_targets or (args.raw_root / "CholecT50" / "raw" / "CholecT50.zip")

    splits_v1, vid_to_split_v1 = load_frozen_v1_splits(splits_path)
    cvs_labels = load_v1_cvs_labels(manifest_v1_path, vid_to_split_v1)
    phases_by_vid, tools_by_vid, durations_sec, trimmed_rows = load_cholec80_phases_and_tools(
        args.raw_root / "Cholec80"
    )
    t50_black_keys = load_t50_black_keys(args.t50_black_keys)
    t50_targets = load_cholect50_targets(t50_source)
    c80_actions, cholecane_actions, gap_audit = load_cross_choleact(
        args.raw_root / "Cross-CholeAct"
    )

    records, stats = build_v2_manifest(
        splits_v1=splits_v1,
        vid_to_split_v1=vid_to_split_v1,
        phases_by_vid=phases_by_vid,
        tools_by_vid=tools_by_vid,
        durations_sec=durations_sec,
        trimmed_phase_rows=trimmed_rows,
        cvs_labels=cvs_labels,
        t50_targets=t50_targets,
        t50_black_keys=t50_black_keys,
        c80_actions=c80_actions,
        cholecane_actions=cholecane_actions,
        gap_audit=gap_audit,
    )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest_v2_path = args.out_dir / "manifest_multitask_v2.csv"
    summary_v2_path = args.out_dir / "summary_v2.json"

    with manifest_v2_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_V2_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)

    v1_splits_sha = sha256_file(splits_path)
    summary: dict[str, Any] = {
        "release": "v2.0",
        "anchored_to": "manifests/v1.0/splits_v1.json",
        "v1_splits_sha256": v1_splits_sha,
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
        **stats,
        "sha256": {
            "splits_v1.json": v1_splits_sha,
            "manifest_multitask_v2.csv": sha256_file(manifest_v2_path),
        },
    }
    summary_v2_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
