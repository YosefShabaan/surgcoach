"""Read real media and labels for each V2.1 task view and write an aggregate report.

Give only the media you have. A task without media is reported as NOT_RUN.
Cached images are compared with their recorded digests. The source videos are not read again:
run_real_data_check.py does that.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import zipfile

from scripts.run_real_data_check import check_loader
from scripts.extract_1fps_cache_v1 import unpack_tars_to_local
from surgcoach.data.io_safety import ensure_safe_output_dir
from surgcoach.data.task_views import OPEN_SPLITS, TASKS, TaskViewDataset

ROOT_OF = {"phase": "cache_root", "tools": "cache_root", "cvs": "cache_root", "triplets": "t50_media", "action": "action_media"}


def missing_media(rows: list[dict[str, str]], root: Path) -> int:
    names = frozenset(zipfile.ZipFile(root).namelist()) if root.suffix.lower() == ".zip" else None
    return sum(r["media_ref"] not in names if names is not None else not (root / r["media_ref"]).is_file() for r in rows)


def run(args: argparse.Namespace) -> dict[str, object]:
    out = ensure_safe_output_dir(args.out_dir, protected_dirs=(args.views_dir,))
    out.mkdir(parents=True, exist_ok=True)
    if args.cache_root is not None:
        # Always go back to the archives, so that a rejected or changed cache is not used.
        if args.cache_tars is None:
            raise ValueError("--cache-root needs --cache-tars")
        unpack_tars_to_local(args.cache_tars, args.cache_root, verify_all_images=True)
    report: dict[str, object] = {}
    for task in args.tasks:
        root = getattr(args, ROOT_OF[task])
        for split in OPEN_SPLITS:
            name = f"{task}/{split}"
            with (args.views_dir / f"view_{task}.csv").open(encoding="utf-8", newline="") as handle:
                labels = sum(r["split"] == split for r in csv.DictReader(handle))
            if not labels:
                report[name] = {"status": "BLOCKED", "labels": 0}
            elif root is None:
                report[name] = {"status": "NOT_RUN", "labels": labels}
            else:
                dataset = TaskViewDataset(args.views_dir / f"view_{task}.csv", root, split, window=args.window)
                missing = missing_media(dataset.rows, root)
                if missing:
                    report[name] = {"status": "FAILED", "labels": labels, "missing_media": missing}
                else:
                    report[name] = {"status": "REAL_DATA_VERIFIED", "labels": labels, "missing_media": 0,
                                    **check_loader(dataset, label_key="target", batches=args.batches, clip=task == "action")}
            print(name, json.dumps(report[name]), flush=True)
    (out / "real_task_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--views-dir", type=Path, required=True)
    parser.add_argument("--cache-root", type=Path, help="Local folder for the unpacked Cholec80 cache")
    parser.add_argument("--cache-tars", type=Path, help="Folder of video*.tar from run_real_data_check.py")
    parser.add_argument("--t50-media", type=Path, help="CholecT50 ZIP, or the folder that holds CholecT50/")
    parser.add_argument("--action-media", type=Path, help="Folder that holds Cholec80_Action/")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--tasks", nargs="+", choices=tuple(TASKS), default=list(TASKS))
    parser.add_argument("--window", type=int, default=8)
    parser.add_argument("--batches", type=int, default=10)
    if any(r["status"] == "FAILED" for r in run(parser.parse_args()).values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
