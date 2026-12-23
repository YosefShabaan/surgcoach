"""Unit tests for build_v1_release.py split stratification and CVS interval logic."""
from __future__ import annotations

import datetime
import math
from pathlib import Path
import zipfile

import pytest

try:
    import pandas as pd
except ImportError:
    pd = None

from scripts.build_v1_release import (
    build_stratified_splits,
    combine_min_sec,
    expand_cvs_intervals,
    expand_cvs_records,
    normalize_cvs_records,
    parse_clock_to_sec,
    _read_cvs_xlsx_stdlib,
    read_cvs_xlsx,
    sample_background_frames,
    sample_background_records,
    trim_trailing_phase_row,
    validate_manifest_records,
)


def test_parse_clock_to_sec() -> None:
    assert parse_clock_to_sec("01:30") == 90
    assert parse_clock_to_sec("01:02:03") == 3723
    assert parse_clock_to_sec("61:46") == 3706
    assert parse_clock_to_sec("10:75") is None
    assert parse_clock_to_sec(datetime.time(12, 30, 0)) == 750
    assert parse_clock_to_sec(datetime.time(1, 2, 3)) == 3723
    assert parse_clock_to_sec(datetime.timedelta(minutes=5, seconds=12)) == 312
    assert parse_clock_to_sec(datetime.timedelta(seconds=-1)) is None
    assert parse_clock_to_sec(True) is None
    assert parse_clock_to_sec(float("nan")) is None


def test_combine_min_sec() -> None:
    assert combine_min_sec(0, 0) == 0
    assert combine_min_sec(19, 40) == 1180
    assert combine_min_sec(73, 36) == 4416
    assert combine_min_sec(10.0, 5.0) == 605
    assert combine_min_sec(10, 60) is None
    assert combine_min_sec(-1, 10) is None
    assert combine_min_sec(1, -1) is None
    assert combine_min_sec(None, 10) is None
    assert combine_min_sec(10, float("nan")) is None
    assert combine_min_sec(True, 10) is None
    assert combine_min_sec(10.5, 0) is None


def test_normalize_cvs_records_split_min_sec_schema() -> None:
    columns = [
        "video",
        "critical_view",
        "initial_minute",
        "initial_second",
        "final_minute",
        "final_second",
        "two_structures",
        "cystic_plate",
        "hepatocystic_triangle",
        "Total",
    ]
    raw_rows = [
        {
            "video": 2,
            "critical_view": 0,
            "initial_minute": 19,
            "initial_second": 40,
            "final_minute": 19,
            "final_second": 42,
            "two_structures": 1,
            "cystic_plate": 0,
            "hepatocystic_triangle": 0,
            "Total": 1,
        },
        {
            "video": 3,
            "critical_view": 0,
            "initial_minute": 61,
            "initial_second": 46,
            "final_minute": 60,
            "final_second": 0,
            "two_structures": 0,
            "cystic_plate": 0,
            "hepatocystic_triangle": 0,
            "Total": 0,
        },
        {
            "video": 70,
            "critical_view": 0,
            "initial_minute": 7,
            "initial_second": 7,
            "final_minute": 59,
            "final_second": 0,
            "two_structures": 0,
            "cystic_plate": 0,
            "hepatocystic_triangle": 0,
            "Total": 0,
        },
    ]
    norm = normalize_cvs_records(columns, raw_rows)
    assert norm[0] == {"video_id": "video02", "start_sec": 1180, "end_sec": 1182, "two_structures": 1}
    assert norm[1]["start_sec"] == 3706 and norm[1]["end_sec"] == 3600
    assert norm[2]["start_sec"] == 427 and norm[2]["end_sec"] == 3540

    expanded, audit = expand_cvs_records(norm, {"video02": 1500, "video03": 4500, "video70": 1194})
    assert audit == {"invalid_clock": 1, "out_of_bounds": 1, "overlaps_excluded": 0, "accepted_rows": 1}
    assert [r["timestamp_sec"] for r in expanded] == [1180, 1181, 1182]
    assert {r["source_type"] for r in expanded} == {"explicit_cvs"}


def test_normalize_cvs_records_single_column_fallback() -> None:
    columns = ["video_id", "start_time", "end_time", "two_structures"]
    raw_rows = [{"video_id": "video07", "start_time": "01:10", "end_time": "01:11", "two_structures": 2}]
    norm = normalize_cvs_records(columns, raw_rows)
    assert norm == [{"video_id": "video07", "start_sec": "01:10", "end_sec": "01:11", "two_structures": 2}]


