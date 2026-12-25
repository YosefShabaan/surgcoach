"""Audit every released row of V1.1 and V2.1 against the committed digests, the original annotation files and the media.

The labels are read here a second time with small parsers of their own, so a mistake in the builders would show.
Coverage is complete, not sampled: every row, every referenced file and, with ``--decode``, every referenced image.
PASS needs all parts. When one is not asked for, the best result is PARTIAL and the report names what was skipped.
Whether an archive holds the right pictures is another question: check_cache_resolution.py compares with the videos.
Annotation files of test recordings are not opened. The report has counts only.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
from multiprocessing import Pool
from pathlib import Path
import re
import zipfile

from surgcoach.data.cache_audit import VerifiedCache, safe_unpack_tar
from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_bytes, sha256_file
from surgcoach.data.multitask_v2 import PHASE_NAMES
from surgcoach.data.splits import frozen_split_of
from surgcoach.data.task_views import OPEN_SPLITS, TASKS, TaskViewDataset, check_identity, read_view, t50_members, verify_view
from surgcoach.data.two_structures import HELD_SURGERIES
from surgcoach.data.weak_labels import verify_activation

COMMITTED = Path(__file__).resolve().parents[1] / "manifests"
ACTIONS = {"Dissecting": 0, "Exposing": 1, "Cutting": 2, "Suctioning_Irrigating": 3, "Coagulating": 4,
           "Clipping_Unclipping": 5, "Idle": 6}


def rows_of(path: Path) -> list[dict[str, str]]:
    import gzip

    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def source_labels(raw: Path, t50_zip: Path, videos: list[str]) -> dict[str, dict[tuple[str, int], str]]:
    """Read phase, tools, action and triplets of the open recordings straight from the original files."""
    found: dict[str, dict[tuple[str, int], str]] = {t: {} for t in ("phase", "tools", "action", "triplets")}
    for video in videos:
        for number, line in enumerate((raw / "Cholec80/phase_annotations" / f"{video}-phase.txt").read_text().splitlines()[1:]):
            frame, name = line.split()
            if int(frame) != number:
                raise ValueError(f"{video}: phase frames are not 0, 1, 2 and so on")
            if number % 25 == 0:
                found["phase"][video, number // 25] = str(PHASE_NAMES.index(name))
        for line in (raw / "Cholec80/tool_annotations" / f"{video}-tool.txt").read_text().splitlines()[1:]:
            values = line.split()
            if values and int(values[0]) % 25 == 0:
                found["tools"][video, int(values[0]) // 25] = ";".join(values[1:])
    lists = next(iter((raw / "Cross-CholeAct").rglob("Cholec80_Action/csvs/train.csv"))).parent
    for path in sorted(p for p in lists.glob("*.csv") if not p.name.startswith(".")):  # macOS leaves "._" files.
        for line in path.read_text().splitlines():
            if match := re.search(r"/(video\d+)/(\d+)_(\d+)_(\w+)\.mp4 \d+$", line):
                video, minute, second, name = match.groups()
                if video in videos:
                    found["action"][video, int(minute) * 60 + int(second)] = str(ACTIONS[name])
    with zipfile.ZipFile(t50_zip) as archive:
        for name in archive.namelist():
            match = re.fullmatch(r"CholecT50/labels/VID(\d+)\.json", name)
            if match and f"video{match.group(1)}" in videos:
                for key, instances in json.loads(archive.read(name))["annotations"].items():
                    ids = sorted({int(i[0]) for i in instances if 0 <= int(i[0]) < 100})
                    if ids:
                        found["triplets"][f"video{match.group(1)}", int(key)] = ";".join(map(str, ids))
    return found


def workbook_grades(path: Path) -> dict[tuple[str, int], int]:
    """Two Structures grade by sheet and row of the published workbook."""
    import openpyxl

    grades = {}
    for sheet in openpyxl.load_workbook(path):
        header = [str(c.value).strip().lower() for c in sheet[1]]
        column = next(i for i, h in enumerate(header) if "two" in h and "struct" in h)
        for row in sheet.iter_rows(min_row=2):
            if isinstance(row[column].value, (int, float)):
                grades[sheet.title, row[0].row] = int(row[column].value)
    return grades


def decode(paths: list[str]) -> Counter:
    import io

    from PIL import Image

    result: Counter = Counter()
    cache = VerifiedCache()
    for path in map(Path, paths):
        try:
            data = path.read_bytes()
            meta = cache.meta(path.parent)
            result["digest_differs"] += meta is None or sha256_bytes(data) != meta["frame_sha256"].get(path.name)
            with Image.open(io.BytesIO(data)) as image:
                image.load()
                result["decoded"] += 1
                result["wrong_size_or_mode"] += image.size != (256, 256) or image.mode != "RGB"
                result["blank"] += max(high for _, high in image.getextrema()) <= 16
        except Exception:
            result["corrupt"] += 1
    return result


def decode_all(paths: set[str], workers: int) -> dict[str, int]:
    ordered = sorted(paths)
    total: Counter = Counter()
    with Pool(workers) as pool:
        for part in pool.imap_unordered(decode, [ordered[i:i + 500] for i in range(0, len(ordered), 500)]):
            total.update(part)
    return {"files": len(ordered), **{k: int(total[k]) for k in ("decoded", "digest_differs", "corrupt", "wrong_size_or_mode", "blank")}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--t50-zip", type=Path, required=True)
    parser.add_argument("--t50-targets", type=Path, help="Prepared CholecT50 key table, to audit every key")
    parser.add_argument("--v1-1-dir", type=Path, required=True)
    parser.add_argument("--weak-dir", type=Path, required=True)
    parser.add_argument("--v2-1-dir", type=Path, required=True)
    parser.add_argument("--views-dir", type=Path, required=True)
    parser.add_argument("--cache-root", type=Path, required=True)
    parser.add_argument("--t50-media", type=Path, required=True, help="Folder that holds CholecT50/videos with the small cache")
    parser.add_argument("--tars", type=Path, help="Folder of video*.tar")
    parser.add_argument("--t50-tars", type=Path, help="Folder of VID*.tar")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--decode", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    ensure_safe_output_dir(args.out.parent, raw_root=args.raw_root).mkdir(parents=True, exist_ok=True)
    split_of = frozen_split_of()
    report: dict[str, object] = {}
    problems: Counter = Counter()

    # 0. The unpacked images are the archived ones.
    skipped = [name for name, given in (("archives", args.tars and args.t50_tars), ("decode", args.decode), ("cholect50_keys", args.t50_targets))
               if not given]
    if args.tars and args.t50_tars:
        needed = {v for v, s in split_of.items() if s in OPEN_SPLITS}
        for folder, place in ((args.tars, args.cache_root), (args.t50_tars, args.t50_media / "CholecT50/videos")):
            for tar in sorted(folder.glob("*.tar")):
                if tar.stem.replace("VID", "video") in needed:
                    safe_unpack_tar(tar, place)
                    report["archives_checked"] = report.get("archives_checked", 0) + 1

    # 1. Digests, each in its own field, against the committed copies.
    weak = json.loads((COMMITTED / "v1.1-rc1/weak_summary.json").read_text())
    wanted = {args.v1_1_dir / n: d for n, d in weak["source_sha256"].items()}
    wanted[args.weak_dir / "weak_candidate_rows.csv"] = weak["candidate_sha256"]
    v21 = json.loads((COMMITTED / "v2.1-rc1/summary_v2.json").read_text())
    wanted[args.v2_1_dir / "manifest_multitask_v2.csv"] = v21["sha256"]["manifest_multitask_v2.csv"]
    views = json.loads((COMMITTED / "v2.1-rc1/views_summary.json").read_text())
    wanted.update({args.views_dir / f"view_{t}.csv": views["views"][t]["sha256"] for t in TASKS})
    problems["digest"] = sum(sha256_file(p) != d for p, d in wanted.items())
    report["digests_checked"] = len(wanted)

    # 2. Identity of every row, in the wide files and in the views.
    v1_rows = rows_of(args.v1_1_dir / "manifest_two_structures_v1.csv")
    authorization = verify_activation(args.v1_1_dir / "manifest_two_structures_v1.csv", split_of)
    v2_rows = rows_of(args.v2_1_dir / "manifest_multitask_v2.csv")
    for row in v1_rows + v2_rows:
        domain = row.get("domain", "cholec80")
        prefix = "" if domain == "cholec80" else f"{domain}/"
        problems["path"] += row["img_relpath"] != f"{prefix}{row['video_id']}/{int(row['timestamp_sec']):06d}.jpg"
        problems["frame"] += int(row["frame_idx"]) != 25 * int(row["timestamp_sec"])
        problems["split"] += domain == "cholec80" and split_of.get(row["video_id"]) != row["split"]
        active = any(row.get(c, "0") != "0" for c in (*TASKS.values(), "target_valid", "training_eligible", "evaluation_eligible"))
        problems["held_active"] += row["video_id"] in HELD_SURGERIES and active
        problems["joint_active"] += row.get("joint_training_eligible", "0") != "0"
    report["rows_checked"] = {"v1_1": len(v1_rows), "v2_1": len(v2_rows)}
    if args.t50_targets:
        table = rows_of(args.t50_targets)
        for row in table:
            problems["t50_key"] += row["png_member"] != f"CholecT50/videos/{row['vid']}/{int(row['source_key']):06d}.png"
        t50_members(table)
        report["rows_checked"]["cholect50_keys"] = len(table)

    # 3. Every released label against the original annotation file, and every original label accounted for.
    open_videos = sorted(v for v, s in split_of.items() if s in OPEN_SPLITS and v not in HELD_SURGERIES)
    source = source_labels(args.raw_root, args.t50_zip, open_videos)
    media: dict[str, set[str]] = {"cholec80": set(), "cholect50": set()}
    report["views"] = {}
    for task in TASKS:
        path = args.views_dir / f"view_{task}.csv"
        verify_view(path)
        entry = {}
        for split in OPEN_SPLITS:
            if not views["views"][task].get(split, {}).get("samples"):
                entry[split] = {"samples": 0}
                continue
            rows = read_view(path, split)
            root = args.t50_media if task == "triplets" else args.cache_root
            dataset = TaskViewDataset(path, root, split)
            files = {str(root / dataset.media_path(r["media_ref"])) for r in rows}
            missing = sum(not Path(f).is_file() for f in files)
            media["cholect50" if task == "triplets" else "cholec80"] |= files
            released = {(r["video_id"], int(r["timestamp_sec"])): r["target"] for r in rows}
            differ = sum(source[task].get(key) != target for key, target in released.items())
            unreleased = [k for k in source[task] if split_of[k[0]] == split and k not in released]
            problems["label"] += differ
            problems["label_not_released"] += len(unreleased) if task != "triplets" else 0
            problems["missing_media"] += missing
            entry[split] = {"samples": len(rows), "labels_equal_to_source": len(rows) - differ, "missing_media": missing,
                            "source_labels_not_released": len(unreleased)}
        report["views"][task] = entry
    black = {(r["video_id"], int(r["timestamp_sec"])) for r in v2_rows if r["is_black_frame"] == "1"}
    released_triplets = {(r["video_id"], int(r["timestamp_sec"])) for r in v2_rows if r["has_triplets"] == "1"}
    lost = [k for k in source["triplets"] if k not in released_triplets]
    report["triplet_labels_left_out"] = {"black_image": sum(k in black for k in lost), "other": sum(k not in black for k in lost)}
    problems["label_not_released"] += report["triplet_labels_left_out"]["other"]
    # The wide file too, both ways: no label that the source lacks, and none lost.
    column = {"phase": ("has_phase", "phase_id"), "tools": ("has_tools", "tool_vec"), "action": ("has_action", "action_id"),
              "triplets": ("has_triplets", "triplet_ids")}
    for row in v2_rows:
        if row["split"] in OPEN_SPLITS and row["domain"] == "cholec80" and row["surgery_hold"] == "0":
            key = (row["video_id"], int(row["timestamp_sec"]))
            for task, (flag, value) in column.items():
                expected = source[task].get(key) if not (task == "triplets" and key in black) else None
                problems["wide_label"] += (row[value] if row[flag] == "1" else None) != expected

    # 4. The inactive Two Structures candidate against the workbook.
    grades = workbook_grades(args.raw_root / "Cholec80-CVS/cholec80-CVS.xlsx")
    ledger = {r["segment_id"]: r for r in rows_of(args.v1_1_dir / "segment_ledger_v1_1.csv")}
    candidate = rows_of(args.weak_dir / "weak_candidate_rows.csv")
    for row in candidate:
        segment = ledger[row["segment_id"]]
        problems["cvs_grade"] += grades.get((segment["sheet"], int(segment["excel_row"]))) != int(row["weak_label"])
        problems["cvs_active"] += row["active"] != "0"
        row.update(task="phase", domain="cholec80", media="cholec80_1fps_cache", media_ref=row["img_relpath"],
                   past_only_until_sec=row["timestamp_sec"])
        check_identity(row, split_of)
        media["cholec80"].add(str(args.cache_root / row["img_relpath"]))
    report["v1_1_candidate"] = {"rows": len(candidate), "authorization": authorization,
                                "missing_media": sum(not (args.cache_root / r["img_relpath"]).is_file() for r in candidate)}
    problems["missing_media"] += report["v1_1_candidate"]["missing_media"]

    # 5. Every referenced image, once.
    report["media_files"] = {k: len(v) for k, v in media.items()}
    if args.decode:
        report["decoded"] = {k: decode_all(v, args.workers) for k, v in media.items()}
        for part in report["decoded"].values():
            problems["image"] += part["corrupt"] + part["wrong_size_or_mode"] + part["digest_differs"]
        problems["blank_triplet_image"] += report["decoded"]["cholect50"]["blank"]
    report["problems"] = {k: int(v) for k, v in sorted(problems.items())}
    report["skipped"] = skipped
    report["status"] = "FAILED" if sum(problems.values()) else "PARTIAL" if skipped else "PASS"
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    raise SystemExit(report["status"] == "FAILED")


if __name__ == "__main__":
    main()
