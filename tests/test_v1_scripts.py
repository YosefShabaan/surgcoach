"""Unit tests for SurgCoach V1.1 Two Structures builder, safety guards, cache audit, and causality."""
from __future__ import annotations

import hashlib
import datetime
import io
import json
import math
from pathlib import Path
import tarfile
import zipfile

import pytest

from scripts.build_v1_release import (
    DEFAULT_HELD_SURGERIES,
    classify_cvs_segments_and_exclusions,
    combine_min_sec,
    expand_ledger_to_1fps_records,
    load_and_verify_frozen_splits,
    normalize_cvs_records,
    parse_clock_to_sec,
    read_cvs_xlsx,
    sample_background_records,
    trim_trailing_phase_row,
)
from surgcoach.data.cache_audit import (
    CACHE_FORMAT_VERSION,
    CACHE_META_NAME,
    UNPACK_OK_NAME,
    inspect_video_tar,
    safe_unpack_tar,
    verify_cache_completeness,
)
from surgcoach.data.io_safety import (
    ensure_safe_output_dir,
    sha256_file,
    write_verified_text,
)
from surgcoach.data.two_structures import (
    aggregate_segment_predictions,
    compute_segment_weights,
    resolve_causal_window_slots,
    validate_manifest_records_v1,
)


def _minimal_jpeg() -> bytes:
    try:
        from PIL import Image
    except ImportError:  # the audit only checks SOI/EOI markers without Pillow
        return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
    buf = io.BytesIO()
    Image.new("RGB", (256, 256), (128, 128, 128)).save(buf, format="JPEG")
    return buf.getvalue()


MINIMAL_JPEG = _minimal_jpeg()


def _col_letter(idx: int) -> str:
    chars = []
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def write_valid_ooxml_xlsx(
    path: Path,
    headers: list[str],
    rows: list[list[object]],
    *,
    sheet_name: str = "Sheet1",
    use_shared_strings: bool = False,
) -> None:
    """Create a minimal standards-compliant OOXML .xlsx archive for testing."""
    ss_list: list[str] = []
    ss_index: dict[str, int] = {}

    def add_ss(s: str) -> int:
        if s not in ss_index:
            ss_index[s] = len(ss_list)
            ss_list.append(s)
        return ss_index[s]

    def cell_xml(ref: str, val: object) -> str:
        if val is None or val == "":
            return ""
        if isinstance(val, bool):
            return f'<c r="{ref}" t="b"><v>{1 if val else 0}</v></c>'
        if isinstance(val, (int, float)):
            return f'<c r="{ref}"><v>{val}</v></c>'
        text = _xml_escape(str(val))
        if use_shared_strings:
            idx = add_ss(str(val))
            return f'<c r="{ref}" t="s"><v>{idx}</v></c>'
        return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'

    row_xmls = []
    header_cells = "".join(cell_xml(f"{_col_letter(c)}1", h) for c, h in enumerate(headers))
    row_xmls.append(f'<row r="1">{header_cells}</row>')
    for r_idx, row in enumerate(rows, start=2):
        cells = "".join(cell_xml(f"{_col_letter(c)}{r_idx}", v) for c, v in enumerate(row))
        row_xmls.append(f'<row r="{r_idx}">{cells}</row>')

    override_ss = (
        '<Override PartName="/xl/sharedStrings.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
        if use_shared_strings
        else ""
    )
    content_types = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
  {override_ss}
</Types>"""
    root_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""
    workbook_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="{_xml_escape(sheet_name)}" sheetId="1" r:id="rId1"/>
  </sheets>
</workbook>"""
    ss_rel = (
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
        if use_shared_strings
        else ""
    )
    wb_rels = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  {ss_rel}
