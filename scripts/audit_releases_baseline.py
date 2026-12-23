"""Standalone baseline audit for SurgCoach releases V1.0, V2.0, and V3.0.

Verifies immutable input SHA-256 digests, report folder manifests, structural
invariants across all three releases (including a full streaming recount of V3
JSONL), and reproduces known label-hygiene findings strictly on V1.0 training
records without inspecting held-out test images, labels, QA text, or offsets.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

EXPECTED_SHA256 = {
    "splits_v1.json": "a28ef4212881240a9c1bad0a66b92ebb83e1498adfa9b6517405440287ea2764",
    "manifest_two_structures_v1.csv": "30536b093d5dd1bfdeecaccd5978d09fec47db39a3d6eb9b0313f9f24bb98b06",
    "manifest_multitask_v2.csv": "57db7e08585320846983cb03ac592528891d06ee8f2a72342db459e26676f84c",
    "manifest_vqa_v3.jsonl": "a37191b4bcd214f799aad8dbf74a358079c982eb485edb1dac4c81aa40a9409b",
    "cholec80-CVS.xlsx": "db257831b3967e3b5da96f3a2eb4481cc8b64737c3b2aff6f00b8b93a7a92b7d",
}

HELD_SURGERIES = frozenset({"video15", "video37"})


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_report_manifest(report_dir: Path) -> dict[str, Any]:
    """Verify manifest.json suffix and SHA-256 digests of files in a report folder."""
    manifest_path = report_dir / "manifest.json"
    if not manifest_path.is_file():
        return {"folder": report_dir.name, "status": "MISSING_MANIFEST", "verified": False}
    raw = manifest_path.read_bytes()
    manifest_sha12 = hashlib.sha256(raw).hexdigest()[:12]
    data = json.loads(raw.decode("utf-8"))
    digests = data.get("sha256", data)
    checked = 0
    mismatches: list[str] = []
    for fname, expected in digests.items():
        if not isinstance(expected, str) or len(expected) != 64:
            continue
        fpath = report_dir / fname
        if not fpath.is_file() or sha256_file(fpath) != expected:
            mismatches.append(fname)
        checked += 1
    suffix_ok = report_dir.name.endswith(manifest_sha12)
    return {
        "folder": report_dir.name,
        "manifest_sha12": manifest_sha12,
        "suffix_matches": suffix_ok,
        "files_checked": checked,
        "mismatches": mismatches,
        "verified": suffix_ok and not mismatches,
    }


def _read_workbook_rows_minimal(xlsx_path: Path) -> dict[int, dict[str, int]]:
    """Read raw numeric cells and physical Excel row indices from Sheet1."""
    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    rows: dict[int, dict[str, int]] = {}
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        sheet = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
        for row_el in sheet.findall(".//s:sheetData/s:row", ns)[1:]:
            er = int(row_el.attrib["r"])
            vals: dict[str, int] = {}
            for cell in row_el.findall("s:c", ns):
                ref = cell.attrib.get("r", "")
                col = "".join(ch for ch in ref if ch.isalpha())
                v_el = cell.find("s:v", ns)
                if v_el is not None and v_el.text is not None:
                    vals[col] = int(v_el.text)
            rows[er] = {
                "excel_row": er,
                "video_num": vals["A"],
                "start_s": vals["C"] * 60 + vals["D"],
                "end_s": vals["E"] * 60 + vals["F"],
                "two_structures": vals["G"],
                "cystic_plate": vals["H"],
                "hepatocystic_triangle": vals["I"],
                "total_score": vals["J"],
            }
    return rows


def run_baseline_audit(
    *,
    splits_v1_path: Path,
    manifest_v1_path: Path,
    manifest_v2_path: Path,
    manifest_v3_path: Path,
    workbook_path: Path,
    evidence_root: Path,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    # 1. Immutable SHA-256 verification
    file_map = {
        "splits_v1.json": splits_v1_path,
        "manifest_two_structures_v1.csv": manifest_v1_path,
        "manifest_multitask_v2.csv": manifest_v2_path,
        "manifest_vqa_v3.jsonl": manifest_v3_path,
        "cholec80-CVS.xlsx": workbook_path,
    }
    digests: dict[str, dict[str, Any]] = {}
    for name, path in file_map.items():
        actual = sha256_file(path)
        expected = EXPECTED_SHA256[name]
        digests[name] = {"actual": actual, "expected": expected, "match": actual == expected}

    # 2. Verify consumed report folder manifests
    report_checks = [
        verify_report_manifest(evidence_root / folder)
        for folder in (
            "cholec80_hold_impact_ab093c77624e",
            "cvs_segment_review_c0bad0d5ef02",
            "surgery_groups_3861edf822f3",
        )
    ]

    # 3. Structural check on frozen splits_v1.json
    splits_v1 = json.loads(splits_v1_path.read_text(encoding="utf-8"))
    v1_map: dict[str, str] = {}
    split_overlaps = 0
    for sp, vids in splits_v1.items():
        for v in vids:
            if v in v1_map:
                split_overlaps += 1
            v1_map[v] = sp

    # 4. Structural check on V1.0 + TRAIN-ONLY label hygiene audit
    v1_rows_total = 0
    v1_dups = 0
    v1_drift = 0
    v1_split_vids: dict[str, set[str]] = {}
    v1_seen: set[tuple[str, int]] = set()
    v1_train_rows: list[dict[str, str]] = []
    v1_train_counts_by_source: Counter[str] = Counter()

    with manifest_v1_path.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            v1_rows_total += 1
            vid = r["video_id"]
            sec = int(r["timestamp_sec"])
            sp = r["split"]
            key = (vid, sec)
            if key in v1_seen:
                v1_dups += 1
            v1_seen.add(key)
            if v1_map.get(vid) != sp:
                v1_drift += 1
            v1_split_vids.setdefault(sp, set()).add(vid)
            if sp == "train":
                v1_train_rows.append(r)
                v1_train_counts_by_source[r["source_type"]] += 1

    # Load segment_decisions.csv (verified report) for TRAIN-ONLY hygiene reproduction
    wb_rows = _read_workbook_rows_minimal(workbook_path)
    dec_path = evidence_root / "cvs_segment_review_c0bad0d5ef02" / "segment_decisions.csv"
    dec_by_er: dict[int, dict[str, str]] = {}
    with dec_path.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            dec_by_er[int(r["excel_row"])] = r

    train_vids = set(splits_v1["train"])
    train_overlap_keys: set[tuple[str, int]] = set()
    train_pos_ts_keys: set[tuple[str, int]] = set()
    train_pos_total_keys: set[tuple[str, int]] = set()
    train_all_zero_keys: set[tuple[str, int]] = set()
    train_other_pos_keys: set[tuple[str, int]] = set()

    for er, w in wb_rows.items():
        vid = f"video{w['video_num']:02d}"
        if vid not in train_vids:
            continue
        dec = dec_by_er[er]
        if dec["clock_valid"] != "True":
            continue
        for sec in range(w["start_s"], w["end_s"] + 1):
            key = (vid, sec)
            if dec["review_action"] == "HOLD_OVERLAP":
                train_overlap_keys.add(key)
            if w["two_structures"] > 0:
                train_pos_ts_keys.add(key)
            if w["total_score"] > 0:
                train_pos_total_keys.add(key)
            if w["total_score"] == 0:
                train_all_zero_keys.add(key)
            elif w["two_structures"] == 0:
                train_other_pos_keys.add(key)

    held_train_keys = {
        (r["video_id"], int(r["timestamp_sec"]))
        for r in v1_train_rows
        if r["video_id"] in HELD_SURGERIES
    }
    held_train_by_source = Counter(
        r["source_type"] for r in v1_train_rows if r["video_id"] in HELD_SURGERIES
    )
    bg_train_keys = {
        (r["video_id"], int(r["timestamp_sec"]))
        for r in v1_train_rows
        if r["source_type"] == "background_calot"
    }
    bg_in_overlap_keys = bg_train_keys & train_overlap_keys
    bg_in_overlap_pos_ts = bg_in_overlap_keys & train_pos_ts_keys
    bg_in_overlap_pos_total = bg_in_overlap_keys & train_pos_total_keys

    exp_zero_train_keys = {
        (r["video_id"], int(r["timestamp_sec"]))
        for r in v1_train_rows
        if r["source_type"] == "explicit_zero"
    }
    exp_zero_unheld_all_zero = (exp_zero_train_keys - held_train_keys) & train_all_zero_keys
    exp_zero_held_all_zero = (exp_zero_train_keys & held_train_keys) & train_all_zero_keys
    exp_zero_other_pos = exp_zero_train_keys & train_other_pos_keys

    # 5. Structural check on V2.0 (no sealed test content inspection)
    v2_rows_total = 0
    v2_dups = 0
    v2_drift = 0
    v2_seen: set[tuple[str, int]] = set()
    v2_all_vids: set[str] = set()
    v2_domains: Counter[str] = Counter()
    v2_split_vids: dict[str, set[str]] = {}
    v2_held_rows = 0
    v2_overlap_bg_cvs1 = 0
    v2_bad_clock = 0
    with manifest_v2_path.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            v2_rows_total += 1
            vid = r["video_id"]
            sec = int(r["timestamp_sec"])
            sp = r["split"]
            dom = r["domain"]
            v2_all_vids.add(vid)
            v2_domains[dom] += 1
            v2_split_vids.setdefault(sp, set()).add(vid)
            if int(r["frame_idx"]) != sec * 25:
                v2_bad_clock += 1
            key = (vid, sec)
            if key in v2_seen:
                v2_dups += 1
            v2_seen.add(key)
            if dom == "cholec80" and v1_map.get(vid) != sp:
                v2_drift += 1
            if vid in HELD_SURGERIES:
                v2_held_rows += 1
            if key in bg_in_overlap_keys and int(r["has_cvs"]) == 1 and int(r["two_structures"]) == 0:
                v2_overlap_bg_cvs1 += 1

    # 6. Full independent streaming recount of V3.0 JSONL (structural only, NO QA content inspected!)
    v3_rows_total = 0
    v3_blank_qa = 0
    v3_drift = 0
    v3_bad_clock = 0
    v3_all_vids: set[str] = set()
    v3_split_vids: dict[str, set[str]] = {}
    v3_datasets: Counter[str] = Counter()
    v3_dup_sample_ids = 0
    seen_sids_by_ds: dict[str, set[str]] = {}
    with manifest_v3_path.open("r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            rec = json.loads(line)
            v3_rows_total += 1
            ds = rec["dataset"]
            sid = rec["sample_id"]
            s_set = seen_sids_by_ds.setdefault(ds, set())
            if sid in s_set:
                v3_dup_sample_ids += 1
            s_set.add(sid)
            vid = rec["video_id"]
            sp = rec["split"]
            dom = rec["domain"]
            v3_all_vids.add(vid)
            v3_split_vids.setdefault(sp, set()).add(vid)
            v3_datasets[ds] += 1
            if not str(rec["question"]).strip() or not str(rec["answer"]).strip():
                v3_blank_qa += 1
            if rec["frame_idx"] < 0 or rec["timestamp_sec"] < 0:
                v3_bad_clock += 1
            if dom == "cholec80" and v1_map.get(vid) != sp:
                v3_drift += 1

    def _cross_split_leakage(sp_map: dict[str, set[str]]) -> int:
        keys = sorted(sp_map)
        overlap = 0
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                overlap += len(sp_map[keys[i]] & sp_map[keys[j]])
        return overlap

    cache_exists = bool(cache_dir is not None and cache_dir.exists())

    return {
        "audit_type": "baseline_v1_v2_v3_readonly",
        "immutable_digests": digests,
        "all_immutable_digests_match": all(d["match"] for d in digests.values()),
        "report_manifest_checks": report_checks,
        "splits_v1_structural": {
            "counts": {k: len(v) for k, v in splits_v1.items()},
            "unique_ids": len(v1_map),
            "overlaps": split_overlaps,
        },
        "v1_0_structural": {
            "total_rows": v1_rows_total,
            "unique_ids": sum(len(v) for v in v1_split_vids.values()),
            "duplicate_keys": v1_dups,
            "split_drift_vs_v1": v1_drift,
            "cross_split_overlaps": _cross_split_leakage(v1_split_vids),
        },
        "v1_0_train_label_findings": {
            "scope": "V1.0 train split ONLY (50 surgeries; sealed test excluded from label inspection)",
            "v1_train_total_rows": len(v1_train_rows),
            "v1_train_by_source_type": dict(v1_train_counts_by_source),
            "held_surgeries": {
                "videos": sorted(HELD_SURGERIES),
                "v1_train_rows": len(held_train_keys),
                "v1_train_by_source_type": dict(held_train_by_source),
                "v2_rows": v2_held_rows,
            },
            "background_calot_in_held_overlaps": {
                "denominator_train_background_calot": len(bg_train_keys),
                "affected_distinct_seconds": len(bg_in_overlap_keys),
                "affected_train_surgeries": len({v for v, _ in bg_in_overlap_keys}),
                "intersecting_two_structures_positive_segment": len(bg_in_overlap_pos_ts),
                "intersecting_total_positive_segment": len(bg_in_overlap_pos_total),
                "carried_into_v2_with_has_cvs_1_label_0": v2_overlap_bg_cvs1,
                "overlap_with_held_surgeries": len(bg_in_overlap_keys & held_train_keys),
            },
            "explicit_zero_partition": {
                "denominator_train_explicit_zero": len(exp_zero_train_keys),
                "unheld_all_zero_skipped": len(exp_zero_unheld_all_zero),
                "held_all_zero_skipped": len(exp_zero_held_all_zero),
                "other_criterion_positive": len(exp_zero_other_pos),
                "unaccounted": len(
                    exp_zero_train_keys
                    - exp_zero_unheld_all_zero
                    - exp_zero_held_all_zero
                    - exp_zero_other_pos
                ),
            },
        },
        "v2_0_structural": {
            "total_rows": v2_rows_total,
            "unique_ids": len(v2_all_vids),
            "rows_by_domain": dict(sorted(v2_domains.items())),
            "duplicate_keys": v2_dups,
            "bad_clock_rows": v2_bad_clock,
            "split_drift_vs_v1": v2_drift,
            "cross_split_overlaps": _cross_split_leakage(v2_split_vids),
        },
        "v3_0_structural": {
            "total_rows_recounted": v3_rows_total,
            "unique_ids": len(v3_all_vids),
            "rows_by_dataset": dict(sorted(v3_datasets.items())),
            "duplicate_sample_ids": v3_dup_sample_ids,
            "blank_q_or_a": v3_blank_qa,
            "bad_clock_rows": v3_bad_clock,
            "split_drift_vs_v1": v3_drift,
            "cross_split_overlaps": _cross_split_leakage(v3_split_vids),
        },
        "cache_1fps_v1_tars": {
            "path_checked": str(cache_dir) if cache_dir is not None else None,
            "exists": cache_exists,
            "status": "PRESENT_UNVERIFIED" if cache_exists else "BLOCKED_CACHE_NOT_EXTRACTED",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run standalone read-only baseline audit.")
    parser.add_argument("--splits-v1", type=Path, required=True)
    parser.add_argument("--manifest-v1", type=Path, required=True)
    parser.add_argument("--manifest-v2", type=Path, required=True)
    parser.add_argument("--manifest-v3", type=Path, required=True)
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, default=None)
    parser.add_argument("--out-json", type=Path, required=True)
    args = parser.parse_args()

    result = run_baseline_audit(
        splits_v1_path=args.splits_v1,
        manifest_v1_path=args.manifest_v1,
        manifest_v2_path=args.manifest_v2,
        manifest_v3_path=args.manifest_v3,
        workbook_path=args.workbook,
        evidence_root=args.evidence_root,
        cache_dir=args.cache_dir,
    )
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
