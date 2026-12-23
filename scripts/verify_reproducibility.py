"""Automated reproducibility and integrity verifier for SurgCoach (S51a).

Runs on bare Python 3.12+ stdlib with zero required third-party packages.
When optional packages (numpy, pandas, openpyxl, Pillow, PyYAML, av, torch,
torchvision, pytest) are installed, their versions are recorded and dual-path
verification is exercised where applicable.

Honest reporting guarantee:
- Public-only runs set ``verification_tier="public_automated"``.
- Runs with ``--digest-spec`` that verify all restricted inputs and outputs set
  ``verification_tier="restricted_automated"``.
- ``external_operator_verified`` is always ``False`` because a machine script
  cannot attest independent second-operator sign-off.
- A spec that matches but omits or repeats a required item reports
  ``status="PARTIAL"`` and keeps the public tier.
- Unmounted restricted digests report ``status="NOT_RUN"`` by default and fail
  closed (exit code 2) when ``--require-restricted`` is passed.

Relationship to PR #41's ``scripts/verify_digests.py`` (separate unmerged PR):
- ``scripts/verify_digests.py`` compares a caller-supplied digest map against
  local files and reports aggregate match/mismatch/missing counts.
- ``scripts/verify_reproducibility.py`` complements it by checking committed
  public V1.0/V2.0 manifest parity, running an 80-surgery synthetic
  double-build determinism proof (including 5-part OOXML dual-path parity via
  ``write_minimal_ooxml_xlsx``), guarding frozen ``manifests/`` and tracked
  files from overwrites, and supporting optional restricted digest checks.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
from typing import Any
from xml.sax.saxutils import escape as xml_escape
import zipfile

EXPECTED_SPLITS_V1_SHA256 = "a28ef4212881240a9c1bad0a66b92ebb83e1498adfa9b6517405440287ea2764"
EXPECTED_V1_SPLIT_COUNTS: dict[str, int] = {"train": 50, "val": 14, "test": 16}
EXPECTED_V1_TOTAL_ROWS = 82739
EXPECTED_V1_CVS_AUDIT: dict[str, int] = {
    "invalid_clock": 3,
    "out_of_bounds": 1,
    "overlaps_excluded": 76,
    "accepted_rows": 492,
}
EXPECTED_V2_TOTAL_ROWS = 252389
EXPECTED_V2_TOTAL_SURGERIES = 115
EXPECTED_TASK_FLAGS = ("has_phase", "has_tools", "has_cvs", "has_triplets", "has_action")
EXPECTED_V2_SPLITS = ("train", "val", "test", "ood_test")
EXPECTED_V2_DOMAINS = ("cholec80", "cholect50_extra", "cholecane_tw")
EXPECTED_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
TRUSTED_DIGESTS_PATH = Path(__file__).resolve().parents[1] / "configs" / "s51_trusted_digests.json"
PRIVATE_PATH_OR_URL_RE = re.compile(
    r"^(?:/|[A-Za-z]:[\\/])|://|\\\\|drive\.google\.com|docs\.google\.com",
    re.IGNORECASE,
)

TRACKED_PACKAGES: tuple[tuple[str, str], ...] = (
    ("numpy", "numpy"),
    ("pandas", "pandas"),
    ("openpyxl", "openpyxl"),
    ("Pillow", "PIL"),
    ("PyYAML", "yaml"),
    ("av", "av"),
    ("torch", "torch"),
    ("torchvision", "torchvision"),
    ("pytest", "pytest"),
)

EXIT_OK = 0
EXIT_CHECK_FAILED = 1
EXIT_CLI_OR_RESTRICTED_ERROR = 2


def sha256_file(path: Path) -> str:
    """Compute lowercase SHA-256 hex digest using 1 MiB streaming chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _tree_digest(root: Path) -> str:
    """Compute deterministic SHA-256 digest over all files under ``root``."""
    digest = hashlib.sha256()
    for item in sorted(root.rglob("*")):
        rel = item.relative_to(root).as_posix()
        if item.is_dir():
            digest.update(f"D:{rel}\n".encode("utf-8"))
        elif item.is_file():
            file_hash = sha256_file(item)
            size = item.stat().st_size
            digest.update(f"F:{rel}:{size}:{file_hash}\n".encode("utf-8"))
    return digest.hexdigest()


def _run_git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None


def collect_environment_info(repo_root: Path) -> dict[str, Any]:
    """Collect Python, platform, Git revision, and optional package version telemetry."""
    git_head: str | None = None
    git_dirty: bool | None = None

    head_proc = _run_git(repo_root, "rev-parse", "HEAD")
    if head_proc is not None and head_proc.returncode == 0:
        git_head = head_proc.stdout.strip() or None

    status_proc = _run_git(repo_root, "status", "--porcelain")
    if status_proc is not None and status_proc.returncode == 0:
        git_dirty = bool(status_proc.stdout.strip())

    packages: dict[str, str | None] = {}
    for dist_name, module_name in TRACKED_PACKAGES:
        if importlib.util.find_spec(module_name) is None:
            packages[dist_name] = None
            continue
        try:
            packages[dist_name] = importlib.metadata.version(dist_name)
        except importlib.metadata.PackageNotFoundError:
            packages[dist_name] = "installed-version-unknown"

    return {
        "python_version": sys.version.split()[0],
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "git_head": git_head,
        "git_dirty": git_dirty,
        "packages": packages,
    }