</Relationships>"""
    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>
  <fills count="1"><fill><patternFill patternType="none"/></fill></fills>
  <borders count="1"><border/></borders>
  <cellStyleXfs count="1"><xf/></cellStyleXfs>
  <cellXfs count="1"><xf xfId="0"/></cellXfs>
</styleSheet>"""
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xmls)}</sheetData>'
        "</worksheet>"
    )

    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", styles_xml)
        if use_shared_strings:
            si_xml = "".join(f"<si><t>{_xml_escape(s)}</t></si>" for s in ss_list)
            shared_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                f'count="{len(ss_list)}" uniqueCount="{len(ss_list)}">{si_xml}</sst>'
            )
            zf.writestr("xl/sharedStrings.xml", shared_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)


def _make_video_tar(
    tar_path: Path,
    video_id: str,
    n_frames: int,
    *,
    include_meta: bool = True,
    image_size: int = 256,
    frame_bytes: bytes = MINIMAL_JPEG,
    extra_member: tuple[tarfile.TarInfo, bytes] | None = None,
) -> None:
    with tarfile.open(tar_path, "w") as tf:
        for i in range(n_frames):
            info = tarfile.TarInfo(name=f"{video_id}/{i:06d}.jpg")
            info.size = len(frame_bytes)
            tf.addfile(info, io.BytesIO(frame_bytes))
        if include_meta:
            meta = json.dumps(
                {
                    "cache_version": CACHE_FORMAT_VERSION,
                    "video_id": video_id,
                    "saved_frames": n_frames,
                    "image_size": image_size,
                    "frame_sha256": {f"{i:06d}.jpg": hashlib.sha256(frame_bytes).hexdigest() for i in range(n_frames)},
                }
            ).encode("utf-8")
            m_info = tarfile.TarInfo(name=f"{video_id}/{CACHE_META_NAME}")
            m_info.size = len(meta)
            tf.addfile(m_info, io.BytesIO(meta))
        if extra_member is not None:
            tinfo, data = extra_member
            tf.addfile(tinfo, io.BytesIO(data))


def test_parse_clock_and_combine_min_sec() -> None:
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

    assert combine_min_sec(0, 0) == 0
    assert combine_min_sec(19, 40) == 1180
    assert combine_min_sec(73, 36) == 4416
    assert combine_min_sec(10.0, 5.0) == 605
    assert combine_min_sec(10, 60) is None
    assert combine_min_sec(-1, 10) is None
    assert combine_min_sec(None, 10) is None
    assert combine_min_sec(10, float("nan")) is None
    assert combine_min_sec(True, 10) is None
    assert combine_min_sec(10.5, 0) is None


def test_read_cvs_xlsx_valid_inline_shared_and_malformed(tmp_path: Path) -> None:
    headers = ["video", "initial_minute", "initial_second", "final_minute", "final_second", "two_structures"]
    rows = [[2, 19, 40, 20, 25, 1]]

    inline_xlsx = tmp_path / "inline.xlsx"
    write_valid_ooxml_xlsx(inline_xlsx, headers, rows, sheet_name="CVS", use_shared_strings=False)
    for backend in ("stdlib", "auto"):
        sheet_name, cols, recs = read_cvs_xlsx(inline_xlsx, backend=backend)
        assert sheet_name == "CVS"
        assert cols == headers
        assert len(recs) == 1
        assert recs[0]["video"] == 2
        assert recs[0]["_excel_row"] == 2

    ss_xlsx = tmp_path / "shared.xlsx"
    write_valid_ooxml_xlsx(ss_xlsx, headers, rows, sheet_name="Sheet1", use_shared_strings=True)
    sheet_name, cols, recs = read_cvs_xlsx(ss_xlsx, backend="stdlib")
    assert sheet_name == "Sheet1"
    assert cols == headers
    assert recs[0]["two_structures"] == 1

    # Malformed workbooks must fail explicitly, never silently degrade
    no_wb = tmp_path / "missing_workbook.xlsx"
    with zipfile.ZipFile(no_wb, "w") as zf:
        zf.writestr("xl/worksheets/sheet1.xml", "<worksheet/>")
    with pytest.raises(ValueError, match="xl/workbook.xml"):
        read_cvs_xlsx(no_wb, backend="stdlib")

    no_sheet = tmp_path / "missing_sheet.xlsx"
    with zipfile.ZipFile(no_sheet, "w") as zf:
        zf.writestr("xl/workbook.xml", "<workbook/>")
    with pytest.raises(ValueError, match="sheet1.xml"):
        read_cvs_xlsx(no_sheet, backend="stdlib")

    corrupt = tmp_path / "corrupt.xlsx"
    corrupt.write_bytes(b"not-a-zip-archive")
    with pytest.raises(ValueError, match="Malformed XLSX"):
        read_cvs_xlsx(corrupt, backend="stdlib")


