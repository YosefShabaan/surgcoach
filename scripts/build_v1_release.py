"""Build SurgCoach Data Release v1.1-rc1 (Two Structures, Cholec80 + Cholec80-CVS only).

Key repairs over v1.0:
  - Consumes frozen `manifests/v1.0/splits_v1.json` as an immutable input and verifies
    its approved SHA-256 digest (never recomputes or overwrites splits in normal rebuilds).
  - Protects raw roots and frozen release folders (`v1.0`, `v2.0`, `v3.0`) against writes
    and refuses to overwrite differing outputs.
  - Preserves complete workbook provenance (`sheet`, physical `excel_row`, all 3 CVS
    criterion scores, raw clock fields, parsed seconds, source SHA-256).
  - Builds the background exclusion map BEFORE filtering accepted rows, so overlapping
    intervals, skipped all-zero rows, and recordings with unlocatable clock holds or
    surgery holds can never leak into `background_calot`.
  - Preserves `video15` and `video37` surgery holds explicitly (0 active supervision or
    evaluation eligibility while keeping all 80 surgeries in `surgery_decisions_v1_1.csv`).
  - Separates observed grades from target validity, training eligibility, and evaluation
    eligibility; explicitly distinguishes `explicit_cvs`, `explicit_zero`,
    `all_zero_skipped`, `background_calot`, `excluded_overlap`, `invalid_clock`, and
    `surgery_hold`. Emits `BLOCKED_PENDING_BOUNDARY_AND_VISIBILITY_REVIEW` when zero
    an acceptance record activates them (`scripts/build_v1_weak_candidate.py`).
  - Hardens the stdlib XLSX reader to require valid OOXML structure (`xl/workbook.xml`
    and `xl/worksheets/sheet1.xml`) and never swallows corruption errors.
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping
import csv
import datetime
import io
import json
import math
import numbers
from pathlib import Path
import random
import re
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

try:
    import pandas as pd
except ImportError:  # pragma: no cover - exercised in offline environments
    pd = None  # type: ignore[assignment]

try:
    from surgcoach.data.io_safety import (
        ensure_safe_output_dir,
        sha256_file,
        write_verified_text,
    )
    from surgcoach.data.two_structures import (
        V1_1_REQUIRED_COLUMNS,
        validate_manifest_df,
        validate_manifest_records_v1,
    )
except ImportError:  # pragma: no cover
    from src.surgcoach.data.io_safety import (
        ensure_safe_output_dir,
        sha256_file,
        write_verified_text,
    )
    from src.surgcoach.data.two_structures import (
        V1_1_REQUIRED_COLUMNS,
        validate_manifest_df,
        validate_manifest_records_v1,
    )

RELEASE_VERSION = "v1.1-rc1"
APPROVED_SPLITS_V1_SHA256 = "a28ef4212881240a9c1bad0a66b92ebb83e1498adfa9b6517405440287ea2764"
EXPECTED_WORKBOOK_SHA256 = "db257831b3967e3b5da96f3a2eb4481cc8b64737c3b2aff6f00b8b93a7a92b7d"
BACKGROUND_PHASES = frozenset({"CalotTriangleDissection", "ClippingCutting"})
INTERVAL_CONVENTION_CANDIDATE = "inclusive_integer_second_audit_legacy_frame_cap_reported"

DEFAULT_HELD_SURGERIES: dict[str, str] = {
    "video15": "UNMATCHED_TRAILING_PHASE_ROW_UNCERTAIN_TRANSITIONS",
    "video37": "UNMATCHED_TRAILING_PHASE_ROW_UNCERTAIN_TRANSITIONS",
}

MANIFEST_COLUMNS = V1_1_REQUIRED_COLUMNS
SEGMENT_LEDGER_COLUMNS = (
    "segment_id",
    "video_id",
    "project_split",
    "sheet",
    "excel_row",
    "raw_initial_minute",
    "raw_initial_second",
    "raw_final_minute",
    "raw_final_second",
    "start_sec",
    "end_sec",
    "two_structures",
    "cystic_plate",
    "hepatocystic_triangle",
    "total_score",
    "clock_valid",
    "disposition",
    "review_state",
    "exclusion_reason",
    "other_clock_issue_in_video",
    "clip_start_frame",
    "legacy_author_first_frame",
    "legacy_author_stop_exclusive",
    "visibility_assessability",
    "target_valid",
    "training_eligible",
    "evaluation_eligible",
    "source_sha256",
)
SURGERY_DECISION_COLUMNS = (
    "video_id",
    "project_split",
    "held_surgery",
    "hold_reason",
    "bg_sampling_restricted",
    "bg_restriction_reason",
    "duration_sec",
    "phase_rows_trimmed",
    "source_segments",
    "clock_hold_segments",
    "overlap_hold_segments",
    "all_zero_skipped_segments",
    "explicit_zero_segments",
    "explicit_cvs_segments",
    "approved_segments",
    "manifest_rows",
    "eligible_rows",
)
CONTESTED_SECONDS_COLUMNS = (
    "video_id",
    "project_split",
    "timestamp_sec",
    "frame_idx",
    "contributing_segment_ids",
    "contributing_excel_rows",
    "contributing_two_structures_grades",
    "contributing_total_scores",
    "has_grade_disagreement",
    "resolution_status",
)

VALID_LABELS = {0, 1, 2}
VALID_SPLITS = {"train", "val", "test"}


def _is_missing(val: Any) -> bool:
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


def parse_clock_to_sec(val: Any, excel_time_as_mmss: bool = True) -> int | None:
    """Parse MM:SS, HH:MM:SS, datetime.time, datetime.timedelta, or numeric seconds."""
    if _is_missing(val) or isinstance(val, bool):
        return None
    if isinstance(val, datetime.timedelta):
        sec = int(round(val.total_seconds()))
        return sec if sec >= 0 else None
    if isinstance(val, datetime.time):
        if excel_time_as_mmss and val.second == 0 and val.hour > 0:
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


def _read_cvs_xlsx_stdlib(xlsx_path: Path) -> tuple[str, list[str], list[dict[str, Any]]]:
    """Strict stdlib OOXML reader requiring xl/workbook.xml and xl/worksheets/sheet1.xml."""
    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    try:
        zf_ctx = zipfile.ZipFile(xlsx_path, "r")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Malformed XLSX archive {xlsx_path}: {exc}") from exc

    with zf_ctx as zf:
        names = set(zf.namelist())
        required_parts = {"xl/workbook.xml", "xl/worksheets/sheet1.xml"}
        missing_parts = sorted(required_parts - names)
        if missing_parts:
            raise ValueError(
                f"Malformed XLSX {xlsx_path}: missing required OOXML parts {missing_parts}"
            )
        try:
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            sheet_el = wb_root.find(".//s:sheet", ns)
            sheet_name = sheet_el.attrib.get("name", "Sheet1") if sheet_el is not None else "Sheet1"

            shared_strings: list[str] = []
            if "xl/sharedStrings.xml" in names:
                ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in ss_root.findall("s:si", ns):
                    shared_strings.append("".join(t.text or "" for t in si.findall(".//s:t", ns)))

            sheet_root = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
        except ET.ParseError as exc:
            raise ValueError(f"Malformed XML inside XLSX {xlsx_path}: {exc}") from exc

        row_elems = sheet_root.findall(".//s:sheetData/s:row", ns)
        if not row_elems:
            return sheet_name, [], []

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
                    if v_el is None or v_el.text is None:
                        val = None
                    else:
                        s_idx = int(v_el.text)
                        if not (0 <= s_idx < len(shared_strings)):
                            raise ValueError(f"Shared string index out of range: {s_idx}")
                        val = shared_strings[s_idx]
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
            return sheet_name, [], []
        n_cols = max(header_cells) + 1
        columns = [
            str(header_cells[i]).strip() if i in header_cells and header_cells[i] is not None else f"Unnamed: {i}"
            for i in range(n_cols)
        ]

        records: list[dict[str, Any]] = []
        for pos, row_el in enumerate(row_elems[1:], start=2):
            row_cells = parse_row_cells(row_el)
            if not row_cells or all(v is None for v in row_cells.values()):
                continue
            excel_row = int(row_el.attrib.get("r", pos))
            rec = {columns[i]: row_cells.get(i) for i in range(n_cols)}
            rec["_excel_row"] = excel_row
            records.append(rec)
        return sheet_name, columns, records


def read_cvs_xlsx(
    xlsx_path: Path,
    *,
    backend: str = "auto",
) -> tuple[str, list[str], list[dict[str, Any]]]:
    """Read Cholec80-CVS XLSX workbook using pandas/openpyxl or strict stdlib reader.

    Only falls back from `backend="auto"` to stdlib on `ImportError` (missing optional
    packages), never swallowing malformed workbook errors.
    """
    if backend not in {"auto", "pandas", "stdlib"}:
        raise ValueError(f"Unknown XLSX backend {backend!r}; expected 'auto', 'pandas', or 'stdlib'")

    if backend in {"auto", "pandas"}:
        if pd is None:
            if backend == "pandas":
                raise ImportError("pandas is not installed")
        else:
            try:
                import openpyxl  # noqa: F401
            except ImportError:
                if backend == "pandas":
                    raise
            else:
                wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
                sheet_name = wb.sheetnames[0]
                wb.close()
                raw_cvs = pd.read_excel(xlsx_path, sheet_name=sheet_name)
                columns = [str(c) for c in raw_cvs.columns]
                records = raw_cvs.to_dict("records")
                for idx, rec in enumerate(records, start=2):
                    rec["_excel_row"] = idx
                return sheet_name, columns, records

    return _read_cvs_xlsx_stdlib(xlsx_path)


def _format_video_id(raw_val: Any) -> str:
    if isinstance(raw_val, numbers.Real) and not isinstance(raw_val, bool):
        if isinstance(raw_val, numbers.Integral) or float(raw_val).is_integer():
            return f"video{int(raw_val):02d}"
    m = re.search(r"\d+", str(raw_val))
    if not m:
        raise ValueError(f"Could not extract numeric video id from {raw_val!r}")
    return f"video{int(m.group()):02d}"


def _safe_int_or_none(val: Any) -> int | None:
    if _is_missing(val) or isinstance(val, bool):
        return None
    if isinstance(val, numbers.Integral):
        return int(val)
    if isinstance(val, numbers.Real):
        fval = float(val)
        return int(fval) if math.isfinite(fval) and fval.is_integer() else None
    s = str(val).strip()
    if re.fullmatch(r"[+-]?\d+", s):
        return int(s)
    return None


def normalize_cvs_records(
    columns: list[str],
    records: list[dict[str, Any]],
    *,
    sheet_name: str = "Sheet1",
) -> list[dict[str, Any]]:
    """Normalize workbook rows while preserving physical Excel row and all CVS criteria."""
    col_map = {str(c).lower().strip(): str(c) for c in columns}
    vid_col = next(col_map[k] for k in col_map if "video" in k)
    ts_col = next(col_map[k] for k in col_map if "two" in k and "struct" in k)
    cp_col = next((col_map[k] for k in col_map if "cystic" in k and "plate" in k), None)
    ht_col = next((col_map[k] for k in col_map if "hepatocystic" in k or "triangle" in k), None)
    tot_col = next((col_map[k] for k in col_map if k == "total"), None)

    split_time_cols = {"initial_minute", "initial_second", "final_minute", "final_second"}
    use_split_time = split_time_cols <= set(col_map)
    if not use_split_time:
        start_col = next(col_map[k] for k in col_map if "start" in k or "initial" in k)
        end_col = next(col_map[k] for k in col_map if "end" in k or "final" in k)

    normalized: list[dict[str, Any]] = []
    for idx, row in enumerate(records, start=2):
        excel_row = int(row.get("_excel_row", idx))
        if use_split_time:
            raw_im = row.get(col_map["initial_minute"])
            raw_is = row.get(col_map["initial_second"])
            raw_fm = row.get(col_map["final_minute"])
            raw_fs = row.get(col_map["final_second"])
            start_sec = combine_min_sec(raw_im, raw_is)
            end_sec = combine_min_sec(raw_fm, raw_fs)
        else:
            raw_im = row.get(start_col)
            raw_is = ""
            raw_fm = row.get(end_col)
            raw_fs = ""
            start_sec = parse_clock_to_sec(raw_im)
            end_sec = parse_clock_to_sec(raw_fm)

        ts_val = _safe_int_or_none(row.get(ts_col))
        cp_val = _safe_int_or_none(row.get(cp_col)) if cp_col else None
        ht_val = _safe_int_or_none(row.get(ht_col)) if ht_col else None
        tot_val = _safe_int_or_none(row.get(tot_col)) if tot_col else None
        if tot_val is None and ts_val is not None and cp_val is not None and ht_val is not None:
            tot_val = ts_val + cp_val + ht_val

        normalized.append(
            {
                "sheet": sheet_name,
                "excel_row": excel_row,
                "segment_id": f"CVS_SEG_{excel_row:04d}",
                "video_id": _format_video_id(row.get(vid_col)),
                "raw_initial_minute": "" if _is_missing(raw_im) else raw_im,
                "raw_initial_second": "" if _is_missing(raw_is) else raw_is,
                "raw_final_minute": "" if _is_missing(raw_fm) else raw_fm,
                "raw_final_second": "" if _is_missing(raw_fs) else raw_fs,
                "start_sec": start_sec,
                "end_sec": end_sec,
                "two_structures": ts_val,
                "cystic_plate": cp_val,
                "hepatocystic_triangle": ht_val,
                "total_score": tot_val,
            }
        )
    return normalized


def read_phase_tsv(phase_path: Path) -> list[tuple[int, str]]:
    rows: list[tuple[int, str]] = []
    with phase_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for r in reader:
            rows.append((int(r["Frame"]), str(r["Phase"])))
    return rows


def trim_trailing_phase_row(phase_df: Any, n_video_frames: int) -> tuple[Any, int]:
    """Un-quarantine off-by-one trailing phase rows (used for duration alignment only)."""
    if len(phase_df) == n_video_frames + 1:
        if _is_dataframe(phase_df):
            return phase_df.iloc[:-1].copy(), 1
        return list(phase_df[:-1]), 1
    return phase_df, 0


def load_and_verify_frozen_splits(
    splits_path: Path,
    *,
    expected_sha256: str | None = APPROVED_SPLITS_V1_SHA256,
    expected_counts: Mapping[str, int] = (("train", 50), ("val", 14), ("test", 16)),  # type: ignore[assignment]
) -> tuple[dict[str, list[str]], dict[str, str], str]:
    """Load frozen splits_v1.json and strictly verify digest, membership, and disjointness."""
    if not splits_path.is_file():
        raise FileNotFoundError(f"Frozen splits file not found: {splits_path}")
    actual_sha = sha256_file(splits_path)
    if expected_sha256 is not None and actual_sha != expected_sha256:
        raise ValueError(
            f"Frozen splits SHA-256 mismatch for {splits_path}: "
            f"got {actual_sha}, expected {expected_sha256}"
        )

    raw = json.loads(splits_path.read_text(encoding="utf-8"))
    if set(raw.keys()) != {"train", "val", "test"}:
        raise ValueError(f"Unexpected split keys in {splits_path}: {sorted(raw.keys())}")

    counts_map = dict(expected_counts) if not isinstance(expected_counts, Mapping) else dict(expected_counts)
    splits: dict[str, list[str]] = {}
    vid_to_split: dict[str, str] = {}
    expected_universe = {f"video{i:02d}" for i in range(1, sum(counts_map.values()) + 1)}

    for sp in ("train", "val", "test"):
        vids = [str(v) for v in raw[sp]]
        if len(vids) != len(set(vids)):
            raise ValueError(f"Duplicate video IDs inside split {sp!r} of {splits_path}")
        if len(vids) != counts_map[sp]:
            raise ValueError(f"Split {sp!r} count mismatch: got {len(vids)}, expected {counts_map[sp]}")
        for v in vids:
            if v in vid_to_split:
                raise ValueError(f"Surgery leakage in {splits_path}: {v} in {vid_to_split[v]} and {sp}")
            vid_to_split[v] = sp
        splits[sp] = sorted(vids)

    missing = sorted(expected_universe - set(vid_to_split))
    unknown = sorted(set(vid_to_split) - expected_universe)
    if missing or unknown:
        raise ValueError(
            f"Frozen split membership drift: missing={missing}, unknown={unknown}"
        )
    return splits, vid_to_split, actual_sha


def _find_clip_start_frame(phase_rows: list[tuple[int, str]] | None) -> int | None:
    if not phase_rows:
        return None
    for frame_idx, phase_name in phase_rows:
        if phase_name == "ClippingCutting":
            return int(frame_idx)
    return None


def classify_cvs_segments_and_exclusions(
    norm_records: list[dict[str, Any]],
    video_durations_sec: dict[str, int],
    vid_to_split: dict[str, str],
    *,
    held_surgeries: Mapping[str, str] | None = None,
    phase_by_video: dict[str, list[tuple[int, str]]] | None = None,
    source_sha256: str = "",
) -> tuple[list[dict[str, Any]], dict[str, set[int]], dict[str, str], list[dict[str, Any]], dict[str, int]]:
    """Classify all source segments and build the pre-filter background exclusion map.

    Order-independent and conservative:
      - Never swaps reversed intervals.
      - Adds ALL clock-valid source rows (accepted, skipped all-zero, and excluded_overlap)
        to `excluded_seconds[vid]` before any filtering.
      - Restricts automatic background sampling on any recording with a surgery hold or
        an unlocatable clock hold.
    """
    held = dict(DEFAULT_HELD_SURGERIES if held_surgeries is None else held_surgeries)
    phase_map = phase_by_video or {}

    # Canonical sort guarantees order-independence across any input row permutation
    ordered = sorted(norm_records, key=lambda r: (str(r["video_id"]), int(r["excel_row"])))

    bg_restricted_videos: dict[str, str] = {}
    for vid, reason in sorted(held.items()):
        bg_restricted_videos[vid] = f"SURGERY_HOLD:{reason}"

    clock_issue_videos: set[str] = set()
    clock_status: dict[str, tuple[bool, str, str]] = {}
    excluded_seconds: dict[str, set[int]] = {}
    sec_to_rows: dict[tuple[str, int], list[dict[str, Any]]] = {}

    # Pass 1: validate clocks (without swapping!) and record all clock-valid coverage
    for row in ordered:
        seg_id = str(row["segment_id"])
        vid = str(row["video_id"])
        s = row["start_sec"]
        e = row["end_sec"]
        max_sec = video_durations_sec.get(vid)

        if s is None or e is None:
            clock_status[seg_id] = (False, "invalid_clock", "missing_or_unparseable_clock")
            clock_issue_videos.add(vid)
            if vid not in bg_restricted_videos:
                bg_restricted_videos[vid] = "UNLOCATABLE_CLOCK_HOLD:missing_or_unparseable_clock"
        elif e < s:
            clock_status[seg_id] = (False, "invalid_clock", "reversed_interval")
            clock_issue_videos.add(vid)
            if vid not in bg_restricted_videos:
                bg_restricted_videos[vid] = "UNLOCATABLE_CLOCK_HOLD:reversed_interval"
        elif max_sec is not None and e > max_sec:
            clock_status[seg_id] = (False, "invalid_clock", "outside_video")
            clock_issue_videos.add(vid)
            if vid not in bg_restricted_videos:
                bg_restricted_videos[vid] = "UNLOCATABLE_CLOCK_HOLD:outside_video"
        elif s == 0 and e == 0:
            clock_status[seg_id] = (False, "invalid_clock", "same_second_origin")
            clock_issue_videos.add(vid)
            if vid not in bg_restricted_videos:
                bg_restricted_videos[vid] = "UNLOCATABLE_CLOCK_HOLD:same_second_origin"
        elif row["two_structures"] not in VALID_LABELS:
            clock_status[seg_id] = (False, "invalid_clock", "invalid_grade_value")
            clock_issue_videos.add(vid)
            if vid not in bg_restricted_videos:
                bg_restricted_videos[vid] = "UNLOCATABLE_CLOCK_HOLD:invalid_grade_value"
        else:
            clock_status[seg_id] = (True, "", "")
            ex = excluded_seconds.setdefault(vid, set())
            for sec in range(int(s), int(e) + 1):
                ex.add(sec)
                sec_to_rows.setdefault((vid, sec), []).append(row)

    # Pass 2: build contested-seconds ledger (preserving ALL competing rows/grades)
    contested_rows: list[dict[str, Any]] = []
    overlapping_seg_ids: set[str] = set()
    for (vid, sec), contenders in sorted(sec_to_rows.items()):
        if len(contenders) < 2:
            continue
        for c in contenders:
            overlapping_seg_ids.add(str(c["segment_id"]))
        if vid in held:
            continue
        contenders_sorted = sorted(contenders, key=lambda r: int(r["excel_row"]))
        grades = [int(c["two_structures"]) for c in contenders_sorted]
        totals = [int(c["total_score"]) if c["total_score"] is not None else -1 for c in contenders_sorted]
        contested_rows.append(
            {
                "video_id": vid,
                "project_split": vid_to_split.get(vid, "UNKNOWN"),
                "timestamp_sec": sec,
                "frame_idx": sec * 25,
                "contributing_segment_ids": ";".join(str(c["segment_id"]) for c in contenders_sorted),
                "contributing_excel_rows": ";".join(str(c["excel_row"]) for c in contenders_sorted),
                "contributing_two_structures_grades": ";".join(str(g) for g in grades),
                "contributing_total_scores": ";".join(str(t) for t in totals),
                "has_grade_disagreement": int(len(set(grades)) > 1),
                "resolution_status": "UNADJUDICATED_HOLD_OVERLAP",
            }
        )

    # Pass 3: emit full 572-row segment ledger
    ledger: list[dict[str, Any]] = []
    audit: Counter[str] = Counter()
    clip_starts: dict[str, int | None] = {
        vid: _find_clip_start_frame(phase_map.get(vid)) for vid in {str(r["video_id"]) for r in ordered}
    }

    for row in ordered:
        seg_id = str(row["segment_id"])
        vid = str(row["video_id"])
        c_valid, c_disp, c_reason = clock_status[seg_id]
        s = row["start_sec"]
        e = row["end_sec"]
        ts_grade = row["two_structures"]
        tot_score = row["total_score"]
        other_clock_issue = vid in clock_issue_videos and c_valid

        clip_start = clip_starts.get(vid)
        if c_valid and s is not None and e is not None:
            legacy_first = int(s) * 25
            legacy_stop = int(e) * 25 + 1
            if clip_start is not None:
                legacy_stop = min(legacy_stop, clip_start)
        else:
            legacy_first = ""
            legacy_stop = ""

        if not c_valid:
            disposition = c_disp
            review_state = "HOLD_CLOCK"
            exclusion_reason = c_reason
            target_valid = 0
            train_elig = 0
            eval_elig = 0
        elif vid in held:
            disposition = "surgery_hold"
            review_state = "HOLD_SURGERY"
            exclusion_reason = held[vid]
            target_valid = 0
            train_elig = 0
            eval_elig = 0
        elif seg_id in overlapping_seg_ids:
            disposition = "excluded_overlap"
            review_state = "HOLD_OVERLAP"
            exclusion_reason = "OVERLAPPING_SOURCE_INTERVAL"
            target_valid = 0
            train_elig = 0
            eval_elig = 0
        elif tot_score == 0:
            disposition = "all_zero_skipped"
            review_state = "REVIEW_SKIPPED_ZERO"
            exclusion_reason = "ALL_ZERO_SKIPPED_BY_AUTHOR_CONVERTER"
            target_valid = 0
            train_elig = 0
            eval_elig = 0
        elif ts_grade == 0:
            disposition = "explicit_zero"
            # Only build_v1_weak_candidate.py with an acceptance record makes a label eligible.
            review_state = exclusion_reason = "PENDING_BOUNDARY_AND_VISIBILITY_REVIEW"
            target_valid = train_elig = eval_elig = 0
        else:
            disposition = "explicit_cvs"
            # Only build_v1_weak_candidate.py with an acceptance record makes a label eligible.
            review_state = exclusion_reason = "PENDING_BOUNDARY_AND_VISIBILITY_REVIEW"
            target_valid = train_elig = eval_elig = 0

        if other_clock_issue and disposition in {"explicit_cvs", "explicit_zero"} and not exclusion_reason:
            exclusion_reason = "OTHER_CLOCK_ISSUE_IN_VIDEO"

        audit[disposition] += 1
        ledger.append(
            {
                "segment_id": seg_id,
                "video_id": vid,
                "project_split": vid_to_split.get(vid, "UNKNOWN"),
                "sheet": str(row.get("sheet", "Sheet1")),
                "excel_row": int(row["excel_row"]),
                "raw_initial_minute": row.get("raw_initial_minute", ""),
                "raw_initial_second": row.get("raw_initial_second", ""),
                "raw_final_minute": row.get("raw_final_minute", ""),
                "raw_final_second": row.get("raw_final_second", ""),
                "start_sec": "" if s is None else int(s),
                "end_sec": "" if e is None else int(e),
                "two_structures": "" if ts_grade is None else int(ts_grade),
                "cystic_plate": "" if row["cystic_plate"] is None else int(row["cystic_plate"]),
                "hepatocystic_triangle": "" if row["hepatocystic_triangle"] is None else int(row["hepatocystic_triangle"]),
                "total_score": "" if tot_score is None else int(tot_score),
                "clock_valid": int(c_valid),
                "disposition": disposition,
                "review_state": review_state,
                "exclusion_reason": exclusion_reason,
                "other_clock_issue_in_video": int(other_clock_issue),
                "clip_start_frame": "" if clip_start is None else int(clip_start),
                "legacy_author_first_frame": legacy_first,
                "legacy_author_stop_exclusive": legacy_stop,
                "visibility_assessability": "unknown",
                "target_valid": target_valid,
                "training_eligible": train_elig,
                "evaluation_eligible": eval_elig,
                "source_sha256": source_sha256,
            }
        )

    audit_dict = {
        "invalid_clock": int(audit["invalid_clock"]),
        "surgery_hold": int(audit["surgery_hold"]),
        "excluded_overlap": int(audit["excluded_overlap"]),
        "all_zero_skipped": int(audit["all_zero_skipped"]),
        "explicit_zero": int(audit["explicit_zero"]),
        "explicit_cvs": int(audit["explicit_cvs"]),
    }
    return ledger, excluded_seconds, bg_restricted_videos, contested_rows, audit_dict


def expand_ledger_to_1fps_records(ledger: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expand non-overlapping, non-clock-hold ledger segments to 1 FPS manifest rows."""
    expanded: list[dict[str, Any]] = []
    for seg in ledger:
        disp = seg["disposition"]
        if disp in {"invalid_clock", "excluded_overlap"}:
            continue
        vid = str(seg["video_id"])
        s = int(seg["start_sec"])
        e = int(seg["end_sec"])
        obs_grade = int(seg["two_structures"])
        target_valid = int(seg["target_valid"])
        train_elig = int(seg["training_eligible"])
        eval_elig = int(seg["evaluation_eligible"])
        label = obs_grade if target_valid == 1 else -1

        for sec in range(s, e + 1):
            expanded.append(
                {
                    "video_id": vid,
                    "frame_idx": sec * 25,
                    "timestamp_sec": sec,
                    "split": str(seg["project_split"]),
                    "label": label,
                    "observed_grade": obs_grade,
                    "source_type": disp,
                    "grade_origin": disp,
                    "segment_id": str(seg["segment_id"]),
                    "segment_start_sec": s,
                    "segment_end_sec": e,
                    "review_state": str(seg["review_state"]),
                    "visibility_assessability": str(seg["visibility_assessability"]),
                    "exclusion_reason": str(seg["exclusion_reason"]),
                    "target_valid": target_valid,
                    "training_eligible": train_elig,
                    "evaluation_eligible": eval_elig,
                    "img_relpath": f"{vid}/{sec:06d}.jpg",
                }
            )
    return expanded


