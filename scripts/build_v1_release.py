"""Build SurgCoach Data Release v1.0 (Cholec80 + Cholec80-CVS only).

Generates:
  - manifests/v1.0/splits_v1.json (50 train / 14 val / 16 sealed test, stratified by grade-2 CVS)
  - manifests/v1.0/manifest_two_structures_v1.csv
  - manifests/v1.0/summary.json (exact counts, audit exclusions, SHA-256 hashes)
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import random
import re
from pathlib import Path
from typing import Any

import pandas as pd

try:
    from surgcoach.data.two_structures import validate_manifest_df
except ImportError:
    from two_structures import validate_manifest_df

BACKGROUND_PHASES = {"CalotTriangleDissection", "ClippingCutting"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_clock_to_sec(val: Any, excel_time_as_mmss: bool = True) -> int | None:
    """Parse MM:SS, HH:MM:SS, datetime.time, datetime.timedelta, or numeric seconds.

    Note: openpyxl often parses Excel 'MM:SS' cells as datetime.time(MM, SS, 0) when
    entered without a leading 00: hour. When `excel_time_as_mmss=True` and second==0
    for a datetime.time object, we interpret (hour, minute) as (minutes, seconds).
    """
    if pd.isna(val):
        return None
    if isinstance(val, datetime.timedelta):
        sec = int(round(val.total_seconds()))
        return sec if sec >= 0 else None
    if isinstance(val, datetime.time):
        if excel_time_as_mmss and val.second == 0 and val.hour > 0:
            # Excel commonly stores "12:30" (12m 30s) as 12:30:00
            return val.hour * 60 + val.minute
        return val.hour * 3600 + val.minute * 60 + val.second
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return int(round(val)) if val >= 0 else None

    s = str(val).strip()
    m = re.fullmatch(r"(\d+):(\d{1,2})(?::(\d{1,2}))?", s)
    if not m:
        return None
    a, b, c = m.groups()
    if c is None:
        mins, secs = int(a), int(b)
        if secs >= 60:
            return None
        return mins * 60 + secs
    hrs, mins, secs = int(a), int(b), int(c)
    if mins >= 60 or secs >= 60:
        return None
    return hrs * 3600 + mins * 60 + secs


def trim_trailing_phase_row(phase_df: pd.DataFrame, n_video_frames: int) -> tuple[pd.DataFrame, int]:
    """Un-quarantine off-by-one trailing phase rows (e.g. video15, video37)."""
    if len(phase_df) == n_video_frames + 1:
        return phase_df.iloc[:-1].copy(), 1
    return phase_df, 0


def build_stratified_splits(
    video_ids: list[str],
    grade2_videos: set[str],
    train_n: int = 50,
    val_n: int = 14,
    test_n: int = 16,
    seed: int = 42,
) -> dict[str, list[str]]:
    """Deterministic surgery-level stratified split balancing grade-2 CVS surgeries."""
    unique_vids = sorted(set(video_ids))
    if len(unique_vids) != train_n + val_n + test_n:
        raise ValueError(
            f"Expected {train_n + val_n + test_n} videos, got {len(unique_vids)}."
        )

    rng = random.Random(seed)
    pos = sorted(v for v in unique_vids if v in grade2_videos)
    neg = sorted(v for v in unique_vids if v not in grade2_videos)
    rng.shuffle(pos)
    rng.shuffle(neg)

    total = len(unique_vids)
    pos_val = round(len(pos) * val_n / total)
    pos_test = round(len(pos) * test_n / total)

    val_set = pos[:pos_val] + neg[: val_n - pos_val]
    test_set = pos[pos_val : pos_val + pos_test] + neg[val_n - pos_val : val_n - pos_val + (test_n - pos_test)]
    train_set = pos[pos_val + pos_test :] + neg[val_n - pos_val + (test_n - pos_test) :]

    assert len(train_set) == train_n and len(val_set) == val_n and len(test_set) == test_n
    assert not (set(train_set) & set(val_set))
    assert not (set(train_set) & set(test_set))
    assert not (set(val_set) & set(test_set))

    return {
        "train": sorted(train_set),
        "val": sorted(val_set),
        "test": sorted(test_set),
    }


def expand_cvs_intervals(
    cvs_df: pd.DataFrame,
    video_durations_sec: dict[str, int],
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Expand valid non-overlapping Cholec80-CVS intervals to 1 FPS rows."""
    audit = {"invalid_clock": 0, "out_of_bounds": 0, "overlaps_excluded": 0, "accepted_rows": 0}
    valid_intervals: list[dict[str, Any]] = []

    for row in cvs_df.to_dict("records"):
        vid = str(row["video_id"])
        s = parse_clock_to_sec(row["start_sec"])
        e = parse_clock_to_sec(row["end_sec"])
        if s is None or e is None or e < s:
            audit["invalid_clock"] += 1
            continue
        max_sec = video_durations_sec.get(vid)
        if max_sec is not None and e > max_sec:
            audit["out_of_bounds"] += 1
            continue
        try:
            label = int(row["two_structures"])
        except (TypeError, ValueError):
            audit["invalid_clock"] += 1
            continue
        if label not in (0, 1, 2):
            audit["invalid_clock"] += 1
            continue
        valid_intervals.append({"video_id": vid, "start_sec": s, "end_sec": e, "label": label})

    by_vid: dict[str, list[dict[str, Any]]] = {}
    for iv in valid_intervals:
        by_vid.setdefault(iv["video_id"], []).append(iv)

    expanded: list[dict[str, Any]] = []
    for vid, ivs in sorted(by_vid.items()):
        sec_counts: dict[int, int] = {}
        for iv in ivs:
            for sec in range(iv["start_sec"], iv["end_sec"] + 1):
                sec_counts[sec] = sec_counts.get(sec, 0) + 1

        for iv in ivs:
            if any(sec_counts[sec] > 1 for sec in range(iv["start_sec"], iv["end_sec"] + 1)):
                audit["overlaps_excluded"] += 1
                continue
            audit["accepted_rows"] += 1
            src_type = "explicit_cvs" if iv["label"] > 0 else "explicit_zero"
            for sec in range(iv["start_sec"], iv["end_sec"] + 1):
                expanded.append(
                    {
                        "video_id": vid,
                        "frame_idx": sec * 25,
                        "timestamp_sec": sec,
                        "label": iv["label"],
                        "source_type": src_type,
                        "img_relpath": f"{vid}/{sec:06d}.jpg",
                    }
                )

    return pd.DataFrame(expanded), audit