def test_background_exclusion_overlap_touching_nested_and_disagreement() -> None:
    cols = [
        "video", "initial_minute", "initial_second", "final_minute", "final_second",
        "two_structures", "cystic_plate", "hepatocystic_triangle", "Total",
    ]
    raw_rows = [
        # Overlapping 4-8 (grade 1) and 7-9 (grade 2) -> NONE of 4..9 may be background
        {"_excel_row": 2, "video": 1, "initial_minute": 0, "initial_second": 4, "final_minute": 0, "final_second": 8, "two_structures": 1, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 1},
        {"_excel_row": 3, "video": 1, "initial_minute": 0, "initial_second": 7, "final_minute": 0, "final_second": 9, "two_structures": 2, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 2},
        # Touching endpoints: 20-22 and 22-24 overlap on second 22
        {"_excel_row": 4, "video": 2, "initial_minute": 0, "initial_second": 20, "final_minute": 0, "final_second": 22, "two_structures": 1, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 1},
        {"_excel_row": 5, "video": 2, "initial_minute": 0, "initial_second": 22, "final_minute": 0, "final_second": 24, "two_structures": 1, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 1},
        # Nested spans + 3-way disagreement (1, 2, 1) on seconds 12..13
        {"_excel_row": 6, "video": 3, "initial_minute": 0, "initial_second": 10, "final_minute": 0, "final_second": 16, "two_structures": 1, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 1},
        {"_excel_row": 7, "video": 3, "initial_minute": 0, "initial_second": 12, "final_minute": 0, "final_second": 14, "two_structures": 2, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 2},
        {"_excel_row": 8, "video": 3, "initial_minute": 0, "initial_second": 12, "final_minute": 0, "final_second": 13, "two_structures": 1, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 1},
    ]
    norm = normalize_cvs_records(cols, raw_rows)
    norm_reversed = normalize_cvs_records(cols, list(reversed(raw_rows)))
    durations = {"video01": 50, "video02": 50, "video03": 50}
    vid_to_split = {"video01": "train", "video02": "train", "video03": "val"}

    ledger_a, excl_a, restr_a, cont_a, audit_a = classify_cvs_segments_and_exclusions(
        norm, durations, vid_to_split, held_surgeries={}
    )
    ledger_b, excl_b, restr_b, cont_b, audit_b = classify_cvs_segments_and_exclusions(
        norm_reversed, durations, vid_to_split, held_surgeries={}
    )
    # Row reordering invariance
    assert ledger_a == ledger_b
    assert excl_a == excl_b
    assert restr_a == restr_b
    assert cont_a == cont_b
    assert audit_a == audit_b

    assert set(range(4, 10)).issubset(excl_a["video01"])
    assert set(range(20, 25)).issubset(excl_a["video02"])
    assert set(range(10, 17)).issubset(excl_a["video03"])

    # Check 3-way disagreement preserved verbatim
    sec12 = next(r for r in cont_a if r["video_id"] == "video03" and r["timestamp_sec"] == 12)
    assert sec12["contributing_two_structures_grades"] == "1;2;1"
    assert sec12["has_grade_disagreement"] == 1

    # Background sampling must pick NONE of 4..9
    phases = {
        "video01": [(s * 25, "CalotTriangleDissection") for s in range(4, 10)]
        + [(s * 25, "CalotTriangleDissection") for s in range(30, 40)]
    }
    bg = sample_background_records(
        excl_a,
        phases,
        vid_to_split,
        bg_restricted_videos=restr_a,
        min_per_video=10,
        seed=42,
    )
    chosen_secs = {r["timestamp_sec"] for r in bg}
    assert chosen_secs.isdisjoint(range(4, 10))
    assert chosen_secs == set(range(30, 40))
    assert all(r["target_valid"] == 0 and r["label"] == -1 for r in bg)


