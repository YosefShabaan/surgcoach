"""Build SurgCoach Data Release v1.0 (Cholec80 + Cholec80-CVS only).

Generates:
  - manifests/v1.0/splits_v1.json (50 train / 14 val / 16 sealed test, stratified by grade-2 CVS)
  - manifests/v1.0/manifest_two_structures_v1.csv
  - manifests/v1.0/summary.json (exact counts, audit exclusions, SHA-256 hashes)

Supports both pandas/openpyxl (when installed, e.g. in Colab) and an equivalent
Python stdlib fallback so manifest generation is deterministic and bit-identical
even in offline environments without third-party data packages.
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping
import csv
import datetime
import hashlib
import json
import math
import numbers
import random
import re
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

try:
    import pandas as pd
except ImportError:  # pragma: no cover - exercised in offline environments
    pd = None  # type: ignore[assignment]

try:
    from surgcoach.data.two_structures import validate_manifest_df
except ImportError:
    try:
        from two_structures import validate_manifest_df
    except ImportError:  # pragma: no cover - exercised when pandas/numpy are absent
        validate_manifest_df = None  # type: ignore[assignment]

BACKGROUND_PHASES = {"CalotTriangleDissection", "ClippingCutting"}
MANIFEST_COLUMNS = (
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


def _is_missing(val: Any) -> bool:
    """Return True for None, NaN floats, or pandas NA values."""
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    if pd is not None:
        try:
            res = pd.isna(val)
            if isinstance(res, bool):
                return res
        except (TypeError, ValueError):
            pass
    return False


def _is_dataframe(obj: Any) -> bool:
    return pd is not None and isinstance(obj, pd.DataFrame)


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
    if _is_missing(val):
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, datetime.timedelta):
        sec = int(round(val.total_seconds()))
        return sec if sec >= 0 else None
    if isinstance(val, datetime.time):
        if excel_time_as_mmss and val.second == 0 and val.hour > 0:
            # Excel commonly stores "12:30" (12m 30s) as 12:30:00
            return val.hour * 60 + val.minute
        return val.hour * 3600 + val.minute * 60 + val.second
    if isinstance(val, numbers.Real):
        fval = float(val)
        if not math.isfinite(fval):
            return None
        return int(round(fval)) if fval >= 0 else None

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


def combine_min_sec(mins: Any, secs: Any) -> int | None:
    """Combine integer minute and second columns into total seconds, or None if invalid."""
    if _is_missing(mins) or _is_missing(secs):
        return None
    if isinstance(mins, bool) or isinstance(secs, bool):
        return None
    if not isinstance(mins, numbers.Real) or not isinstance(secs, numbers.Real):
        return None
    if not isinstance(mins, numbers.Integral):
        fmins = float(mins)
        if not math.isfinite(fmins) or not fmins.is_integer():
            return None
        m_int = int(fmins)
    else:
        m_int = int(mins)
    if not isinstance(secs, numbers.Integral):
        fsecs = float(secs)
        if not math.isfinite(fsecs) or not fsecs.is_integer():
            return None
        s_int = int(fsecs)
    else:
        s_int = int(secs)
    if m_int < 0 or s_int < 0 or s_int >= 60:
        return None
    return m_int * 60 + s_int


def _col_letters_to_index(col_letters: str) -> int:
    idx = 0
    for ch in col_letters:
        idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return idx - 1


def _parse_numeric_text(text: str) -> int | float:
    s = text.strip()
    if re.fullmatch(r"[+-]?\d+", s):
        return int(s)
    return float(s)


def _read_cvs_xlsx_stdlib(xlsx_path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    """Minimal stdlib reader for the first worksheet of an .xlsx file."""
    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(xlsx_path) as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.findall("s:si", ns):
                shared_strings.append("".join(t.text or "" for t in si.findall(".//s:t", ns)))

        sheet_root = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
        row_elems = sheet_root.findall(".//s:sheetData/s:row", ns)
        if not row_elems:
            return [], []

        def parse_row_cells(row_el: ET.Element) -> dict[int, Any]:
            parsed: dict[int, Any] = {}
            for cell in row_el.findall("s:c", ns):
                ref = cell.attrib.get("r", "")
                col_letters = "".join(ch for ch in ref if ch.isalpha())
                if not col_letters:
                    continue
                col_idx = _col_letters_to_index(col_letters)
                cell_type = cell.attrib.get("t", "n")
                v_el = cell.find("s:v", ns)
                if cell_type == "inlineStr":
                    val: Any = "".join(t.text or "" for t in cell.findall(".//s:t", ns))
                elif cell_type == "s":
                    val = shared_strings[int(v_el.text)] if v_el is not None and v_el.text is not None else None
                elif cell_type == "str":
                    val = v_el.text if v_el is not None else None
                elif cell_type == "b":
                    val = bool(int(v_el.text)) if v_el is not None and v_el.text is not None else None
                else:
                    val = _parse_numeric_text(v_el.text) if v_el is not None and v_el.text is not None else None
                parsed[col_idx] = val
            return parsed

        header_cells = parse_row_cells(row_elems[0])
        if not header_cells:
            return [], []
        n_cols = max(header_cells) + 1
        columns = [
            str(header_cells[i]).strip() if i in header_cells and header_cells[i] is not None else f"Unnamed: {i}"
            for i in range(n_cols)
        ]

        records: list[dict[str, Any]] = []
        for row_el in row_elems[1:]:
            row_cells = parse_row_cells(row_el)
            if not row_cells or all(v is None for v in row_cells.values()):
                continue
            records.append({columns[i]: row_cells.get(i) for i in range(n_cols)})
        return columns, records


def read_cvs_xlsx(xlsx_path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    """Read Cholec80-CVS Excel workbook using pandas/openpyxl when available, else stdlib."""
    if pd is not None:
        try:
            raw_cvs = pd.read_excel(xlsx_path)
            return [str(c) for c in raw_cvs.columns], raw_cvs.to_dict("records")
        except ImportError:
            pass
    return _read_cvs_xlsx_stdlib(xlsx_path)


def _format_video_id(raw_val: Any) -> str:
    if isinstance(raw_val, numbers.Real) and not isinstance(raw_val, bool):
        if isinstance(raw_val, numbers.Integral) or float(raw_val).is_integer():
            return f"video{int(raw_val):02d}"
    m = re.search(r"\d+", str(raw_val))
    if not m:
        raise ValueError(f"Could not extract numeric video id from {raw_val!r}")
    return f"video{int(m.group()):02d}"


def normalize_cvs_records(
    columns: list[str],
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Normalize Cholec80-CVS rows to {video_id, start_sec, end_sec, two_structures}.

    Handles the official cholec80-CVS.xlsx split minute/second columns:
      initial_minute, initial_second, final_minute, final_second
    as well as single-column clock workbooks containing start/initial and end/final columns.
    """
    col_map = {str(c).lower().strip(): str(c) for c in columns}
    vid_col = next(col_map[k] for k in col_map if "video" in k)
    ts_col = next(col_map[k] for k in col_map if "two" in k and "struct" in k)

    split_time_cols = {"initial_minute", "initial_second", "final_minute", "final_second"}
    use_split_time = split_time_cols <= set(col_map)

    if not use_split_time:
        start_col = next(col_map[k] for k in col_map if "start" in k or "initial" in k)
        end_col = next(col_map[k] for k in col_map if "end" in k or "final" in k)

    normalized: list[dict[str, Any]] = []
    for row in records:
        if use_split_time:
            start_sec: Any = combine_min_sec(
                row.get(col_map["initial_minute"]),
                row.get(col_map["initial_second"]),
            )
            end_sec: Any = combine_min_sec(
                row.get(col_map["final_minute"]),
                row.get(col_map["final_second"]),
            )
        else:
            start_sec = row.get(start_col)
            end_sec = row.get(end_col)

        normalized.append(
            {
                "video_id": _format_video_id(row.get(vid_col)),
                "start_sec": start_sec,
                "end_sec": end_sec,
                "two_structures": row.get(ts_col),
            }
        )
    return normalized


