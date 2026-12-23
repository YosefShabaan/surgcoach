"""Write one single-source view per task from a V2.1 build.

The files hold training and validation rows. Test and out-of-domain rows are only counted.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from pathlib import Path

from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_file, write_verified_text
from surgcoach.data.task_views import COLUMNS, OPEN_SPLITS, TASKS, action_clips, build_view, t50_members, view_counts


def rows_of(path: Path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as handle:
        yield from csv.DictReader(handle)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v2-1-dir", type=Path, required=True)
    parser.add_argument("--t50-targets", type=Path, required=True)
    parser.add_argument("--action-lists", type=Path, required=True, help="Folder cross_CholeAct with both action sources")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--extra-recordings", action="store_true", help="Owner decision: admit five CholecT50 recordings")
    args = parser.parse_args()
    out = ensure_safe_output_dir(args.out_dir, protected_dirs=(args.v2_1_dir,))
    manifest_path = args.v2_1_dir / "manifest_multitask_v2.csv"
    recorded = json.loads((args.v2_1_dir / "summary_v2.json").read_text(encoding="utf-8"))
    digest = sha256_file(manifest_path)
    if digest not in json.dumps(recorded):
        raise SystemExit("The manifest does not match the digest in its summary")
    manifest = list(rows_of(manifest_path))
    lines = [line for source in ("Cholec80_Action", "CholeCANE_Action") for name in ("train", "val", "test")
             for path in [args.action_lists / source / "csvs" / f"{name}.csv"] if path.is_file()
             for line in path.read_text(encoding="utf-8").splitlines()]
    media = {"members": t50_members(rows_of(args.t50_targets)), "clips": action_clips(lines)}
    summary = {"manifest_sha256": digest, "extra_recordings": args.extra_recordings, "views": {}}
    for task in TASKS:
        view = build_view(manifest, task, extra_recordings=args.extra_recordings, **media)
        text = io.StringIO()
        writer = csv.DictWriter(text, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(r for r in view if r["split"] in OPEN_SPLITS)  # Sealed targets are not copied.
        summary["views"][task] = {"sha256": write_verified_text(out / f"view_{task}.csv", text.getvalue()), **view_counts(view)}
    write_verified_text(out / "views_summary.json", json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