def test_clock_edge_cases_and_held_surgeries_never_swapped_or_bg_sampled() -> None:
    cols = [
        "video", "initial_minute", "initial_second", "final_minute", "final_second",
        "two_structures", "cystic_plate", "hepatocystic_triangle", "Total",
    ]
    raw_rows = [
        # Zero-length origin 0..0 -> invalid_clock
        {"_excel_row": 2, "video": 1, "initial_minute": 0, "initial_second": 0, "final_minute": 0, "final_second": 0, "two_structures": 0, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 0},
        # Valid non-origin single-second 10..10
        {"_excel_row": 3, "video": 2, "initial_minute": 0, "initial_second": 10, "final_minute": 0, "final_second": 10, "two_structures": 1, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 1},
        # Missing clock
        {"_excel_row": 4, "video": 3, "initial_minute": None, "initial_second": 5, "final_minute": 0, "final_second": 8, "two_structures": 1, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 1},
        # Reversed clock -> NEVER swapped
        {"_excel_row": 5, "video": 4, "initial_minute": 1, "initial_second": 10, "final_minute": 1, "final_second": 0, "two_structures": 2, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 2},
        # Out-of-range end
        {"_excel_row": 6, "video": 5, "initial_minute": 0, "initial_second": 10, "final_minute": 2, "final_second": 0, "two_structures": 0, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 0},
        # Surgery hold (video15)
        {"_excel_row": 7, "video": 15, "initial_minute": 0, "initial_second": 5, "final_minute": 0, "final_second": 6, "two_structures": 2, "cystic_plate": 0, "hepatocystic_triangle": 0, "Total": 2},
    ]
    norm = normalize_cvs_records(cols, raw_rows)
    durations = {f"video{i:02d}": 60 for i in (1, 2, 3, 4, 5, 15)}
    vid_to_split = {v: "train" for v in durations}
    ledger, excl, restr, _, audit = classify_cvs_segments_and_exclusions(
        norm, durations, vid_to_split, held_surgeries=DEFAULT_HELD_SURGERIES
    )
    by_row = {r["excel_row"]: r for r in ledger}
    assert by_row[2]["disposition"] == "invalid_clock"
    assert by_row[2]["exclusion_reason"] == "same_second_origin"
    assert by_row[3]["disposition"] == "explicit_cvs"
    assert by_row[3]["clock_valid"] == 1
    assert by_row[4]["exclusion_reason"] == "missing_or_unparseable_clock"
    assert by_row[5]["exclusion_reason"] == "reversed_interval"
    assert by_row[5]["start_sec"] == 70 and by_row[5]["end_sec"] == 60
    assert by_row[6]["exclusion_reason"] == "outside_video"
    assert by_row[7]["disposition"] == "surgery_hold"
    assert by_row[7]["target_valid"] == 0 and by_row[7]["training_eligible"] == 0
    assert audit["invalid_clock"] == 4
    assert audit["surgery_hold"] == 1
    assert audit["explicit_cvs"] == 1

    # Held surgery and all clock-issue videos must be background-restricted
    for restricted_vid in ("video01", "video03", "video04", "video05", "video15"):
        assert restricted_vid in restr
    assert "video02" not in restr

    phases = {v: [(s * 25, "CalotTriangleDissection") for s in range(0, 30)] for v in durations}
    bg = sample_background_records(excl, phases, vid_to_split, bg_restricted_videos=restr, min_per_video=5, seed=42)
    assert {r["video_id"] for r in bg} == {"video02"}
    assert 10 not in {r["timestamp_sec"] for r in bg}

    expanded = expand_ledger_to_1fps_records(ledger)
    # Only video02 (1s) and video15 (2s held) expand; clock holds never expand
    assert len(expanded) == 3
    v15_rows = [r for r in expanded if r["video_id"] == "video15"]
    assert all(r["label"] == -1 and r["target_valid"] == 0 and r["training_eligible"] == 0 for r in v15_rows)