def normalize_cvs_df(raw_cvs: Any) -> Any:
    """Normalize a raw Cholec80-CVS DataFrame into canonical columns."""
    norm_records = normalize_cvs_records([str(c) for c in raw_cvs.columns], raw_cvs.to_dict("records"))
    if pd is not None:
        return pd.DataFrame(
            norm_records,
            columns=["video_id", "start_sec", "end_sec", "two_structures"],
        )
    return norm_records


def read_phase_tsv(phase_path: Path) -> list[tuple[int, str]]:
    """Read a Cholec80 tab-separated phase annotation file into (frame, phase) pairs."""
    rows: list[tuple[int, str]] = []
    with phase_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for r in reader:
            rows.append((int(r["Frame"]), str(r["Phase"])))
    return rows


def trim_trailing_phase_row(phase_df: Any, n_video_frames: int) -> tuple[Any, int]:
    """Un-quarantine off-by-one trailing phase rows (e.g. video15, video37)."""
    if len(phase_df) == n_video_frames + 1:
        if _is_dataframe(phase_df):
            return phase_df.iloc[:-1].copy(), 1
        return list(phase_df[:-1]), 1
    return phase_df, 0


def build_stratified_splits(
    video_ids: list[str],
    grade2_videos: set[str] | Mapping[str, int],
    train_n: int = 50,
    val_n: int = 14,
    test_n: int = 16,
    seed: int = 42,
) -> dict[str, list[str]]:
    """Deterministic surgery-level stratified split balancing surgery and grade-2 frame counts."""
    unique_vids = sorted(set(video_ids))
    unique_set = set(unique_vids)
    if len(unique_vids) != train_n + val_n + test_n:
        raise ValueError(
            f"Expected {train_n + val_n + test_n} videos, got {len(unique_vids)}."
        )

    if isinstance(grade2_videos, Mapping):
        counts = {
            v: int(c) for v, c in grade2_videos.items() if v in unique_set and int(c) > 0
        }
    else:
        counts = {v: 1 for v in unique_vids if v in grade2_videos}

    rng = random.Random(seed)
    pos = sorted(counts.keys())
    neg = sorted(v for v in unique_vids if v not in counts)
    rng.shuffle(pos)
    pos.sort(key=lambda v: counts[v], reverse=True)
    rng.shuffle(neg)

    quotas = {"train": train_n, "val": val_n, "test": test_n}
    total = len(unique_vids)
    pos_val = min(val_n, round(len(pos) * val_n / total))
    pos_test = min(test_n, round(len(pos) * test_n / total))
    pos_train = len(pos) - pos_val - pos_test
    if pos_train > train_n:
        excess = pos_train - train_n
        pos_train = train_n
        add_test = min(excess, test_n - pos_test)
        pos_test += add_test
        pos_val += excess - add_test
    elif pos_train < 0:
        deficit = -pos_train
        pos_train = 0
        take_test = min(deficit, pos_test)
        pos_test -= take_test
        pos_val -= deficit - take_test
    pos_quotas = {"train": pos_train, "val": pos_val, "test": pos_test}

    total_g2_frames = sum(counts.values())
    frame_targets = {
        s: total_g2_frames * quotas[s] / total for s in ("train", "val", "test")
    }

    assigned: dict[str, list[str]] = {"train": [], "val": [], "test": []}
    cur_frames: dict[str, int] = {"train": 0, "val": 0, "test": 0}

    for v in pos:
        eligible = [s for s in ("train", "val", "test") if len(assigned[s]) < pos_quotas[s]]
        best = min(
            eligible,
            key=lambda s: (
                cur_frames[s] / frame_targets[s] if frame_targets[s] > 0 else 0.0,
                -(pos_quotas[s] - len(assigned[s])),
                s,
            ),
        )
        assigned[best].append(v)
        cur_frames[best] += counts[v]

    idx = 0
    for s in ("val", "test", "train"):
        need = quotas[s] - len(assigned[s])
        assigned[s].extend(neg[idx : idx + need])
        idx += need

    train_set = assigned["train"]
    val_set = assigned["val"]
    test_set = assigned["test"]

    assert len(train_set) == train_n and len(val_set) == val_n and len(test_set) == test_n
    assert not (set(train_set) & set(val_set))
    assert not (set(train_set) & set(test_set))
    assert not (set(val_set) & set(test_set))

    return {s: sorted(vids) for s, vids in assigned.items()}