def sample_background_frames(
    expanded_df: pd.DataFrame,
    phase_by_video: dict[str, pd.DataFrame],
    ratio_per_positive: float = 1.0,
    min_per_video: int = 30,
    seed: int = 42,
) -> pd.DataFrame:
    """Sample 1 FPS non-CVS background frames from Calot/Clipping phases as label=0."""
    rng = random.Random(seed)
    occupied: dict[str, set[int]] = {}
    pos_counts: dict[str, int] = {}
    if not expanded_df.empty:
        for vid, grp in expanded_df.groupby("video_id"):
            occupied[str(vid)] = set(grp["timestamp_sec"].astype(int).tolist())
            pos_counts[str(vid)] = int((grp["label"] > 0).sum())

    bg_rows: list[dict[str, Any]] = []
    for vid, pdf in sorted(phase_by_video.items()):
        cand = pdf.loc[(pdf["Frame"] % 25 == 0) & (pdf["Phase"].isin(BACKGROUND_PHASES)), "Frame"]
        cand_secs = sorted({int(f) // 25 for f in cand.tolist()} - occupied.get(vid, set()))
        if not cand_secs:
            continue
        target = max(min_per_video, int(round(pos_counts.get(vid, 0) * ratio_per_positive)))
        chosen = sorted(rng.sample(cand_secs, min(target, len(cand_secs))))
        for sec in chosen:
            bg_rows.append(
                {
                    "video_id": vid,
                    "frame_idx": sec * 25,
                    "timestamp_sec": sec,
                    "label": 0,
                    "source_type": "background_calot",
                    "img_relpath": f"{vid}/{sec:06d}.jpg",
                }
            )
    return pd.DataFrame(bg_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build SurgCoach Data Release v1.0 manifests.")
    parser.add_argument("--raw-root", type=Path, required=True, help="Path to read-only MyDrive/cholec")
    parser.add_argument("--out-dir", type=Path, default=Path("manifests/v1.0"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    cholec80_dir = args.raw_root / "Cholec80"
    cvs_xlsx = next((args.raw_root / "Cholec80-CVS").glob("*.xlsx"))

    phase_dir = cholec80_dir / "phase_annotations"
    video_ids = sorted(p.stem.replace("-phase", "") for p in phase_dir.glob("video*-phase.txt"))

    phase_by_video: dict[str, pd.DataFrame] = {}
    durations_sec: dict[str, int] = {}
    trimmed_videos: dict[str, int] = {}
    for vid in video_ids:
        pdf = pd.read_csv(phase_dir / f"{vid}-phase.txt", sep="\t")
        if vid in {"video15", "video37"} and len(pdf) % 25 == 1:
            pdf = pdf.iloc[:-1].copy()
            trimmed_videos[vid] = 1
        phase_by_video[vid] = pdf
        durations_sec[vid] = int(pdf["Frame"].max()) // 25

    raw_cvs = pd.read_excel(cvs_xlsx)
    col_map = {str(c).lower().strip(): c for c in raw_cvs.columns}
    vid_col = next(col_map[k] for k in col_map if "video" in k)
    start_col = next(col_map[k] for k in col_map if "start" in k or "initial" in k)
    end_col = next(col_map[k] for k in col_map if "end" in k or "final" in k)
    ts_col = next(col_map[k] for k in col_map if "two" in k and "struct" in k)

    norm_cvs = pd.DataFrame(
        {
            "video_id": raw_cvs[vid_col].apply(
                lambda x: "video{:02d}".format(int(re.search(r"\d+", str(x)).group()))
            ),
            "start_sec": raw_cvs[start_col],
            "end_sec": raw_cvs[end_col],
            "two_structures": raw_cvs[ts_col],
        }
    )

    expanded_df, audit = expand_cvs_intervals(norm_cvs, durations_sec)
    grade2_videos = set(expanded_df.loc[expanded_df["label"] == 2, "video_id"].unique())

    splits = build_stratified_splits(video_ids, grade2_videos, seed=args.seed)
    vid_to_split = {v: s for s, vids in splits.items() for v in vids}

    bg_df = sample_background_frames(expanded_df, phase_by_video, seed=args.seed)
    full_df = pd.concat([expanded_df, bg_df], ignore_index=True)
    full_df["split"] = full_df["video_id"].map(vid_to_split)
    full_df = full_df[
        ["video_id", "frame_idx", "timestamp_sec", "split", "label", "source_type", "img_relpath"]
    ].sort_values(["split", "video_id", "timestamp_sec"]).reset_index(drop=True)

    validate_manifest_df(full_df)

    splits_path = args.out_dir / "splits_v1.json"
    manifest_path = args.out_dir / "manifest_two_structures_v1.csv"
    summary_path = args.out_dir / "summary.json"

    splits_path.write_text(json.dumps(splits, indent=2), encoding="utf-8")
    full_df.to_csv(manifest_path, index=False)

    summary = {
        "release": "v1.0",
        "seed": args.seed,
        "split_counts": {k: len(v) for k, v in splits.items()},
        "trimmed_trailing_phase_rows": trimmed_videos,
        "cvs_audit": audit,
        "total_manifest_rows": len(full_df),
        "label_distribution": {int(k): int(v) for k, v in full_df["label"].value_counts().sort_index().items()},
        "source_type_distribution": {str(k): int(v) for k, v in full_df["source_type"].value_counts().items()},
        "sha256": {
            "splits_v1.json": sha256_file(splits_path),
            "manifest_two_structures_v1.csv": sha256_file(manifest_path),
        },
    }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