def test_read_cvs_xlsx_stdlib_inline_str_and_numbers(tmp_path: Path) -> None:
    xlsx_path = tmp_path / "mini_cvs.xlsx"
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>"""
    # Without these parts the file is not a workbook, and pandas refuses it.
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    root_rels = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{package}"><Relationship Id="rId1" Type="{office}/officeDocument" Target="xl/workbook.xml"/></Relationships>"""
    book_rels = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{package}"><Relationship Id="rId1" Type="{office}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>"""
    book_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="{office}"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>"""
    sheet_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>
    <row r="1">
      <c r="A1" t="inlineStr"><is><t>video</t></is></c>
      <c r="B1" t="inlineStr"><is><t>initial_minute</t></is></c>
      <c r="C1" t="inlineStr"><is><t>initial_second</t></is></c>
      <c r="D1" t="inlineStr"><is><t>final_minute</t></is></c>
      <c r="E1" t="inlineStr"><is><t>final_second</t></is></c>
      <c r="F1" t="inlineStr"><is><t>two_structures</t></is></c>
    </row>
    <row r="2">
      <c r="A2"><v>2</v></c>
      <c r="B2"><v>19</v></c>
      <c r="C2"><v>40</v></c>
      <c r="D2"><v>20</v></c>
      <c r="E2"><v>25</v></c>
      <c r="F2"><v>1</v></c>
    </row>
  </sheetData>
