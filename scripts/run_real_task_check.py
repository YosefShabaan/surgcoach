"""Read real media and labels for each V2.1 task view and write an aggregate report.

Give only the media you have. A task without media is reported as NOT_RUN.
REAL_DATA_VERIFIED needs view files that equal the committed digests, a correct media identity in
every row, and every media file. The loader then reads a sample of ``--batches`` batches, not all rows.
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
from surgcoach.data.cache_audit import safe_unpack_tar
from surgcoach.data.io_safety import ensure_safe_output_dir
from surgcoach.data.task_views import OPEN_SPLITS, TASKS, TaskViewDataset, verify_view

COMMITTED = Path(__file__).resolve().parents[1] / "manifests" / "v2.1-rc1" / "views_summary.json"

ROOT_OF = {"phase": "cache_root", "tools": "cache_root", "cvs": "cache_root", "triplets": "t50_media", "action": "cache_root"}


def missing_media(dataset: TaskViewDataset) -> int:
    rows, root = dataset.rows, dataset.root
    names = frozenset(zipfile.ZipFile(root).namelist()) if root.suffix.lower() == ".zip" else None
    return sum(r["media_ref"] not in names if names is not None else not (root / dataset.media_path(r["media_ref"])).is_file()
               for r in rows)


def run(args: argparse.Namespace) -> dict[str, object]:
    out = ensure_safe_output_dir(args.out_dir, protected_dirs=(args.views_dir,))
    out.mkdir(parents=True, exist_ok=True)
    target = out / "real_task_report.json"
    target.unlink(missing_ok=True)  # An old result must not stand in for a run that stops.
    if args.cache_root is not None:
        # Always go back to the archives, so that a rejected or changed cache is not used.
        if args.cache_tars is None:
            raise ValueError("--cache-root needs --cache-tars")
        needed = set()  # Test recordings stay closed.
        for task in set(args.tasks) - {"triplets"}:
            with (args.views_dir / f"view_{task}.csv").open(encoding="utf-8", newline="") as handle:
                needed |= {r["video_id"] for r in csv.DictReader(handle) if r["split"] in OPEN_SPLITS}
        unpack_tars_to_local(args.cache_tars, args.cache_root, verify_all_images=True, only=needed)
    if args.t50_tars is not None:
        if args.t50_media is None:
            raise ValueError("--t50-tars needs --t50-media, the local folder to unpack to")
        for tar in sorted(args.t50_tars.glob("VID*.tar")):
            safe_unpack_tar(tar, args.t50_media / "CholecT50" / "videos", verify_all_images=True)
    committed = json.loads(args.trusted_summary.read_text(encoding="utf-8"))
    report: dict[str, object] = {}
    for task in args.tasks:
        root = getattr(args, ROOT_OF[task])
        view = args.views_dir / f"view_{task}.csv"
        summary = verify_view(view)
        for a, b in ((summary, committed), (summary["views"][task], committed["views"][task])):
            key = "manifest_sha256" if "views" in a else "sha256"
            if a[key] != b[key]:
                raise ValueError(f"{view.name}: {key} differs from the committed release")
        for split in OPEN_SPLITS:
            name = f"{task}/{split}"
            with view.open(encoding="utf-8", newline="") as handle:
                labels = sum(r["split"] == split for r in csv.DictReader(handle))
            if not labels:
                report[name] = {"status": "BLOCKED", "labels": 0}
            elif root is None:
                report[name] = {"status": "NOT_RUN", "labels": labels}
            else:
                dataset = TaskViewDataset(view, root, split, window=args.window, split_of=args.split_of)
                missing = missing_media(dataset)
                checked = {"labels": labels, "identities_checked": len(dataset.rows), "missing_media": missing}
                if missing:
                    report[name] = {"status": "FAILED", **checked}
                else:
                    try:
                        loaded = check_loader(dataset, label_key="target", batches=args.batches, workers=args.workers,
                                              timeout=args.timeout)
                        report[name] = {"status": "REAL_DATA_VERIFIED", **checked, **loaded}
                    except Exception as error:  # Report it and go on to the next task.
                        report[name] = {"status": "FAILED", **checked, "error": f"{type(error).__name__}: {error}"[:300]}
            print(name, json.dumps(report[name]), flush=True)
            target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--views-dir", type=Path, required=True)
    parser.add_argument("--cache-root", type=Path, help="Local folder for the unpacked Cholec80 cache")
    parser.add_argument("--cache-tars", type=Path, help="Folder of video*.tar from run_real_data_check.py")
    parser.add_argument("--t50-media", type=Path, help="CholecT50 ZIP, or the folder that holds CholecT50/, with PNG or small JPEG images")
    parser.add_argument("--t50-tars", type=Path, help="Folder of VID*.tar from build_t50_cache.py, unpacked to --t50-media")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--tasks", nargs="+", choices=tuple(TASKS), default=list(TASKS))
    parser.add_argument("--window", type=int, default=8)
    parser.add_argument("--batches", type=int, default=10)
    parser.add_argument("--workers", type=int, default=2, help="DataLoader processes. 0 reads in this process")
    parser.add_argument("--timeout", type=float, default=300, help="Seconds to wait for one batch from a worker")
    parser.set_defaults(trusted_summary=COMMITTED, split_of=None)
    if any(r["status"] == "FAILED" for r in run(parser.parse_args()).values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
