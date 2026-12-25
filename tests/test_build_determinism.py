"""Two builds from the same made-up raw files give the same bytes, for V1.1 and then V2.1."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any
from xml.sax.saxutils import escape as xml_escape
import zipfile

from surgcoach.data.io_safety import sha256_file
from surgcoach.data.splits import SPLIT_FILE

ROOT = Path(__file__).resolve().parents[1]


def _col_index_to_letters(idx: int) -> str:
    letters: list[str] = []
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters.append(chr(ord("A") + rem))
    return "".join(reversed(letters))


def write_minimal_ooxml_xlsx(
    xlsx_path: Path,
    headers: list[str],
    rows: list[list[Any]],
) -> None:
    """Write a complete valid 5-part minimal OOXML .xlsx readable by both openpyxl and stdlib."""
    xlsx_path.parent.mkdir(parents=True, exist_ok=True)
    all_rows: list[list[Any]] = [headers, *rows]
    row_xml_parts: list[str] = []
    for r_idx, row in enumerate(all_rows, start=1):
        cell_parts: list[str] = []
        for c_idx, val in enumerate(row):
            if val is None:
                continue
            ref = f"{_col_index_to_letters(c_idx)}{r_idx}"
            if isinstance(val, bool):
                cell_parts.append(f'<c r="{ref}" t="b"><v>{1 if val else 0}</v></c>')
            elif isinstance(val, (int, float)):
                cell_parts.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                text = xml_escape(str(val))
                cell_parts.append(f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cell_parts)}</row>')

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    sheet1_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        "</worksheet>"
    )

    with zipfile.ZipFile(xlsx_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1_xml)


def _create_synthetic_raw_fixture(raw_root: Path) -> Path:
    """Create a deterministic 80-surgery synthetic raw directory for V1 and V2 double-build tests."""
    phase_dir = raw_root / "Cholec80" / "phase_annotations"
    tool_dir = raw_root / "Cholec80" / "tool_annotations"
    cvs_dir = raw_root / "Cholec80-CVS"
    t50_dir = raw_root / "CholecT50" / "raw"
    black_dir = raw_root / "t50_black_keys"
    cross_c80 = raw_root / "Cross-CholeAct" / "metadata" / "cross_CholeAct" / "Cholec80_Action"
    cross_cane = raw_root / "Cross-CholeAct" / "metadata" / "cross_CholeAct" / "CholeCANE_Action"

    for d in (phase_dir, tool_dir, cvs_dir, t50_dir, black_dir, cross_c80 / "csvs", cross_cane / "csvs"):
        d.mkdir(parents=True, exist_ok=True)

    duration_sec = 6  # frames 0..150 (151 rows -> len % 25 == 1)
    max_frame = duration_sec * 25
    tool_header = "Frame\tGrasper\tBipolar\tHook\tScissors\tClipper\tIrrigator\tSpecimenBag\n"

    for i in range(1, 81):
        vid = f"video{i:02d}"
        phase_lines = ["Frame\tPhase\n"]
        for f_idx in range(max_frame + 1):
            sec = f_idx // 25
            if sec == 0:
                phase = "Preparation"
            elif sec <= 3:
                phase = "CalotTriangleDissection"
            elif sec <= 5:
                phase = "ClippingCutting"
            else:
                phase = "GallbladderRetraction"
            phase_lines.append(f"{f_idx}\t{phase}\n")
        # Exercise off-by-one trailing phase row trim on video15 and video37
        if vid in {"video15", "video37"}:
            phase_lines.append(f"{max_frame + 1}\tGallbladderRetraction\n")
        (phase_dir / f"{vid}-phase.txt").write_text("".join(phase_lines), encoding="utf-8")

        # Omit terminal frame on all videos to exercise has_tools=0 at duration_sec
        tool_lines = [tool_header]
        for f_idx in range(0, max_frame, 25):
            grasper = 1 if i % 2 == 0 else 0
            hook = 1 if f_idx >= 25 else 0
            tool_lines.append(f"{f_idx}\t{grasper}\t0\t{hook}\t0\t0\t0\t0\n")
        (tool_dir / f"{vid}-tool.txt").write_text("".join(tool_lines), encoding="utf-8")

    # Complete 5-part OOXML workbook using official split minute/second columns
    cvs_headers = [
        "Video",
        "initial_minute",
        "initial_second",
        "final_minute",
        "final_second",
        "Two Structures",
    ]
    cvs_rows: list[list[Any]] = [
        # Valid grade-2 intervals across several videos
        [1, 0, 1, 0, 2, 2],
        [2, 0, 2, 0, 3, 2],
        [3, 0, 1, 0, 1, 2],
        [4, 0, 1, 0, 2, 1],
        [5, 0, 0, 0, 1, 0],
        # Overlapping pair on video06 (both excluded -> overlaps_excluded == 2)
        [6, 0, 1, 0, 3, 1],
        [6, 0, 2, 0, 4, 2],
        # Invalid clock (seconds >= 60 -> invalid_clock == 1)
        [7, 0, 75, 0, 76, 1],
        # Out-of-bounds (end_sec=9 > duration_sec=6 -> out_of_bounds == 1)
        [8, 0, 5, 0, 9, 2],
        # Valid grade-1 on video15 and video37
        [15, 0, 2, 0, 3, 1],
        [37, 0, 1, 0, 2, 2],
    ]
    write_minimal_ooxml_xlsx(cvs_dir / "cholec80-CVS.xlsx", cvs_headers, cvs_rows)

    # Synthetic CholecT50.zip with VID01 (shared), VID56 (excluded), VID92 (extra train)
    t50_zip = t50_dir / "CholecT50.zip"
    with zipfile.ZipFile(t50_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "CholecT50/labels/VID01.json",
            json.dumps(
                {
                    "annotations": {
                        "0": [[7, 1, 2], [3, 0, 1]],
                        "1": [[12, 0, 2]],  # black key (masked)
                        "2": [],  # unassigned (masked)
                    }
                }
            ),
        )
        zf.writestr(
            "CholecT50/labels/VID56.json",
            json.dumps({"annotations": {"0": [[5, 0, 1]]}}),
        )
        zf.writestr(
            "CholecT50/labels/VID92.json",
            json.dumps(
                {
                    "annotations": {
                        "0": [[99, 1, 0]],
                        "1": [],  # dropped extra unassigned
                        "2": [],  # dropped extra black
                    }
                }
            ),
        )
        # AppleDouble member must be ignored cleanly
        zf.writestr("CholecT50/labels/._VID01.json", b"appledouble")

    black_csv = black_dir / "black_keys.csv"
    black_csv.write_text(
        "vid,source_key\nVID01,1\nVID56,0\nVID92,2\n",
        encoding="utf-8",
    )

    # Synthetic Cross-CholeAct with internal gap seconds (video01 sec 1,2 Clutching)
    (cross_c80 / "csvs" / "train.csv").write_text(
        "/synth/video01/00_00_Dissecting.mp4 0\n"
        "/synth/video01/00_03_Coagulating.mp4 5\n",
        encoding="utf-8",
    )
    (cross_c80 / "csvs" / "val.csv").write_text("", encoding="utf-8")
    (cross_c80 / "csvs" / "test.csv").write_text("", encoding="utf-8")
    (cross_c80 / "metadata_actions.csv").write_text(
        "video,action,action_initial_minute,action_initial_second,action_final_minute,action_final_second\n"
        "video01,Dissecting,0,0,0,1\n"
        "video01,Clutching,0,1,0,3\n"
        "video01,Coagulating,0,3,0,4\n",
        encoding="utf-8",
    )
    (cross_cane / "csvs" / "train.csv").write_text(
        "/synth/CholeCANE_01/00_02_Idle.mp4 7\n",
        encoding="utf-8",
    )
    (cross_cane / "csvs" / "val.csv").write_text("", encoding="utf-8")
    (cross_cane / "csvs" / "test.csv").write_text("", encoding="utf-8")

    return black_csv


V1_SYNTHETIC_BUILD = (
    "import sys; from pathlib import Path; from scripts.build_v1_release import build_v1_1_release as build; "
    "build(raw_root=Path(sys.argv[1]), splits_v1_path=Path(sys.argv[2]), out_dir=Path(sys.argv[3]), "
    "seed=int(sys.argv[4]), expected_workbook_sha256=None)"
)


def digests(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): sha256_file(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def test_two_builds_are_identical_and_leave_the_raw_files_alone(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    black = _create_synthetic_raw_fixture(raw)
    before, builds = digests(raw), []
    env = {**os.environ, "PYTHONPATH": f"{ROOT / 'src'}{os.pathsep}{ROOT}", "PYTHONDONTWRITEBYTECODE": "1"}
    for run in ("a", "b"):
        v1, v2 = tmp_path / run / "v1", tmp_path / run / "v2"
        subprocess.run([sys.executable, "-c", V1_SYNTHETIC_BUILD, str(raw), str(SPLIT_FILE), str(v1), "42"], cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, str(ROOT / "scripts/build_v2_release.py"), "--raw-root", str(raw), "--v1-1-dir", str(v1),
                        "--splits-v1", str(SPLIT_FILE), "--t50-black-keys", str(black), "--out-dir", str(v2)], cwd=ROOT, env=env, check=True)
        builds.append((digests(v1), digests(v2)))
    assert builds[0] == builds[1] and digests(raw) == before
    (one, two), v1_summary, v2_summary = builds[0], json.loads((v1 / "summary.json").read_text()), json.loads((v2 / "summary_v2.json").read_text())
    assert {"manifest_two_structures_v1.csv", "segment_ledger_v1_1.csv", "surgery_decisions_v1_1.csv",
            "contested_seconds_v1_1.csv", "summary.json"} <= set(one)
    assert v1_summary["sha256"]["manifest_two_structures_v1.csv"] == one["manifest_two_structures_v1.csv"]
    assert v2_summary["sha256"]["manifest_multitask_v2.csv"] == two["manifest_multitask_v2.csv"]
    assert v1_summary["sha256"]["splits_v1.json"] == v2_summary["sha256"]["splits_v1.json"] == sha256_file(SPLIT_FILE)
    assert v1_summary["trimmed_trailing_phase_rows_for_duration_only"] == {"video15": 1, "video37": 1}
    assert not any(v1_summary["eligible_counts"].values())
    assert v1_summary["segment_audit_572"] == {"invalid_clock": 2, "surgery_hold": 2, "excluded_overlap": 2, "all_zero_skipped": 0,
                                               "explicit_zero": 1, "explicit_cvs": 4}
    assert v2_summary["excluded"]["cholect50_vid56_quarantine_keys"] == 1
    assert v2_summary["excluded"]["cross_choleact_internal_gap_seconds"] == 2