</worksheet>"""
    with zipfile.ZipFile(xlsx_path, "w") as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/_rels/workbook.xml.rels", book_rels)
        zf.writestr("xl/workbook.xml", book_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)

    cols, rows = read_cvs_xlsx(xlsx_path)
    assert (cols, rows) == _read_cvs_xlsx_stdlib(xlsx_path)
    assert cols == ["video", "initial_minute", "initial_second", "final_minute", "final_second", "two_structures"]
    assert rows == [
        {
            "video": 2,
            "initial_minute": 19,
            "initial_second": 40,
            "final_minute": 20,
            "final_second": 25,
            "two_structures": 1,
        }
    ]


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
    assert len(set(splits["val"]) & grade2) >= 4
    assert len(set(splits["test"]) & grade2) >= 5


def test_stratified_splits_balances_grade2_frame_counts() -> None:
    vids = [f"video{i:02d}" for i in range(1, 81)]
    skewed_counts = [
        394, 251, 224, 113, 104, 100, 98, 83, 82, 77,
        70, 65, 60, 55, 50, 48, 45, 42, 40, 38,
        35, 32, 30, 28, 25, 22, 20, 18, 17, 16,
        16, 16, 16, 15, 14, 11,
    ]
    grade2_counts = {vids[i]: skewed_counts[i] for i in range(len(skewed_counts))}
    splits = build_stratified_splits(vids, grade2_counts, train_n=50, val_n=14, test_n=16, seed=42)
    splits_repeat = build_stratified_splits(vids, grade2_counts, train_n=50, val_n=14, test_n=16, seed=42)
    assert splits == splits_repeat

    assert {k: len(v) for k, v in splits.items()} == {"train": 50, "val": 14, "test": 16}
    assert not (set(splits["train"]) & set(splits["val"]))
    assert not (set(splits["train"]) & set(splits["test"]))
    assert not (set(splits["val"]) & set(splits["test"]))

    pos_set = set(grade2_counts.keys())
    assert len(set(splits["train"]) & pos_set) == 23
    assert len(set(splits["val"]) & pos_set) == 6
    assert len(set(splits["test"]) & pos_set) == 7

    total_g2 = sum(grade2_counts.values())
    for sp, target_share in (("train", 50 / 80), ("val", 14 / 80), ("test", 16 / 80)):
        sp_share = sum(grade2_counts.get(v, 0) for v in splits[sp]) / total_g2
        assert abs(sp_share - target_share) <= 0.05

    # Edge cases: 0 positive videos and all 80 videos positive
    empty_splits = build_stratified_splits(vids, {}, train_n=50, val_n=14, test_n=16, seed=42)
    assert {k: len(v) for k, v in empty_splits.items()} == {"train": 50, "val": 14, "test": 16}

    all_pos = {v: (i % 5 + 1) * 10 for i, v in enumerate(vids)}
    all_pos_splits = build_stratified_splits(vids, all_pos, train_n=50, val_n=14, test_n=16, seed=42)
    assert {k: len(v) for k, v in all_pos_splits.items()} == {"train": 50, "val": 14, "test": 16}
    assert set(all_pos_splits["train"]) | set(all_pos_splits["val"]) | set(all_pos_splits["test"]) == set(vids)


def test_expand_cvs_excludes_invalid_and_overlaps() -> None:
    cvs_rows = [
        {"video_id": "video01", "start_sec": "00:10", "end_sec": "00:12", "two_structures": 2},
        {"video_id": "video01", "start_sec": "00:20", "end_sec": "00:21", "two_structures": 0},
        {"video_id": "video03", "start_sec": "61:46", "end_sec": "60:00", "two_structures": 1},
        {"video_id": "video06", "start_sec": "00:05", "end_sec": "00:08", "two_structures": 1},
        {"video_id": "video06", "start_sec": "00:07", "end_sec": "00:10", "two_structures": 2},
    ]
    durations = {"video01": 100, "video03": 4000, "video06": 100}
    expanded, audit = expand_cvs_records(cvs_rows, durations)
    assert audit["invalid_clock"] == 1
    assert audit["overlaps_excluded"] == 2
    assert audit["accepted_rows"] == 2
    assert len(expanded) == 5
    assert {r["source_type"] for r in expanded} == {"explicit_cvs", "explicit_zero"}

    if pd is not None:
        exp_df, audit_df = expand_cvs_intervals(pd.DataFrame(cvs_rows), durations)
        assert audit_df == audit
        assert len(exp_df) == 5
        assert set(exp_df["source_type"]) == {"explicit_cvs", "explicit_zero"}


def test_trim_trailing_phase_row_mod25_semantics() -> None:
    # Off-by-one trailing row: frames 0..51 -> len 52 (52 % 25 == 2)
    extra_rows = [(i, "Preparation") for i in range(52)]
    trimmed, n = trim_trailing_phase_row(extra_rows, len(extra_rows) - 1)
    assert n == 1
    assert len(trimmed) == 51
    assert trimmed[-1][0] == 50

    # Normal Cholec80 video: frames 0..50 -> len 51 (51 % 25 == 1)
    normal_rows = [(i, "Preparation") for i in range(51)]
    untouched, n_norm = trim_trailing_phase_row(normal_rows, len(normal_rows))
    assert n_norm == 0
    assert len(untouched) == 51

    if pd is not None:
        df = pd.DataFrame({"Frame": range(51), "Phase": ["Prep"] * 51})
        trimmed_df, n_df = trim_trailing_phase_row(df, 50)
        assert n_df == 1
        assert len(trimmed_df) == 50


def test_sample_background_frames_avoids_cvs_seconds() -> None:
    expanded_rows = [
        {
            "video_id": "video01",
            "frame_idx": 250,
            "timestamp_sec": 10,
            "label": 2,
            "source_type": "explicit_cvs",
            "img_relpath": "video01/000010.jpg",
        }
    ]
    phase_rows = [(s * 25, "CalotTriangleDissection") for s in range(0, 20)]
    bg = sample_background_records(
        expanded_rows,
        {"video01": phase_rows},
        ratio_per_positive=1.0,
        min_per_video=5,
        seed=42,
    )
    assert len(bg) == 5
    assert 10 not in {r["timestamp_sec"] for r in bg}
    assert {r["source_type"] for r in bg} == {"background_calot"}

    if pd is not None:
        phase_df = pd.DataFrame(
            {"Frame": [s * 25 for s in range(0, 20)], "Phase": ["CalotTriangleDissection"] * 20}
        )
        bg_df = sample_background_frames(
            pd.DataFrame(expanded_rows),
            {"video01": phase_df},
            ratio_per_positive=1.0,
            min_per_video=5,
            seed=42,
        )
        assert len(bg_df) == 5
        assert 10 not in set(bg_df["timestamp_sec"])
        assert set(bg_df["source_type"]) == {"background_calot"}


def test_validate_manifest_records() -> None:
    base = [
        {"video_id": "video01", "frame_idx": 25, "timestamp_sec": 1, "split": "train", "label": 0, "source_type": "explicit_zero", "img_relpath": "video01/000001.jpg"},
        {"video_id": "video02", "frame_idx": 50, "timestamp_sec": 2, "split": "val", "label": 1, "source_type": "explicit_cvs", "img_relpath": "video02/000002.jpg"},
        {"video_id": "video03", "frame_idx": 75, "timestamp_sec": 3, "split": "test", "label": 2, "source_type": "explicit_cvs", "img_relpath": "video03/000003.jpg"},
    ]
    validate_manifest_records(base)

    leaked = [dict(r) for r in base]
    leaked[2]["video_id"] = "video01"
    with pytest.raises(ValueError, match="Surgery leakage"):
        validate_manifest_records(leaked)

    bad_label = [dict(r) for r in base]
    bad_label[0]["label"] = 3
    with pytest.raises(ValueError, match="Invalid labels"):
        validate_manifest_records(bad_label)

    with_nan = [dict(r) for r in base]
    with_nan[1]["source_type"] = math.nan
    with pytest.raises(ValueError, match="NaN"):
        validate_manifest_records(with_nan)