def test_frozen_splits_and_io_safety(tmp_path: Path) -> None:
    vids = [f"video{i:02d}" for i in range(1, 81)]
    splits_obj = {"train": vids[:50], "val": vids[50:64], "test": vids[64:80]}
    splits_path = tmp_path / "splits_v1.json"
    splits_path.write_text(json.dumps(splits_obj), encoding="utf-8")
    good_sha = sha256_file(splits_path)

    loaded, vmap, actual_sha = load_and_verify_frozen_splits(splits_path, expected_sha256=good_sha)
    assert actual_sha == good_sha
    assert len(loaded["train"]) == 50 and vmap["video80"] == "test"

    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_and_verify_frozen_splits(splits_path, expected_sha256="0" * 64)

    # Duplicate / leakage / missing IDs
    bad_dup = tmp_path / "dup.json"
    dup_obj = {"train": vids[:49] + [vids[0]], "val": vids[50:64], "test": vids[64:80]}
    bad_dup.write_text(json.dumps(dup_obj), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        load_and_verify_frozen_splits(bad_dup, expected_sha256=None)

    bad_leak = tmp_path / "leak.json"
    leak_obj = {"train": vids[:50], "val": [vids[0]] + vids[51:64], "test": vids[64:80]}
    bad_leak.write_text(json.dumps(leak_obj), encoding="utf-8")
    with pytest.raises(ValueError, match="Surgery leakage"):
        load_and_verify_frozen_splits(bad_leak, expected_sha256=None)

    # io_safety protections
    raw_root = tmp_path / "cholec"
    raw_root.mkdir()
    with pytest.raises(ValueError, match="read-only raw root"):
        ensure_safe_output_dir(raw_root / "sub", raw_root=raw_root)

    frozen_v1 = tmp_path / "manifests" / "v1.0"
    frozen_v1.mkdir(parents=True)
    with pytest.raises(ValueError, match="frozen release"):
        ensure_safe_output_dir(frozen_v1, raw_root=raw_root)

    symlink_out = tmp_path / "sneaky_link"
    symlink_out.symlink_to(frozen_v1)
    with pytest.raises(ValueError, match="frozen release"):
        ensure_safe_output_dir(symlink_out, raw_root=raw_root)

    safe_file = tmp_path / "v1.1-rc1" / "out.txt"
    d1 = write_verified_text(safe_file, "hello")
    d2 = write_verified_text(safe_file, "hello")  # idempotent identical reuse
    assert d1 == d2
    with pytest.raises(FileExistsError, match="differing file"):
        write_verified_text(safe_file, "goodbye")


def test_cache_audit_and_safe_unpack_guards(tmp_path: Path) -> None:
    tar_dir = tmp_path / "tars"
    tar_dir.mkdir()
    good_tar = tar_dir / "video01.tar"
    _make_video_tar(good_tar, "video01", 3)

    assert inspect_video_tar(good_tar, "video01", expected_frames=3, expected_size=256)["status"] == "OK"
    assert inspect_video_tar(good_tar, "video01", expected_frames=4, expected_size=256)["status"] == "INCOMPLETE"

    # Missing _cache_meta.json
    no_meta_tar = tar_dir / "video02.tar"
    _make_video_tar(no_meta_tar, "video02", 2, include_meta=False)
    info = inspect_video_tar(no_meta_tar, "video02", expected_frames=2, expected_size=256)
    assert info["status"] == "INCOMPLETE" and "missing_cache_meta" in info["issues"]

    # Corrupt tar
    corrupt_tar = tar_dir / "video03.tar"
    corrupt_tar.write_bytes(b"corrupt")
    assert inspect_video_tar(corrupt_tar, "video03")["status"] == "CORRUPT_TAR"

    # Path traversal tar-slip rejected
    slip_dir = tmp_path / "slip_src"
    slip_dir.mkdir()
    slip_info = tarfile.TarInfo(name="video01/../../escape.txt")
    slip_info.size = 4
    slip_tar = slip_dir / "video01.tar"
    _make_video_tar(slip_tar, "video01", 1, extra_member=(slip_info, b"evil"))
    with pytest.raises(ValueError, match="Path traversal"):
        safe_unpack_tar(slip_tar, tmp_path / "unpack_slip")

    # Symlink member rejected
    link_dir = tmp_path / "link_src"
    link_dir.mkdir()
    link_info = tarfile.TarInfo(name="video01/evil_link")
    link_info.type = tarfile.SYMTYPE
    link_info.linkname = "/etc/passwd"
    link_tar = link_dir / "video01.tar"
    _make_video_tar(link_tar, "video01", 1, extra_member=(link_info, b""))
    with pytest.raises(ValueError, match="Unsafe tar member"):
        safe_unpack_tar(link_tar, tmp_path / "unpack_link")

    # Safe unpack + skip verified + partial unpack detection
    local_root = tmp_path / "local_cache"
    res1 = safe_unpack_tar(good_tar, local_root, expected_frames=3, expected_size=256)
    assert res1["status"] == "UNPACKED_VERIFIED"
    res2 = safe_unpack_tar(good_tar, local_root, expected_frames=3, expected_size=256)
    assert res2["status"] == "SKIPPED_VERIFIED"
    assert verify_cache_completeness(local_root, {"video01": 3}, mode="dir", expected_size=256)["status"] == "READY"

    (local_root / "video01" / UNPACK_OK_NAME).unlink()
    partial = verify_cache_completeness(local_root, {"video01": 3}, mode="dir", expected_size=256)
    assert partial["status"] == "INCOMPLETE"
    assert "missing_unpack_ok_marker" in partial["details"]["video01"]["issues"]


def test_causal_window_slots_and_segment_helpers(tmp_path: Path) -> None:
    vid_dir = tmp_path / "video01"
    vid_dir.mkdir()
    # Create t=0, t=1, t=3 (gap at t=2), and future t=4
    for sec in (0, 1, 3, 4):
        (vid_dir / f"{sec:06d}.jpg").write_bytes(MINIMAL_JPEG)

    # Boundary t=0 -> slots [-2, -1, 0]
    slots_t0 = resolve_causal_window_slots(vid_dir, "video01", 0, 3, playback_cutoff_sec=0)
    assert [s["requested_sec"] for s in slots_t0] == [-2, -1, 0]
    assert [s["history_valid"] for s in slots_t0] == [False, False, True]
    assert slots_t0[0]["path"] is None and slots_t0[1]["path"] is None

    # Internal gap at t=2 when querying t=3 with window=4 -> [0, 1, 2, 3]; NEVER substitutes t=3 into t=2
    slots_t3 = resolve_causal_window_slots(vid_dir, "video01", 3, 4, playback_cutoff_sec=3)
    assert [s["requested_sec"] for s in slots_t3] == [0, 1, 2, 3]
    assert [s["history_valid"] for s in slots_t3] == [True, True, False, True]
    assert slots_t3[2]["path"] is None and slots_t3[2]["resolved_sec"] is None

    # past_hold_and_mask holds strictly earlier t=1 (NEVER t=3)
    slots_hold = resolve_causal_window_slots(
        vid_dir, "video01", 3, 4, playback_cutoff_sec=3, missing_history_policy="past_hold_and_mask"
    )
    assert slots_hold[2]["resolved_sec"] == 1
    assert slots_hold[2]["history_valid"] is False

    # Missing current endpoint raises FileNotFoundError
    with pytest.raises(FileNotFoundError, match="t=2s"):
        resolve_causal_window_slots(vid_dir, "video01", 2, 3)

    # Playback cutoff violation raises ValueError
    with pytest.raises(ValueError, match="Causal violation"):
        resolve_causal_window_slots(vid_dir, "video01", 4, 2, playback_cutoff_sec=3)

    # Segment weights & aggregation
    weights = compute_segment_weights(["A", "A", "A", "B"])
    assert math.isclose(sum(weights[:3]), weights[3], rel_tol=1e-9)
    assert math.isclose(sum(weights) / len(weights), 1.0, rel_tol=1e-9)
    agg = aggregate_segment_predictions(
        ["A", "A", "B"],
        [[0.8, 0.1, 0.1], [0.6, 0.2, 0.2], [0.1, 0.2, 0.7]],
        [0, 0, 2],
    )
    assert [r["segment_id"] for r in agg] == ["A", "B"]
    assert agg[0]["pred"] == 0 and agg[1]["pred"] == 2


def test_validate_manifest_records_v1_and_held_guards() -> None:
    base = [
        {
            "video_id": "video01", "frame_idx": 25, "timestamp_sec": 1, "split": "train",
            "label": -1, "observed_grade": 0, "source_type": "explicit_zero",
            "grade_origin": "explicit_zero", "segment_id": "CVS_SEG_0002",
            "segment_start_sec": 1, "segment_end_sec": 1,
            "review_state": "PENDING_BOUNDARY_AND_VISIBILITY_REVIEW",
            "visibility_assessability": "unknown",
            "exclusion_reason": "PENDING_BOUNDARY_AND_VISIBILITY_REVIEW",
            "target_valid": 0, "training_eligible": 0, "evaluation_eligible": 0,
            "img_relpath": "video01/000001.jpg",
        },
        {
            "video_id": "video15", "frame_idx": 50, "timestamp_sec": 2, "split": "train",
            "label": -1, "observed_grade": 2, "source_type": "surgery_hold",
            "grade_origin": "surgery_hold", "segment_id": "CVS_SEG_0138",
            "segment_start_sec": 2, "segment_end_sec": 2,
            "review_state": "HOLD_SURGERY",
            "visibility_assessability": "unknown",
            "exclusion_reason": "UNMATCHED_TRAILING_PHASE_ROW_UNCERTAIN_TRANSITIONS",
            "target_valid": 0, "training_eligible": 0, "evaluation_eligible": 0,
            "img_relpath": "video15/000002.jpg",
        },
    ]
    res = validate_manifest_records_v1(base, held_surgeries={"video15"})
    assert res == {"rows": 2, "eligible_rows": 0}

    bad_label = [dict(r) for r in base]
    bad_label[0]["label"] = 0
    with pytest.raises(ValueError, match="label=-1"):
        validate_manifest_records_v1(bad_label)

    bad_held = [dict(r) for r in base]
    bad_held[1]["target_valid"] = 1
    bad_held[1]["label"] = 2
    bad_held[1]["training_eligible"] = 1
    with pytest.raises(ValueError, match="Held surgery video15"):
        validate_manifest_records_v1(bad_held, held_surgeries={"video15"})


def test_trim_trailing_phase_row_mod25_semantics() -> None:
    extra_rows = [(i, "Preparation") for i in range(52)]
    trimmed, n = trim_trailing_phase_row(extra_rows, len(extra_rows) - 1)
    assert n == 1 and len(trimmed) == 51 and trimmed[-1][0] == 50

    normal_rows = [(i, "Preparation") for i in range(51)]
    untouched, n_norm = trim_trailing_phase_row(normal_rows, len(normal_rows))
    assert n_norm == 0 and len(untouched) == 51