def expand_cvs_records(
    records: list[dict[str, Any]],
    video_durations_sec: dict[str, int],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Expand valid non-overlapping Cholec80-CVS interval dicts to 1 FPS records."""
    audit = {"invalid_clock": 0, "out_of_bounds": 0, "overlaps_excluded": 0, "accepted_rows": 0}
    valid_intervals: list[dict[str, Any]] = []

    for row in records:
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
        raw_label = row["two_structures"]
        if _is_missing(raw_label) or isinstance(raw_label, bool):
            audit["invalid_clock"] += 1
            continue
        try:
            label = int(raw_label)
        except (TypeError, ValueError):
            audit["invalid_clock"] += 1
            continue
        if label not in VALID_LABELS:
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

    return expanded, audit


def expand_cvs_intervals(
    cvs_df: Any,
    video_durations_sec: dict[str, int],
) -> tuple[Any, dict[str, int]]:
    """Expand valid non-overlapping Cholec80-CVS intervals to 1 FPS rows."""
    is_df = _is_dataframe(cvs_df)
    records = cvs_df.to_dict("records") if is_df else list(cvs_df)
    expanded, audit = expand_cvs_records(records, video_durations_sec)
    if is_df:
        return pd.DataFrame(expanded), audit
    return expanded, audit


def _iter_phase_rows(phase_data: Any) -> list[tuple[int, str]]:
    if _is_dataframe(phase_data):
        return [
            (int(f), str(p))
            for f, p in zip(phase_data["Frame"].tolist(), phase_data["Phase"].tolist())
        ]
    return [(int(f), str(p)) for f, p in phase_data]


def sample_background_records(
    expanded_records: list[dict[str, Any]],
    phase_by_video: dict[str, Any],
    ratio_per_positive: float = 1.0,
    min_per_video: int = 30,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Sample 1 FPS non-CVS background frames from Calot/Clipping phases as label=0."""
    rng = random.Random(seed)
    occupied: dict[str, set[int]] = {}
    pos_counts: dict[str, int] = {}
    for row in expanded_records:
        vid = str(row["video_id"])
        occupied.setdefault(vid, set()).add(int(row["timestamp_sec"]))
        if int(row["label"]) > 0:
            pos_counts[vid] = pos_counts.get(vid, 0) + 1

    bg_rows: list[dict[str, Any]] = []
    for vid, phase_data in sorted(phase_by_video.items()):
        cand_secs = sorted(
            {
                frame // 25
                for frame, phase in _iter_phase_rows(phase_data)
                if frame % 25 == 0 and phase in BACKGROUND_PHASES
            }
            - occupied.get(vid, set())
        )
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
    return bg_rows


def sample_background_frames(
    expanded_df: Any,
    phase_by_video: dict[str, Any],
    ratio_per_positive: float = 1.0,
    min_per_video: int = 30,
    seed: int = 42,
) -> Any:
    """Sample 1 FPS non-CVS background frames from Calot/Clipping phases as label=0."""
    is_df = _is_dataframe(expanded_df)
    expanded_records = expanded_df.to_dict("records") if is_df else list(expanded_df)
    bg_rows = sample_background_records(
        expanded_records,
        phase_by_video,
        ratio_per_positive=ratio_per_positive,
        min_per_video=min_per_video,
        seed=seed,
    )
    if is_df:
        return pd.DataFrame(bg_rows)
    return bg_rows


def validate_manifest_records(records: list[dict[str, Any]]) -> None:
    """Stdlib equivalent of two_structures.validate_manifest_df."""
    if not records:
        raise ValueError("Manifest contains no rows.")

    for row in records:
        missing = [c for c in MANIFEST_COLUMNS if c not in row]
        if missing:
            raise ValueError(f"Manifest missing required columns: {missing}")
        if any(_is_missing(row[c]) or row[c] == "" for c in MANIFEST_COLUMNS):
            raise ValueError("Manifest contains NaN or empty values in required columns.")

    labels = {row["label"] for row in records}
    bad_labels = labels - VALID_LABELS
    if bad_labels:
        raise ValueError(f"Invalid labels found: {bad_labels}. Expected subset of {VALID_LABELS}.")

    splits = {row["split"] for row in records}
    bad_splits = splits - VALID_SPLITS
    if bad_splits:
        raise ValueError(f"Invalid splits found: {bad_splits}.")

    split_videos: dict[str, set[str]] = {s: set() for s in VALID_SPLITS}
    for row in records:
        split_videos[str(row["split"])].add(str(row["video_id"]))

    for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
        overlap = split_videos[a] & split_videos[b]
        if overlap:
            raise ValueError(f"Surgery leakage between {a} and {b}: {sorted(overlap)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build SurgCoach Data Release v1.0 manifests.")
    parser.add_argument("--raw-root", type=Path, required=True, help="Path to read-only MyDrive/cholec")
    parser.add_argument("--out-dir", type=Path, default=Path("manifests/v1.0"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    cholec80_dir = args.raw_root / "Cholec80"
    xlsx_candidates = [
        p
        for p in sorted((args.raw_root / "Cholec80-CVS").glob("*.xlsx"))
        if not p.name.startswith("~$")
    ]
    if not xlsx_candidates:
        raise FileNotFoundError(f"No .xlsx file found in {args.raw_root / 'Cholec80-CVS'}")
    cvs_xlsx = xlsx_candidates[0]

    phase_dir = cholec80_dir / "phase_annotations"
    video_ids = sorted(p.stem.replace("-phase", "") for p in phase_dir.glob("video*-phase.txt"))

    phase_by_video: dict[str, list[tuple[int, str]]] = {}
    durations_sec: dict[str, int] = {}
    trimmed_videos: dict[str, int] = {}
    for vid in video_ids:
        rows = read_phase_tsv(phase_dir / f"{vid}-phase.txt")
        # Cholec80 videos have 25*N+1 frames (0..25*N), so a normal phase file has
        # len(rows) % 25 == 1. video15 and video37 carry one extra trailing row
        # (len(rows) % 25 == 2, last frame index % 25 == 1).
        if vid in {"video15", "video37"} and len(rows) % 25 == 2 and rows[-1][0] % 25 == 1:
            rows, trimmed = trim_trailing_phase_row(rows, len(rows) - 1)
            if trimmed:
                trimmed_videos[vid] = trimmed
        phase_by_video[vid] = rows
        durations_sec[vid] = max(f for f, _ in rows) // 25

    columns, raw_records = read_cvs_xlsx(cvs_xlsx)
    norm_records = normalize_cvs_records(columns, raw_records)

    expanded_records, audit = expand_cvs_records(norm_records, durations_sec)
    grade2_frame_counts = Counter(
        str(r["video_id"]) for r in expanded_records if int(r["label"]) == 2
    )

    splits = build_stratified_splits(video_ids, grade2_frame_counts, seed=args.seed)
    vid_to_split = {v: s for s, vids in splits.items() for v in vids}

    bg_records = sample_background_records(expanded_records, phase_by_video, seed=args.seed)
    full_records = [
        {
            "video_id": str(r["video_id"]),
            "frame_idx": int(r["frame_idx"]),
            "timestamp_sec": int(r["timestamp_sec"]),
            "split": vid_to_split[str(r["video_id"])],
            "label": int(r["label"]),
            "source_type": str(r["source_type"]),
            "img_relpath": str(r["img_relpath"]),
        }
        for r in (expanded_records + bg_records)
    ]
    full_records.sort(key=lambda r: (r["split"], r["video_id"], r["timestamp_sec"]))

    validate_manifest_records(full_records)
    if pd is not None and validate_manifest_df is not None:
        validate_manifest_df(pd.DataFrame(full_records, columns=MANIFEST_COLUMNS))

    splits_path = args.out_dir / "splits_v1.json"
    manifest_path = args.out_dir / "manifest_two_structures_v1.csv"
    summary_path = args.out_dir / "summary.json"

    splits_path.write_text(json.dumps(splits, indent=2), encoding="utf-8")
    with manifest_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(full_records)

    label_counts = Counter(r["label"] for r in full_records)
    source_counts = Counter(r["source_type"] for r in full_records)
    per_split_labels: dict[str, dict[int, int]] = {}
    for sp in ("train", "val", "test"):
        sp_counts = Counter(r["label"] for r in full_records if r["split"] == sp)
        per_split_labels[sp] = {int(k): int(sp_counts[k]) for k in sorted(sp_counts)}

    summary = {
        "release": "v1.0",
        "seed": args.seed,
        "split_counts": {k: len(v) for k, v in splits.items()},
        "trimmed_trailing_phase_rows": trimmed_videos,
        "cvs_audit": audit,
        "total_manifest_rows": len(full_records),
        "label_distribution": {int(k): int(label_counts[k]) for k in sorted(label_counts)},
        "per_split_label_distribution": per_split_labels,
        "source_type_distribution": {str(k): int(v) for k, v in source_counts.most_common()},
        "sha256": {
            "splits_v1.json": sha256_file(splits_path),
            "manifest_two_structures_v1.csv": sha256_file(manifest_path),
        },
    }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