def _load_json_object(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.is_file():
        return None, f"missing:{path.name}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"invalid_json:{path.name}:{type(exc).__name__}"
    if not isinstance(data, dict):
        return None, f"not_a_json_object:{path.name}"
    return data, None


def verify_public_manifests(repo_root: Path) -> dict[str, Any]:
    """Verify frozen V1.0 splits and V1.0/V2.0 summary manifests committed in Git."""
    errors: list[str] = []
    checks: dict[str, Any] = {}

    splits_path = repo_root / "manifests" / "v1.0" / "splits_v1.json"
    v1_summary_path = repo_root / "manifests" / "v1.0" / "summary.json"
    v1_csv_path = repo_root / "manifests" / "v1.0" / "manifest_two_structures_v1.csv"
    v2_summary_path = repo_root / "manifests" / "v2.0" / "summary_v2.json"
    v2_csv_path = repo_root / "manifests" / "v2.0" / "manifest_multitask_v2.csv"

    # 1. Frozen V1 splits
    actual_splits_sha: str | None = None
    splits_data, err = _load_json_object(splits_path)
    if err is not None or splits_data is None:
        errors.append(f"splits_v1.json:{err}")
        checks["splits_v1"] = {"status": "FAIL", "error": err}
    else:
        actual_splits_sha = sha256_file(splits_path)
        split_errors: list[str] = []
        if set(splits_data.keys()) != set(EXPECTED_V1_SPLIT_COUNTS):
            split_errors.append("splits_v1.json:split_keys")
        seen: set[str] = set()
        actual_counts: dict[str, int] = {}
        for split_name, expected_n in EXPECTED_V1_SPLIT_COUNTS.items():
            vids = splits_data.get(split_name)
            if not isinstance(vids, list):
                split_errors.append(f"splits_v1.json:{split_name}_not_list")
                continue
            vid_strs = [str(v) for v in vids]
            actual_counts[split_name] = len(vid_strs)
            if len(vid_strs) != expected_n:
                split_errors.append(f"splits_v1.json:{split_name}_count")
            if len(set(vid_strs)) != len(vid_strs):
                split_errors.append(f"splits_v1.json:{split_name}_duplicates")
            overlap = seen & set(vid_strs)
            if overlap:
                split_errors.append(f"splits_v1.json:{split_name}_overlap")
            seen.update(vid_strs)
        expected_ids = {f"video{i:02d}" for i in range(1, 81)}
        if seen != expected_ids:
            split_errors.append("splits_v1.json:video_id_universe")
        if actual_splits_sha != EXPECTED_SPLITS_V1_SHA256:
            split_errors.append("splits_v1.json:sha256")
        errors.extend(split_errors)
        checks["splits_v1"] = {
            "status": "PASS" if not split_errors else "FAIL",
            "sha256": actual_splits_sha,
            "expected_sha256": EXPECTED_SPLITS_V1_SHA256,
            "counts": actual_counts,
            "unique_video_count": len(seen),
        }

    # 2. V1.0 summary.json
    v1_data, err = _load_json_object(v1_summary_path)
    if err is not None or v1_data is None:
        errors.append(f"summary.json:{err}")
        checks["v1_summary"] = {"status": "FAIL", "error": err}
    else:
        v1_errors: list[str] = []
        v1_sha_map = v1_data.get("sha256")
        if not isinstance(v1_sha_map, dict):
            v1_errors.append("summary.json:sha256")
        else:
            recorded_splits_sha = v1_sha_map.get("splits_v1.json")
            if actual_splits_sha is None or recorded_splits_sha != actual_splits_sha:
                v1_errors.append("summary.json:sha256.splits_v1.json")

        if v1_data.get("split_counts") != EXPECTED_V1_SPLIT_COUNTS:
            v1_errors.append("summary.json:split_counts")

        total_rows = v1_data.get("total_manifest_rows")
        if total_rows != EXPECTED_V1_TOTAL_ROWS:
            v1_errors.append("summary.json:total_manifest_rows")

        label_dist = v1_data.get("label_distribution")
        source_dist = v1_data.get("source_type_distribution")
        per_split_labels = v1_data.get("per_split_label_distribution")

        if not isinstance(label_dist, dict) or not all(isinstance(v, int) for v in label_dist.values()):
            v1_errors.append("summary.json:label_distribution")
        elif sum(label_dist.values()) != total_rows or sum(label_dist.values()) != EXPECTED_V1_TOTAL_ROWS:
            v1_errors.append("summary.json:label_distribution_sum")

        if not isinstance(source_dist, dict) or not all(isinstance(v, int) for v in source_dist.values()):
            v1_errors.append("summary.json:source_type_distribution")
        elif sum(source_dist.values()) != total_rows or sum(source_dist.values()) != EXPECTED_V1_TOTAL_ROWS:
            v1_errors.append("summary.json:source_type_distribution_sum")

        if isinstance(label_dist, dict) and isinstance(per_split_labels, dict):
            if set(per_split_labels.keys()) != set(EXPECTED_V1_SPLIT_COUNTS):
                v1_errors.append("summary.json:per_split_label_distribution_keys")
            else:
                reconciled: Counter[str] = Counter()
                for sp in EXPECTED_V1_SPLIT_COUNTS:
                    sp_dist = per_split_labels.get(sp)
                    if not isinstance(sp_dist, dict) or not all(isinstance(v, int) for v in sp_dist.values()):
                        v1_errors.append(f"summary.json:per_split_label_distribution.{sp}")
                        continue
                    for k, v in sp_dist.items():
                        reconciled[str(k)] += v
                expected_label_norm = {str(k): v for k, v in label_dist.items()}
                if dict(reconciled) != expected_label_norm:
                    v1_errors.append("summary.json:per_split_label_distribution_sum")
        else:
            v1_errors.append("summary.json:per_split_label_distribution")

        cvs_audit = v1_data.get("cvs_audit")
        if not isinstance(cvs_audit, dict) or cvs_audit != EXPECTED_V1_CVS_AUDIT:
            v1_errors.append("summary.json:cvs_audit")
        elif sum(int(v) for v in cvs_audit.values()) != 572:
            v1_errors.append("summary.json:cvs_audit_sum")

        if v1_csv_path.is_file():
            expected_csv_sha = v1_sha_map.get("manifest_two_structures_v1.csv") if isinstance(v1_sha_map, dict) else None
            actual_csv_sha = sha256_file(v1_csv_path)
            if expected_csv_sha == actual_csv_sha:
                v1_csv_status = "MATCH"
            else:
                v1_csv_status = "MISMATCH"
                v1_errors.append("summary.json:sha256.manifest_two_structures_v1.csv")
        else:
            v1_csv_status = "NOT_PRESENT_IN_PUBLIC_GIT"

        errors.extend(v1_errors)
        checks["v1_summary"] = {
            "status": "PASS" if not v1_errors else "FAIL",
            "total_manifest_rows": total_rows,
            "cvs_audit_total": sum(cvs_audit.values()) if isinstance(cvs_audit, dict) and all(isinstance(v, int) for v in cvs_audit.values()) else None,
            "manifest_csv_status": v1_csv_status,
        }

    # 3. V2.0 summary_v2.json
    v2_data, err = _load_json_object(v2_summary_path)
    if err is not None or v2_data is None:
        errors.append(f"summary_v2.json:{err}")
        checks["v2_summary"] = {"status": "FAIL", "error": err}
    else:
        v2_errors: list[str] = []
        v2_sha_map = v2_data.get("sha256")
        recorded_top_sha = v2_data.get("v1_splits_sha256")
        if actual_splits_sha is None or recorded_top_sha != actual_splits_sha:
            v2_errors.append("summary_v2.json:v1_splits_sha256")
        if not isinstance(v2_sha_map, dict) or v2_sha_map.get("splits_v1.json") != actual_splits_sha:
            v2_errors.append("summary_v2.json:sha256.splits_v1.json")

        total_rows_v2 = v2_data.get("total_rows")
        total_surg_v2 = v2_data.get("total_surgeries")
        if total_rows_v2 != EXPECTED_V2_TOTAL_ROWS:
            v2_errors.append("summary_v2.json:total_rows")
        if total_surg_v2 != EXPECTED_V2_TOTAL_SURGERIES:
            v2_errors.append("summary_v2.json:total_surgeries")

        per_split = v2_data.get("per_split_counts")
        if not isinstance(per_split, dict) or set(per_split.keys()) != set(EXPECTED_V2_SPLITS):
            v2_errors.append("summary_v2.json:per_split_counts")
        else:
            split_row_sum = 0
            split_surg_sum = 0
            for sp in EXPECTED_V2_SPLITS:
                entry = per_split.get(sp)
                if not isinstance(entry, dict):
                    v2_errors.append(f"summary_v2.json:per_split_counts.{sp}")
                    continue
                sp_rows = entry.get("rows")
                sp_surg = entry.get("surgeries")
                sp_domains = entry.get("domains")
                if not isinstance(sp_rows, int) or not isinstance(sp_surg, int):
                    v2_errors.append(f"summary_v2.json:per_split_counts.{sp}_types")
                    continue
                split_row_sum += sp_rows
                split_surg_sum += sp_surg
                if not isinstance(sp_domains, dict) or sum(sp_domains.values()) != sp_rows:
                    v2_errors.append(f"summary_v2.json:per_split_counts.{sp}_domains_sum")
            if split_row_sum != EXPECTED_V2_TOTAL_ROWS:
                v2_errors.append("summary_v2.json:per_split_rows_sum")
            if split_surg_sum != EXPECTED_V2_TOTAL_SURGERIES:
                v2_errors.append("summary_v2.json:per_split_surgeries_sum")

        per_domain = v2_data.get("per_domain_counts")
        if not isinstance(per_domain, dict) or set(per_domain.keys()) != set(EXPECTED_V2_DOMAINS):
            v2_errors.append("summary_v2.json:per_domain_counts")
        else:
            dom_row_sum = 0
            dom_surg_sum = 0
            for dom in EXPECTED_V2_DOMAINS:
                entry = per_domain.get(dom)
                if not isinstance(entry, dict):
                    v2_errors.append(f"summary_v2.json:per_domain_counts.{dom}")
                    continue
                d_rows = entry.get("rows")
                d_surg = entry.get("surgeries")
                d_splits = entry.get("splits")
                if not isinstance(d_rows, int) or not isinstance(d_surg, int):
                    v2_errors.append(f"summary_v2.json:per_domain_counts.{dom}_types")
                    continue
                dom_row_sum += d_rows
                dom_surg_sum += d_surg
                if not isinstance(d_splits, dict) or sum(d_splits.values()) != d_rows:
                    v2_errors.append(f"summary_v2.json:per_domain_counts.{dom}_splits_sum")
            if dom_row_sum != EXPECTED_V2_TOTAL_ROWS:
                v2_errors.append("summary_v2.json:per_domain_rows_sum")
            if dom_surg_sum != EXPECTED_V2_TOTAL_SURGERIES:
                v2_errors.append("summary_v2.json:per_domain_surgeries_sum")

        task_cov = v2_data.get("task_coverage")
        if not isinstance(task_cov, dict):
            v2_errors.append("summary_v2.json:task_coverage")
        else:
            global_cov = task_cov.get("global")
            split_cov = task_cov.get("per_split")
            if not isinstance(global_cov, dict) or not isinstance(split_cov, dict):
                v2_errors.append("summary_v2.json:task_coverage_structure")
            elif set(split_cov.keys()) != set(EXPECTED_V2_SPLITS):
                v2_errors.append("summary_v2.json:task_coverage.per_split_keys")
            else:
                for flag in EXPECTED_TASK_FLAGS:
                    if flag not in global_cov or not isinstance(global_cov[flag], int):
                        v2_errors.append(f"summary_v2.json:task_coverage.global.{flag}")
                        continue
                    per_split_sum = 0
                    valid_flag = True
                    for sp in EXPECTED_V2_SPLITS:
                        sp_entry = split_cov.get(sp)
                        if not isinstance(sp_entry, dict) or not isinstance(sp_entry.get(flag), int):
                            v2_errors.append(f"summary_v2.json:task_coverage.{sp}.{flag}")
                            valid_flag = False
                            break
                        per_split_sum += sp_entry[flag]
                    if valid_flag and per_split_sum != global_cov[flag]:
                        v2_errors.append(f"summary_v2.json:task_coverage_sum.{flag}")

        if v2_csv_path.is_file():
            expected_csv_sha = v2_sha_map.get("manifest_multitask_v2.csv") if isinstance(v2_sha_map, dict) else None
            actual_csv_sha = sha256_file(v2_csv_path)
            if expected_csv_sha == actual_csv_sha:
                v2_csv_status = "MATCH"
            else:
                v2_csv_status = "MISMATCH"
                v2_errors.append("summary_v2.json:sha256.manifest_multitask_v2.csv")
        else:
            v2_csv_status = "NOT_PRESENT_IN_PUBLIC_GIT"

        errors.extend(v2_errors)
        checks["v2_summary"] = {
            "status": "PASS" if not v2_errors else "FAIL",
            "total_rows": total_rows_v2,
            "total_surgeries": total_surg_v2,
            "manifest_csv_status": v2_csv_status,
        }

    return {
        "status": "PASS" if not errors else "FAIL",
        "splits_v1_sha256": actual_splits_sha,
        "checks": checks,
        "errors": errors,
    }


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


# The synthetic workbook has its own digest, so the builder is called without the pinned one.
V1_SYNTHETIC_BUILD = (
    "import sys; from pathlib import Path; from scripts.build_v1_release import build_v1_1_release as build; "
    "build(raw_root=Path(sys.argv[1]), splits_v1_path=Path(sys.argv[2]), out_dir=Path(sys.argv[3]), "
    "seed=int(sys.argv[4]), expected_workbook_sha256=None)"
)


def verify_synthetic_determinism(seed: int = 42, repo_root: Path | None = None) -> dict[str, Any]:
    """Run deterministic synthetic V1 and V2 double-builds and prove raw inputs stay read-only."""
    root = (repo_root or Path(__file__).resolve().parents[1]).resolve()
    v1_script = root / "scripts" / "build_v1_release.py"
    v2_script = root / "scripts" / "build_v2_release.py"
    splits_path = root / "manifests" / "v1.0" / "splits_v1.json"
    errors: list[str] = []

    if not v1_script.is_file() or not v2_script.is_file():
        return {
            "status": "FAIL",
            "seed": seed,
            "raw_root_unchanged": None,
            "v1_bit_identical": False,
            "v2_bit_identical": False,
            "errors": ["missing_builder_script"],
        }

    with tempfile.TemporaryDirectory(prefix="surgcoach_verify_") as tmp:
        tmp_path = Path(tmp)
        raw_root = tmp_path / "raw"
        black_csv = _create_synthetic_raw_fixture(raw_root)
        raw_digest_before = _tree_digest(raw_root)

        env = {"PYTHONPATH": f"{root / 'src'}:{root}"}
        import os

        full_env = dict(os.environ)
        full_env.update(env)
        full_env["PYTHONDONTWRITEBYTECODE"] = "1"

        v1_out1 = tmp_path / "v1_run1"
        v1_out2 = tmp_path / "v1_run2"
        v2_out1 = tmp_path / "v2_run1"
        v2_out2 = tmp_path / "v2_run2"

        v1_hashes: dict[str, dict[str, str]] = {}
        v2_hashes: dict[str, dict[str, str]] = {}
        v1_summary_checks: dict[str, Any] = {}
        v2_summary_checks: dict[str, Any] = {}

        for label, out_dir in (("run1", v1_out1), ("run2", v1_out2)):
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-c",
                    V1_SYNTHETIC_BUILD,
                    str(raw_root),
                    str(splits_path),
                    str(out_dir),
                    str(seed),
                ],
                cwd=root,
                env=full_env,
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                errors.append(f"v1_{label}_exit_{proc.returncode}:{proc.stderr.strip()[:240]}")
                continue
            expected_files = (
                "manifest_two_structures_v1.csv",
                "segment_ledger_v1_1.csv",
                "surgery_decisions_v1_1.csv",
                "contested_seconds_v1_1.csv",
                "summary.json",
            )
            run_map: dict[str, str] = {}
            for fname in expected_files:
                fpath = out_dir / fname
                if not fpath.is_file():
                    errors.append(f"v1_{label}_missing:{fname}")
                else:
                    run_map[fname] = sha256_file(fpath)
            v1_hashes[label] = run_map

            summary_obj, err = _load_json_object(out_dir / "summary.json")
            if err is not None or summary_obj is None:
                errors.append(f"v1_{label}_summary:{err}")
            else:
                sha_map = summary_obj.get("sha256", {})
                if sha_map.get("splits_v1.json") != sha256_file(splits_path):
                    errors.append(f"v1_{label}_self_hash:splits_v1.json")
                if sha_map.get("manifest_two_structures_v1.csv") != run_map.get(
                    "manifest_two_structures_v1.csv"
                ):
                    errors.append(f"v1_{label}_self_hash:manifest_two_structures_v1.csv")
                if label == "run1":
                    v1_summary_checks = {
                        "trimmed_trailing_phase_rows": summary_obj.get("trimmed_trailing_phase_rows_for_duration_only"),
                        "cvs_audit": summary_obj.get("segment_audit_572"),
                        "eligible_counts": summary_obj.get("eligible_counts"),
                        "total_manifest_rows": summary_obj.get("total_manifest_rows"),
                    }
                    if summary_obj.get("trimmed_trailing_phase_rows_for_duration_only") != {"video15": 1, "video37": 1}:
                        errors.append("v1_run1_trimmed_trailing_phase_rows_mismatch")
                    expected_audit = {
                        "invalid_clock": 2,
                        "surgery_hold": 2,
                        "excluded_overlap": 2,
                        "all_zero_skipped": 0,
                        "explicit_zero": 1,
                        "explicit_cvs": 4,
                    }
                    if any((summary_obj.get("eligible_counts") or {"missing": 1}).values()):
                        errors.append("v1_run1_has_eligible_rows")
                    if summary_obj.get("segment_audit_572") != expected_audit:
                        errors.append("v1_run1_cvs_audit_mismatch")

        v1_bit_identical = (
            "run1" in v1_hashes
            and "run2" in v1_hashes
            and len(v1_hashes["run1"]) == 5
            and v1_hashes["run1"] == v1_hashes["run2"]
        )
        if not v1_bit_identical:
            errors.append("v1_double_build_not_bit_identical")

        if "run1" in v1_hashes and "run2" in v1_hashes:
            for label, v1_dir, out_dir in (("run1", v1_out1, v2_out1), ("run2", v1_out2, v2_out2)):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(v2_script),
                        "--raw-root",
                        str(raw_root),
                        "--v1-1-dir",
                        str(v1_dir),
                        "--splits-v1",
                        str(splits_path),
                        "--t50-black-keys",
                        str(black_csv),
                        "--out-dir",
                        str(out_dir),
                    ],
                    cwd=root,
                    env=full_env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc.returncode != 0:
                    errors.append(f"v2_{label}_exit_{proc.returncode}:{proc.stderr.strip()[:240]}")
                    continue
                expected_files = ("manifest_multitask_v2.csv", "summary_v2.json")
                run_map = {}
                for fname in expected_files:
                    fpath = out_dir / fname
                    if not fpath.is_file():
                        errors.append(f"v2_{label}_missing:{fname}")
                    else:
                        run_map[fname] = sha256_file(fpath)
                v2_hashes[label] = run_map

                summary_obj, err = _load_json_object(out_dir / "summary_v2.json")
                if err is not None or summary_obj is None:
                    errors.append(f"v2_{label}_summary:{err}")
                else:
                    sha_map = summary_obj.get("sha256", {})
                    if sha_map.get("splits_v1.json") != sha256_file(splits_path):
                        errors.append(f"v2_{label}_self_hash:splits_v1.json")
                    if sha_map.get("manifest_multitask_v2.csv") != run_map.get(
                        "manifest_multitask_v2.csv"
                    ):
                        errors.append(f"v2_{label}_self_hash:manifest_multitask_v2.csv")
                    if label == "run1":
                        excl = summary_obj.get("excluded", {})
                        v2_summary_checks = {
                            "total_rows": summary_obj.get("total_rows"),
                            "total_surgeries": summary_obj.get("total_surgeries"),
                            "cholect50_vid56_quarantine_keys": excl.get("cholect50_vid56_quarantine_keys"),
                            "cross_choleact_internal_gap_seconds": excl.get(
                                "cross_choleact_internal_gap_seconds"
                            ),
                        }
                        if excl.get("cholect50_vid56_quarantine_keys") != 1:
                            errors.append("v2_run1_vid56_exclusion_mismatch")
                        if excl.get("cross_choleact_internal_gap_seconds") != 2:
                            errors.append("v2_run1_gap_audit_mismatch")

        v2_bit_identical = (
            "run1" in v2_hashes
            and "run2" in v2_hashes
            and len(v2_hashes["run1"]) == 2
            and v2_hashes["run1"] == v2_hashes["run2"]
        )
        if not v2_bit_identical:
            errors.append("v2_double_build_not_bit_identical")

        raw_digest_after = _tree_digest(raw_root)
        raw_root_unchanged = raw_digest_before == raw_digest_after
        if not raw_root_unchanged:
            errors.append("raw_root_modified_during_build")

    return {
        "status": "PASS" if not errors else "FAIL",
        "seed": seed,
        "raw_root_unchanged": raw_root_unchanged,
        "v1_bit_identical": v1_bit_identical,
        "v2_bit_identical": v2_bit_identical,
        "v1_hashes": v1_hashes.get("run1", {}),
        "v2_hashes": v2_hashes.get("run1", {}),
        "v1_summary_checks": v1_summary_checks,
        "v2_summary_checks": v2_summary_checks,
        "errors": errors,
    }


