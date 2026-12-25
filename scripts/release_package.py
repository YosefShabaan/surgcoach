"""List the private data release with digests, or bring it to a local disk and check it.

    release_package.py make  --root <private folder>                  writes release_manifest.json there
    release_package.py stage --root <private folder> --local <folder> copies, checks and unpacks

Stage refuses a file that differs from the list. It can run again after a stop: finished files are kept.
It never copies images of a test or held recording, or a table that has test rows.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from surgcoach.data.cache_audit import safe_unpack_tar
from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_file, write_verified_text
from surgcoach.data.splits import SPLIT_SHA256, frozen_split_of
from surgcoach.data.two_structures import HELD_SURGERIES

NAME = "release_manifest.json"
VERSION = "surgcoach-data/2026-12-25"
# folder: (version, what it is, what it was made from, file patterns)
PARTS = {
    "v1.1-rc1": ("v1.1-rc1", "Two Structures build, no active label", ["Cholec80-CVS", "Cholec80 phases", "frozen split"], ("*.csv", "*.json")),
    "v1.1-weak": ("two-structures-source-weak/1", "Inactive Two Structures candidate, waits for S53", ["v1.1-rc1"], ("*.csv", "*.json")),
    "v2.1-rc1": ("v2.1-rc1", "Wide multitask manifest", ["v1.1-rc1", "Cholec80", "CholecT50", "Cross-CholeAct"], ("*.csv", "*.json")),
    "v2.1-views-r2": ("surgcoach-views/2", "One table per task. Train from these", ["v2.1-rc1"], ("*.csv", "*.json")),
    "cache_1fps_v1_tars": ("surgcoach_1fps_tar_v1.2", "Cholec80 images, 1 per second, 256x256", ["Cholec80 videos"], ("video*.tar",)),
    "cache_t50_256_tars": ("surgcoach_1fps_tar_v1.2", "CholecT50 images, 256x256, no test recording", ["CholecT50.zip"], ("VID*.tar",)),
}
NEEDS = {"phase": ("v2.1-views-r2", "cache_1fps_v1_tars"), "tools": ("v2.1-views-r2", "cache_1fps_v1_tars"),
         "action": ("v2.1-views-r2", "cache_1fps_v1_tars"), "triplets": ("v2.1-views-r2", "cache_t50_256_tars"),
         }  # Two Structures is left out until its labels are accepted (S53).
DATA_TEAM_ONLY = ("v1.1-rc1", "v1.1-weak", "v2.1-rc1")  # The builds hold test rows. The model team does not need them.


def recording_split(folder: str, name: str) -> str | None:
    """Split of an image archive. None for a table."""
    if not name.endswith(".tar"):
        return None
    video = name.removesuffix(".tar").replace("VID", "video")
    return "held" if video in HELD_SURGERIES else frozen_split_of()[video]


def make(root: Path) -> dict[str, object]:
    files = {}
    for folder, (version, _, _, patterns) in PARTS.items():
        found = sorted(p for pattern in patterns for p in (root / folder).glob(pattern))
        if not found:
            raise FileNotFoundError(f"{folder} is empty")
        for path in found:
            files[f"{folder}/{path.name}"] = {"sha256": sha256_file(path), "bytes": path.stat().st_size, "version": version,
                                              **({"split": split} if (split := recording_split(folder, path.name)) else {})}
        print(folder, len(found), flush=True)
    result = {"release": VERSION, "split_sha256": SPLIT_SHA256,
              "parts": {k: {"version": v[0], "content": v[1], "made_from": v[2],
                            "for": "data team only, has test rows" if k in DATA_TEAM_ONLY else "model team", "files": sum(f.startswith(k + "/") for f in files),
                            "bytes": sum(e["bytes"] for f, e in files.items() if f.startswith(k + "/"))} for k, v in PARTS.items()},
              "tasks": {k: list(v) for k, v in NEEDS.items()}, "files": files}
    write_verified_text(root / NAME, json.dumps(result, indent=1) + "\n")
    return result


def stage(root: Path, local: Path, tasks: list[str], sha256: str | None = None) -> dict[str, int]:
    local = ensure_safe_output_dir(local, protected_dirs=(root,))
    if sha256 is not None and sha256_file(root / NAME) != sha256:
        raise ValueError("The release list is not the one that was announced")
    listed = json.loads((root / NAME).read_text(encoding="utf-8"))
    if (listed["release"], listed["split_sha256"]) != (VERSION, SPLIT_SHA256):
        raise ValueError("The release list belongs to another version or split")
    folders = {f for t in tasks for f in NEEDS[t]}
    done = {"copied": 0, "kept": 0}
    for name, entry in listed["files"].items():
        folder = name.split("/")[0]
        if folder not in folders or recording_split(folder, name.split("/")[1]) in ("test", "held"):
            continue
        target = local / name
        if target.is_file() and sha256_file(target) == entry["sha256"]:
            done["kept"] += 1
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(target.name + ".part")
            shutil.copyfile(root / name, part)
            if sha256_file(part) != entry["sha256"]:
                part.unlink()
                raise ValueError(f"{name} differs from the release list")
            part.replace(target)
            done["copied"] += 1
        if target.suffix == ".tar":
            place = local / "images" / ("t50/CholecT50/videos" if folder == "cache_t50_256_tars" else "cholec80")
            safe_unpack_tar(target, place)
    print(json.dumps(done))
    print(f"Views: {local}/v2.1-views-r2 · Cholec80 images: {local}/images/cholec80 · CholecT50 images: {local}/images/t50")
    return done


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("make", "stage"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--local", type=Path)
    parser.add_argument("--tasks", nargs="+", choices=tuple(NEEDS), default=["phase", "tools", "action", "triplets"])
    parser.add_argument("--sha256", help="Digest of release_manifest.json from the handoff")
    args = parser.parse_args()
    if args.action == "make":
        print(json.dumps(make(args.root)["parts"], indent=1))
    elif args.local is None:
        parser.error("stage needs --local")
    else:
        stage(args.root, args.local, args.tasks, args.sha256)


if __name__ == "__main__":
    main()
