"""One step after the project lead accepts S53: activate V1.1 and rebuild V2.1 and its tables with the CVS task.

    python scripts/activate_two_structures.py --v1-1-dir <v1.1-rc1> --raw-root <cholec> --t50-targets <csv.gz> \\
        --t50-black-keys <csv> --v1-0-manifest <csv> --out <new empty folder> [--acceptance <record.json>]

Without ``--acceptance`` nothing is activated. It checks the inputs and prints the record that the lead fills in.
With it, everything goes to a new folder and the inactive release stays as it is. The 96 segments under review,
the five extra recordings and joint training stay closed. Phase, tools, action and triplets must not change by a byte.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
from pathlib import Path
import sys

from scripts import build_task_views, build_v1_weak_candidate, build_v2_release
from surgcoach.data.io_safety import ensure_safe_output_dir
from surgcoach.data.splits import SPLIT_FILE

MANIFESTS = Path(__file__).resolve().parents[1] / "manifests"


def call(module, *args: object) -> None:
    """Run a builder with its own command line. Its long report is not needed here."""
    before = sys.argv
    sys.argv = [module.__file__, *map(str, args)]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            module.main()
    finally:
        sys.argv = before


def run(args: argparse.Namespace, committed: Path = MANIFESTS) -> dict[str, object]:
    released = json.loads((committed / "v1.1-rc1/weak_summary.json").read_text(encoding="utf-8"))
    views = json.loads((committed / "v2.1-rc1/views_summary.json").read_text(encoding="utf-8"))["views"]
    out = ensure_safe_output_dir(args.out, raw_root=args.raw_root, protected_dirs=(args.v1_1_dir,))
    if out.exists() and any(out.iterdir()):
        raise ValueError("Use a new, empty folder")
    inactive = build_v1_weak_candidate.build(args.v1_1_dir, SPLIT_FILE, out / "inactive")
    if (inactive["candidate_sha256"], inactive["policy_sha256"]) != (released["candidate_sha256"], released["policy_sha256"]):
        raise ValueError("The candidate is not the released one")
    if args.acceptance is None:
        return {"active": False, "record_for_the_project_lead": {
            "policy_id": inactive["policy"]["policy_id"], "policy_sha256": inactive["policy_sha256"],
            "candidate_sha256": inactive["candidate_sha256"], "uses": ["training", "validation"], "accepted_by": "", "accepted_on": ""}}
    v1, v2, tables = out / "v1.1-active", out / "v2.1-active", out / "tables"
    eligible = build_v1_weak_candidate.build(args.v1_1_dir, SPLIT_FILE, v1, args.acceptance)["eligible_rows"]
    call(build_v2_release, "--raw-root", args.raw_root, "--v1-1-dir", v1, "--splits-v1", SPLIT_FILE, "--t50-targets", args.t50_targets,
         "--t50-black-keys", args.t50_black_keys, "--v1-0-manifest", args.v1_0_manifest, "--out-dir", v2)
    call(build_task_views, "--v2-1-dir", v2, "--t50-targets", args.t50_targets, "--action-lists",
         args.raw_root / "Cross-CholeAct/metadata/cross_CholeAct", "--out-dir", tables)
    summary = json.loads((tables / "views_summary.json").read_text(encoding="utf-8"))
    if changed := [t for t in ("phase", "tools", "action", "triplets") if summary["views"][t]["sha256"] != views[t]["sha256"]]:
        raise ValueError(f"Other tasks changed: {changed}")
    cvs = {split: summary["views"]["cvs"].get(split, {}).get("samples", 0) for split in ("train", "val")}
    if cvs != {"train": eligible["training"], "val": eligible["validation"]} or summary["extra_recordings"]:
        raise ValueError("The CVS table is not exactly the accepted rows")
    if json.loads((v2 / "summary_v2.json").read_text(encoding="utf-8"))["joint_training_eligible_rows"]:
        raise ValueError("Joint training must stay closed")
    return {"active": True, "cvs_samples": cvs, "tables": str(tables)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("v1-1-dir", "raw-root", "t50-targets", "t50-black-keys", "v1-0-manifest", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--acceptance", type=Path, help="Record written by the project lead")
    print(json.dumps(run(parser.parse_args()), indent=1))


if __name__ == "__main__":
    main()