def _sanitize_logical_name(raw_name: Any, fallback: str) -> str:
    if not isinstance(raw_name, str) or not raw_name.strip():
        return fallback
    candidate = raw_name.strip()
    if PRIVATE_PATH_OR_URL_RE.search(candidate):
        return fallback
    return candidate


def verify_restricted_digests(
    digest_spec_path: Path | None,
    require_restricted: bool = False,
    trusted: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Verify restricted input and output SHA-256 digests without leaking private paths.

    The caller's spec only says where the files are. ``trusted`` says which names and digests
    S51 needs (default: the committed ``configs/s51_trusted_digests.json``). ``PARTIAL`` means
    that every listed file matched its own digest but the list is not the trusted set.

    An item with ``metadata_sha256`` and no path reports ``METADATA_MATCH``: a storage service
    gave the trusted digest, but nobody hashed the file here. It never counts towards ``PASS``.
    """
    if trusted is None:
        trusted = json.loads(TRUSTED_DIGESTS_PATH.read_text(encoding="utf-8"))
    if digest_spec_path is None:
        if require_restricted:
            return {
                "status": "FAIL",
                "reason": "restricted_digest_spec_required",
                "pinned_inputs": [],
                "release_outputs": [],
                "errors": ["restricted_digest_spec_required"],
            }
        return {
            "status": "NOT_RUN",
            "reason": "digest_spec_not_provided",
            "pinned_inputs": [],
            "release_outputs": [],
            "errors": [],
        }

    if not digest_spec_path.is_file():
        return {
            "status": "FAIL",
            "reason": "digest_spec_missing",
            "pinned_inputs": [],
            "release_outputs": [],
            "errors": ["digest_spec_missing"],
        }

    try:
        spec = json.loads(digest_spec_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {
            "status": "FAIL",
            "reason": "digest_spec_invalid_json",
            "pinned_inputs": [],
            "release_outputs": [],
            "errors": ["digest_spec_invalid_json"],
        }

    if not isinstance(spec, dict):
        return {
            "status": "FAIL",
            "reason": "digest_spec_not_object",
            "pinned_inputs": [],
            "release_outputs": [],
            "errors": ["digest_spec_not_object"],
        }

    base_dir_raw = spec.get("base_dir")
    if isinstance(base_dir_raw, str) and base_dir_raw.strip():
        base_dir = Path(base_dir_raw)
    else:
        base_dir = digest_spec_path.parent

    errors: list[str] = []
    results: dict[str, list[dict[str, Any]]] = {"pinned_inputs": [], "release_outputs": []}
    total_items = 0
    names: list[str] = []
    files: list[Path] = []
    digests: list[str] = []
    matched: dict[tuple[str, str], str] = {}

    for section in ("pinned_inputs", "release_outputs"):
        entries = spec.get(section, [])
        if entries is None:
            entries = []
        if not isinstance(entries, list):
            errors.append(f"{section}:not_a_list")
            continue
        for idx, item in enumerate(entries):
            total_items += 1
            fallback = f"{section}_{idx}"
            if not isinstance(item, dict):
                results[section].append({"name": fallback, "status": "INVALID_SPEC"})
                errors.append(f"{section}:{fallback}:INVALID_SPEC")
                continue

            logical_name = _sanitize_logical_name(item.get("name"), fallback)
            trusted_sha = trusted[section].get(logical_name)
            if "metadata_sha256" in item:
                matches = trusted_sha is not None and item["metadata_sha256"] == trusted_sha
                state = "METADATA_MATCH" if matches else "MISMATCH"
                results[section].append({"name": logical_name, "status": state})
                if matches:
                    names.append(logical_name)
                else:
                    errors.append(f"{section}:{logical_name}:MISMATCH")
                continue
            expected_sha = item.get("sha256")
            if not isinstance(expected_sha, str) or not EXPECTED_SHA256_RE.fullmatch(expected_sha.strip()):
                results[section].append({"name": logical_name, "status": "INVALID_SPEC"})
                errors.append(f"{section}:{logical_name}:INVALID_SPEC")
                continue
            expected_norm = expected_sha.strip().lower()

            raw_path = item.get("path")
            raw_rel = item.get("relpath")
            if isinstance(raw_path, str) and raw_path.strip():
                target = Path(raw_path)
            elif isinstance(raw_rel, str) and raw_rel.strip():
                target = base_dir / raw_rel
            else:
                results[section].append({"name": logical_name, "status": "INVALID_SPEC"})
                errors.append(f"{section}:{logical_name}:INVALID_SPEC")
                continue

            try:
                is_file = target.is_file()
            except OSError:
                is_file = False

            if not is_file:
                results[section].append({"name": logical_name, "status": "MISSING"})
                errors.append(f"{section}:{logical_name}:MISSING")
                continue

            try:
                actual_sha = sha256_file(target)
            except OSError:
                results[section].append({"name": logical_name, "status": "MISSING"})
                errors.append(f"{section}:{logical_name}:READ_ERROR")
                continue

            if actual_sha == expected_norm:
                results[section].append({"name": logical_name, "status": "MATCH"})
                names.append(logical_name)
                files.append(target.resolve())
                digests.append(actual_sha)
                matched[section, logical_name] = actual_sha
            else:
                results[section].append({"name": logical_name, "status": "MISMATCH"})
                errors.append(f"{section}:{logical_name}:MISMATCH")

    if total_items == 0:
        errors.append("digest_spec_empty")

    # Matching some files is useful, but it is not S51. Completion needs exactly the trusted
    # names with the trusted digests, each hashed here from its own file.
    gaps: list[str] = []
    for section, rows in results.items():
        if sorted(row["name"] for row in rows) != sorted(trusted[section]):
            gaps.append(f"{section}:incomplete")
        if any(row["status"] == "METADATA_MATCH" for row in rows):
            gaps.append(f"{section}:metadata_only")
        if any(row["status"] == "MATCH" and matched.get((section, row["name"])) != trusted[section].get(row["name"])
               for row in rows):
            gaps.append(f"{section}:not_the_trusted_file")
    for label, values in (("name", names), ("file", files), ("sha256", digests)):
        if len(set(values)) != len(values):
            gaps.append(f"repeated_{label}")
    status = "FAIL" if errors else "PARTIAL" if gaps else "PASS"

    return {
        "status": status,
        "reason": {"FAIL": "verification_failed", "PARTIAL": "incomplete_or_repeated_items", "PASS": "verified"}[status],
        "completion_gaps": gaps,
        "pinned_inputs": results["pinned_inputs"],
        "release_outputs": results["release_outputs"],
        "errors": errors,
    }


def verify_project_setup_suite(repo_root: Path) -> dict[str, Any]:
    """Run tests/test_project_setup.py via stdlib unittest."""
    test_file = repo_root / "tests" / "test_project_setup.py"
    if not test_file.is_file():
        return {"status": "FAIL", "returncode": None, "summary": "missing tests/test_project_setup.py"}

    proc = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "tests/test_project_setup.py"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    combined = (proc.stderr or "") + (proc.stdout or "")
    summary_line = ""
    for line in reversed(combined.splitlines()):
        if line.strip():
            summary_line = line.strip()
            break
    return {
        "status": "PASS" if proc.returncode == 0 else "FAIL",
        "returncode": proc.returncode,
        "summary": summary_line,
    }


def run_pytest_suite(repo_root: Path) -> dict[str, Any]:
    """Optionally run pytest when requested via --run-pytest."""
    if importlib.util.find_spec("pytest") is None:
        return {"status": "NOT_RUN", "reason": "pytest_not_installed"}

    import os

    env = dict(os.environ)
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "tests/",
            "-q",
            "-rs",
            "-p",
            "no:cacheprovider",
        ],
        cwd=repo_root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    failed_lines = [ln.strip() for ln in output.splitlines() if ln.strip().startswith("FAILED ")]
    known_excel_only = bool(failed_lines) and all(
        "test_read_cvs_xlsx_stdlib_inline_str_and_numbers" in ln for ln in failed_lines
    )
    summary_line = ""
    for line in reversed(output.splitlines()):
        if line.strip():
            summary_line = line.strip()
            break
    return {
        "status": "PASS" if proc.returncode == 0 else "FAIL",
        "returncode": proc.returncode,
        "summary": summary_line,
        "failed_tests": failed_lines,
        "known_excel_fixture_failure_only": known_excel_only,
    }


def _validate_json_out_path(out_path: Path, repo_root: Path) -> str | None:
    """Refuse output paths inside manifests/ or targeting Git-tracked files."""
    resolved_out = out_path.resolve()
    resolved_root = repo_root.resolve()
    manifests_dir = (resolved_root / "manifests").resolve()

    if resolved_out == manifests_dir or resolved_out.is_relative_to(manifests_dir):
        return "Refusing to write --json-out inside frozen manifests/ directory."

    if resolved_out.is_relative_to(resolved_root):
        rel = resolved_out.relative_to(resolved_root).as_posix()
        proc = _run_git(resolved_root, "ls-files", "--error-unmatch", "--", rel)
        if proc is not None and proc.returncode == 0:
            return f"Refusing to overwrite Git-tracked file via --json-out: {rel}"

    return None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Automated reproducibility and integrity verifier for SurgCoach (S51a)."
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Path to the SurgCoach repository root.",
    )
    parser.add_argument(
        "--digest-spec",
        type=Path,
        default=None,
        help="Optional untracked JSON spec listing pinned_inputs and release_outputs SHA-256 digests.",
    )
    parser.add_argument(
        "--require-restricted",
        action="store_true",
        default=False,
        help="Fail closed (exit 2) if --digest-spec is omitted or any restricted digest fails.",
    )
    parser.add_argument(
        "--run-pytest",
        action="store_true",
        default=False,
        help="Opt-in full pytest execution when pytest is installed.",
    )
    parser.add_argument("--seed", type=int, default=42, help="Deterministic seed (default: 42).")
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional untracked path to write the JSON verification report.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    repo_root = args.repo_root.resolve()

    if args.json_out is not None:
        safety_error = _validate_json_out_path(args.json_out, repo_root)
        if safety_error is not None:
            print(safety_error, file=sys.stderr)
            return EXIT_CLI_OR_RESTRICTED_ERROR

    env_info = collect_environment_info(repo_root)
    public_res = verify_public_manifests(repo_root)
    synth_res = verify_synthetic_determinism(seed=args.seed, repo_root=repo_root)
    setup_res = verify_project_setup_suite(repo_root)
    restricted_res = verify_restricted_digests(
        args.digest_spec,
        require_restricted=args.require_restricted,
    )
    pytest_res = (
        run_pytest_suite(repo_root)
        if args.run_pytest
        else {"status": "NOT_RUN", "reason": "flag_not_set"}
    )

    verification_tier = (
        "restricted_automated"
        if args.digest_spec is not None and restricted_res["status"] == "PASS"
        else "public_automated"
    )

    report: dict[str, Any] = {
        "schema_version": "1.0",
        "verifier": "scripts/verify_reproducibility.py",
        "seed": args.seed,
        "verification_tier": verification_tier,
        "external_operator_verified": False,
        "environment": env_info,
        "public_manifests": public_res,
        "synthetic_determinism": synth_res,
        "project_setup": setup_res,
        "restricted_digests": restricted_res,
        "pytest": pytest_res,
    }

    serialized = json.dumps(report, indent=2)
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)

    if args.require_restricted and restricted_res["status"] != "PASS":
        return EXIT_CLI_OR_RESTRICTED_ERROR

    core_failed = any(
        section["status"] == "FAIL"
        for section in (public_res, synth_res, setup_res)
    )
    restricted_failed = args.digest_spec is not None and restricted_res["status"] == "FAIL"
    pytest_failed = args.run_pytest and pytest_res["status"] == "FAIL"

    if core_failed or restricted_failed or pytest_failed:
        return EXIT_CHECK_FAILED
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