def sample_background_records(
    excluded_seconds_by_video: Mapping[str, set[int]],
    phase_by_video: Mapping[str, list[tuple[int, str]]],
    vid_to_split: Mapping[str, str],
    *,
    bg_restricted_videos: Mapping[str, str] | None = None,
    positive_counts_by_video: Mapping[str, int] | None = None,
    ratio_per_positive: float = 1.0,
    min_per_video: int = 30,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Sample provisional 1 FPS background candidates strictly outside ALL excluded seconds.

    Background rows are ALWAYS marked provisional (`target_valid=0, training_eligible=0,
    evaluation_eligible=0, label=-1`) because phase name or absent annotation alone
    cannot establish a verified negative.
    """
    restricted = dict(bg_restricted_videos or {})
    pos_counts = dict(positive_counts_by_video or {})
    rng = random.Random(seed)
    bg_rows: list[dict[str, Any]] = []

    for vid in sorted(phase_by_video):
        if vid in restricted:
            continue
        occupied = excluded_seconds_by_video.get(vid, set())
        cand_secs = sorted(
            {
                int(frame) // 25
                for frame, phase in phase_by_video[vid]
                if int(frame) % 25 == 0 and str(phase) in BACKGROUND_PHASES
            }
            - occupied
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
                    "split": vid_to_split[vid],
                    "label": -1,
                    "observed_grade": -1,
                    "source_type": "background_calot",
                    "grade_origin": "background_calot",
                    "segment_id": f"BG_{vid}_{sec:06d}",
                    "segment_start_sec": sec,
                    "segment_end_sec": sec,
                    "review_state": "PROVISIONAL_BACKGROUND",
                    "visibility_assessability": "unknown",
                    "exclusion_reason": "PROVISIONAL_BACKGROUND_UNVERIFIED_NEGATIVE",
                    "target_valid": 0,
                    "training_eligible": 0,
                    "evaluation_eligible": 0,
                    "img_relpath": f"{vid}/{sec:06d}.jpg",
                }
            )
    return bg_rows


def _to_csv_text(columns: tuple[str, ...], rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def _reconcile_with_v1_0(
    *,
    v1_0_manifest_path: Path | None,
    excluded_seconds_by_video: Mapping[str, set[int]],
    ledger: list[dict[str, Any]],
    contested_rows: list[dict[str, Any]],
    v1_1_records: list[dict[str, Any]],
    held_surgeries: Mapping[str, str],
) -> dict[str, Any]:
    if v1_0_manifest_path is None or not v1_0_manifest_path.is_file():
        return {"status": "SKIPPED_NO_V1_0_MANIFEST"}

    contested_inter_keys = {(r["video_id"], int(r["timestamp_sec"])) for r in contested_rows}
    held_overlap_seg_keys: set[tuple[str, int]] = set()
    all_zero_keys: set[tuple[str, int]] = set()
    for seg in ledger:
        if seg["disposition"] == "excluded_overlap":
            for sec in range(int(seg["start_sec"]), int(seg["end_sec"]) + 1):
                held_overlap_seg_keys.add((str(seg["video_id"]), sec))
        if seg["disposition"] in {"all_zero_skipped", "surgery_hold"} and seg["total_score"] == 0:
            for sec in range(int(seg["start_sec"]), int(seg["end_sec"]) + 1):
                all_zero_keys.add((str(seg["video_id"]), sec))

    v1_1_by_key = {(r["video_id"], int(r["timestamp_sec"])): r for r in v1_1_records}
    v1_0_total = 0
    v1_0_train_total = 0
    v1_0_train_bg_in_overlap = 0
    v1_0_train_bg_in_overlap_fixed = 0
    v1_0_train_bg_in_contested_inter = 0
    v1_0_train_exp_zero_all_zero_unheld = 0
    v1_0_train_held = 0

    with v1_0_manifest_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            v1_0_total += 1
            vid = row["video_id"]
            sec = int(row["timestamp_sec"])
            key = (vid, sec)
            if row["split"] != "train":
                continue
            v1_0_train_total += 1
            if vid in held_surgeries:
                v1_0_train_held += 1
            if row["source_type"] == "background_calot" and key in held_overlap_seg_keys:
                v1_0_train_bg_in_overlap += 1
                if key not in v1_1_by_key:
                    v1_0_train_bg_in_overlap_fixed += 1
            if row["source_type"] == "background_calot" and key in contested_inter_keys:
                v1_0_train_bg_in_contested_inter += 1
            if row["source_type"] == "explicit_zero" and vid not in held_surgeries and key in all_zero_keys:
                v1_0_train_exp_zero_all_zero_unheld += 1

    v1_1_bg_in_excluded = sum(
        1
        for r in v1_1_records
        if r["source_type"] == "background_calot"
        and int(r["timestamp_sec"]) in excluded_seconds_by_video.get(str(r["video_id"]), set())
    )

    return {
        "status": "VERIFIED",
        "v1_0_sha256": sha256_file(v1_0_manifest_path),
        "v1_0_total_rows": v1_0_total,
        "v1_0_train_rows": v1_0_train_total,
        "v1_1_total_rows": len(v1_1_records),
        "v1_0_train_bg_in_held_overlaps": v1_0_train_bg_in_overlap,
        "v1_0_train_bg_in_held_overlaps_removed_from_v1_1_bg": v1_0_train_bg_in_overlap_fixed,
        "v1_0_train_bg_in_contested_intersection_seconds": v1_0_train_bg_in_contested_inter,
        "v1_1_background_rows_inside_any_excluded_second": v1_1_bg_in_excluded,
        "v1_0_train_unheld_all_zero_skipped_rows": v1_0_train_exp_zero_all_zero_unheld,
        "v1_0_train_held_surgery_rows": v1_0_train_held,
    }


def build_v1_1_release(
    *,
    raw_root: Path,
    splits_v1_path: Path,
    out_dir: Path,
    seed: int = 42,
    v1_0_manifest_path: Path | None = None,
    approved_segments_csv: Path | None = None,
    expected_splits_sha256: str | None = APPROVED_SPLITS_V1_SHA256,
    expected_workbook_sha256: str | None = EXPECTED_WORKBOOK_SHA256,
    held_surgeries: Mapping[str, str] | None = None,
    xlsx_backend: str = "auto",
) -> dict[str, Any]:
    """Build reproducible candidate V1.1 Two Structures manifest and review ledgers."""
    if approved_segments_csv is not None:
        # R11: a segment ID with a flag names no reviewer, protocol, digest or use.
        raise ValueError("ID-only approvals are disabled. Use build_v1_weak_candidate.py --acceptance")
    safe_out = ensure_safe_output_dir(out_dir, raw_root=raw_root)
    splits, vid_to_split, splits_sha = load_and_verify_frozen_splits(
        splits_v1_path,
        expected_sha256=expected_splits_sha256,
    )
    held = dict(DEFAULT_HELD_SURGERIES if held_surgeries is None else held_surgeries)

    cholec80_dir = raw_root / "Cholec80"
    xlsx_candidates = [
        p
        for p in sorted((raw_root / "Cholec80-CVS").glob("*.xlsx"))
        if not p.name.startswith("~$")
    ]
    if not xlsx_candidates:
        raise FileNotFoundError(f"No .xlsx file found in {raw_root / 'Cholec80-CVS'}")
    cvs_xlsx = xlsx_candidates[0]
    workbook_sha = sha256_file(cvs_xlsx)
    if expected_workbook_sha256 is not None and workbook_sha != expected_workbook_sha256:
        raise ValueError(
            f"Source workbook SHA-256 mismatch for {cvs_xlsx}: "
            f"got {workbook_sha}, expected {expected_workbook_sha256}"
        )

    phase_dir = cholec80_dir / "phase_annotations"
    video_ids = sorted(p.stem.replace("-phase", "") for p in phase_dir.glob("video*-phase.txt"))
    if set(video_ids) != set(vid_to_split):
        raise ValueError("Phase annotation video IDs do not match frozen splits_v1.json.")

    phase_by_video: dict[str, list[tuple[int, str]]] = {}
    durations_sec: dict[str, int] = {}
    trimmed_videos: dict[str, int] = {}
    for vid in video_ids:
        rows = read_phase_tsv(phase_dir / f"{vid}-phase.txt")
        if vid in {"video15", "video37"} and len(rows) % 25 == 2 and rows[-1][0] % 25 == 1:
            rows, trimmed = trim_trailing_phase_row(rows, len(rows) - 1)
            if trimmed:
                trimmed_videos[vid] = trimmed
        phase_by_video[vid] = rows
        durations_sec[vid] = max(f for f, _ in rows) // 25

    sheet_name, columns, raw_records = read_cvs_xlsx(cvs_xlsx, backend=xlsx_backend)
    norm_records = normalize_cvs_records(columns, raw_records, sheet_name=sheet_name)

    ledger, excluded_seconds, bg_restricted, contested_rows, seg_audit = (
        classify_cvs_segments_and_exclusions(
            norm_records,
            durations_sec,
            vid_to_split,
            held_surgeries=held,
            phase_by_video=phase_by_video,
            source_sha256=workbook_sha,
        )
    )

    expanded_records = expand_ledger_to_1fps_records(ledger)
    pos_counts: Counter[str] = Counter()
    for r in expanded_records:
        if int(r["observed_grade"]) > 0 and r["source_type"] == "explicit_cvs":
            pos_counts[str(r["video_id"])] += 1

    bg_records = sample_background_records(
        excluded_seconds,
        phase_by_video,
        vid_to_split,
        bg_restricted_videos=bg_restricted,
        positive_counts_by_video=pos_counts,
        seed=seed,
    )

    full_records = expanded_records + bg_records
    full_records.sort(key=lambda r: (str(r["split"]), str(r["video_id"]), int(r["timestamp_sec"])))

    validate_manifest_records_v1(full_records, splits_v1=splits, held_surgeries=set(held))
    if pd is not None:
        validate_manifest_df(pd.DataFrame(full_records, columns=MANIFEST_COLUMNS), splits_v1=splits)

    # Double-check zero background overlap leakage
    for r in full_records:
        if r["source_type"] == "background_calot":
            vid = str(r["video_id"])
            if vid in bg_restricted:
                raise ValueError(f"Background sampled in restricted video {vid}")
            if int(r["timestamp_sec"]) in excluded_seconds.get(vid, set()):
                raise ValueError(
                    f"Background sampled in excluded second ({vid}, {r['timestamp_sec']})"
                )

    # Build 80-surgery decisions ledger
    seg_by_vid: dict[str, list[dict[str, Any]]] = {v: [] for v in video_ids}
    for seg in ledger:
        seg_by_vid.setdefault(str(seg["video_id"]), []).append(seg)
    rows_by_vid: Counter[str] = Counter(str(r["video_id"]) for r in full_records)
    elig_by_vid: Counter[str] = Counter(
        str(r["video_id"])
        for r in full_records
        if int(r["training_eligible"]) == 1 or int(r["evaluation_eligible"]) == 1
    )

    surgery_decisions: list[dict[str, Any]] = []
    for vid in sorted(video_ids):
        segs = seg_by_vid.get(vid, [])
        disp_c = Counter(str(s["disposition"]) for s in segs)
        surgery_decisions.append(
            {
                "video_id": vid,
                "project_split": vid_to_split[vid],
                "held_surgery": int(vid in held),
                "hold_reason": held.get(vid, ""),
                "bg_sampling_restricted": int(vid in bg_restricted),
                "bg_restriction_reason": bg_restricted.get(vid, ""),
                "duration_sec": durations_sec[vid],
                "phase_rows_trimmed": trimmed_videos.get(vid, 0),
                "source_segments": len(segs),
                "clock_hold_segments": int(disp_c["invalid_clock"]),
                "overlap_hold_segments": int(disp_c["excluded_overlap"]),
                "all_zero_skipped_segments": int(disp_c["all_zero_skipped"]),
                "explicit_zero_segments": int(disp_c["explicit_zero"]),
                "explicit_cvs_segments": int(disp_c["explicit_cvs"]),
                "approved_segments": sum(1 for s in segs if int(s["target_valid"]) == 1),
                "manifest_rows": int(rows_by_vid[vid]),
                "eligible_rows": int(elig_by_vid[vid]),
            }
        )

    reconciliation = _reconcile_with_v1_0(
        v1_0_manifest_path=v1_0_manifest_path,
        excluded_seconds_by_video=excluded_seconds,
        ledger=ledger,
        contested_rows=contested_rows,
        v1_1_records=full_records,
        held_surgeries=held,
    )

    manifest_sha = write_verified_text(
        safe_out / "manifest_two_structures_v1.csv",
        _to_csv_text(MANIFEST_COLUMNS, full_records),
    )
    ledger_sha = write_verified_text(
        safe_out / "segment_ledger_v1_1.csv",
        _to_csv_text(SEGMENT_LEDGER_COLUMNS, ledger),
    )
    surg_sha = write_verified_text(
        safe_out / "surgery_decisions_v1_1.csv",
        _to_csv_text(SURGERY_DECISION_COLUMNS, surgery_decisions),
    )
    contested_sha = write_verified_text(
        safe_out / "contested_seconds_v1_1.csv",
        _to_csv_text(CONTESTED_SECONDS_COLUMNS, contested_rows),
    )
    recon_sha = write_verified_text(
        safe_out / "reconciliation_v1_0_vs_v1_1.json",
        json.dumps(reconciliation, indent=2) + "\n",
    )

    train_elig_n = sum(1 for r in full_records if int(r["training_eligible"]) == 1)
    eval_elig_n = sum(1 for r in full_records if int(r["evaluation_eligible"]) == 1)
    obs_dist = Counter(int(r["observed_grade"]) for r in full_records if int(r["observed_grade"]) in VALID_LABELS)
    src_dist = Counter(str(r["source_type"]) for r in full_records)
    per_split_rows = Counter(str(r["split"]) for r in full_records)
    per_split_obs_g2 = Counter(
        str(r["split"])
        for r in full_records
        if int(r["observed_grade"]) == 2 and r["source_type"] == "explicit_cvs"
    )

    summary: dict[str, Any] = {
        "release": RELEASE_VERSION,
        "interval_convention": INTERVAL_CONVENTION_CANDIDATE,
        "seed": seed,
        "xlsx_backend": xlsx_backend,
        "source_versions": {
            "splits_v1.json_sha256": splits_sha,
            "cholec80-CVS.xlsx_sha256": workbook_sha,
            "approved_segments_csv": str(approved_segments_csv) if approved_segments_csv else None,
        },
        "policies": {
            "splits_frozen_immutable": True,
            "background_exclusion_built_before_filtering": True,
            "background_restricted_on_clock_issue_or_hold": True,
            "provisional_background_in_default_loss": False,
            "all_zero_skipped_in_default_loss": False,
            "reversed_intervals_swapped": False,
            "overlap_adjudication": "NONE_ALL_CONTESTING_ROWS_HELD",
        },
        "training_status": (
            "ELIGIBLE_PER_APPROVED_POLICY"
            if train_elig_n > 0
            else "BLOCKED_PENDING_BOUNDARY_AND_VISIBILITY_REVIEW"
        ),
        "evaluation_status": (
            "ELIGIBLE_PER_APPROVED_POLICY"
            if eval_elig_n > 0
            else "BLOCKED_PENDING_BOUNDARY_AND_VISIBILITY_REVIEW"
        ),
        "split_surgery_counts": {k: len(v) for k, v in splits.items()},
        "held_surgeries": held,
        "bg_restricted_videos": bg_restricted,
        "trimmed_trailing_phase_rows_for_duration_only": trimmed_videos,
        "segment_audit_572": seg_audit,
        "segment_audit_total": sum(seg_audit.values()),
        "contested_seconds_count": len(contested_rows),
        "contested_seconds_with_grade_disagreement": sum(
            1 for r in contested_rows if int(r["has_grade_disagreement"]) == 1
        ),
        "total_manifest_rows": len(full_records),
        "distinct_surgeries_in_surgery_ledger": len(surgery_decisions),
        "eligible_counts": {
            "training_eligible_rows": train_elig_n,
            "evaluation_eligible_rows": eval_elig_n,
            "target_valid_rows": sum(1 for r in full_records if int(r["target_valid"]) == 1),
        },
        "rows_by_split": {sp: int(per_split_rows[sp]) for sp in ("train", "val", "test")},
        "observed_grade2_explicit_cvs_seconds_by_split": {
            sp: int(per_split_obs_g2[sp]) for sp in ("train", "val", "test")
        },
        "observed_grade_distribution_non_background": {
            str(k): int(obs_dist[k]) for k in sorted(obs_dist)
        },
        "source_type_distribution": {str(k): int(v) for k, v in src_dist.most_common()},
        "reconciliation_v1_0_vs_v1_1": reconciliation,
        "reproducible_verify_cmd": (
            "python3 scripts/build_v1_release.py --raw-root <RAW_ROOT> "
            "--splits-v1 manifests/v1.0/splits_v1.json --out-dir <TMP_OUT_DIR> --seed 42"
        ),
        "sha256": {
            "splits_v1.json": splits_sha,
            "cholec80-CVS.xlsx": workbook_sha,
            "manifest_two_structures_v1.csv": manifest_sha,
            "segment_ledger_v1_1.csv": ledger_sha,
            "surgery_decisions_v1_1.csv": surg_sha,
            "contested_seconds_v1_1.csv": contested_sha,
            "reconciliation_v1_0_vs_v1_1.json": recon_sha,
        },
    }
    write_verified_text(safe_out / "summary.json", json.dumps(summary, indent=2) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build SurgCoach Data Release v1.1-rc1 (Two Structures) from frozen splits_v1.json."
    )
    parser.add_argument("--raw-root", type=Path, required=True, help="Path to read-only MyDrive/cholec")
    parser.add_argument(
        "--splits-v1",
        type=Path,
        required=True,
        help="Path to immutable frozen manifests/v1.0/splits_v1.json",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("manifests/v1.1-rc1"),
        help="Safe candidate output directory (never raw root or frozen v1.0/v2.0/v3.0)",
    )
    parser.add_argument("--v1-0-manifest", type=Path, default=None, help="Optional V1.0 CSV for reconciliation")
    parser.add_argument("--approved-segments-csv", type=Path, default=None, help="Disabled, see R11")
    parser.add_argument("--xlsx-backend", choices=("auto", "pandas", "stdlib"), default="auto")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.approved_segments_csv is not None:
        parser.error("--approved-segments-csv is disabled. Use build_v1_weak_candidate.py --acceptance")

    summary = build_v1_1_release(
        raw_root=args.raw_root,
        splits_v1_path=args.splits_v1,
        out_dir=args.out_dir,
        seed=args.seed,
        v1_0_manifest_path=args.v1_0_manifest,
        approved_segments_csv=args.approved_segments_csv,
        xlsx_backend=args.xlsx_backend,
    )
    # These two fields count test grades. They stay in the private summary file.
    hidden = {"observed_grade2_explicit_cvs_seconds_by_split", "observed_grade_distribution_non_background"}
    print(json.dumps({k: v for k, v in summary.items() if k not in hidden}, indent=2))


if __name__ == "__main__":
    main()
