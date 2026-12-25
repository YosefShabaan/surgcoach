"""Data team: make the model-team package from the private release folder.

    python scripts/build_model_data.py --root <SurgCoach_private> --out <new folder outside it>

Only the names of ``model_data.package_names`` are looked up, so other files in the source folders are
never read. Tables must equal ``manifests/v2.1-rc1/views_summary.json`` in Git, and image archives the
list of the audited release. Commit the new
``release_manifest.json`` to ``manifests/<version>/`` after a review: the reader trusts only that copy.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tarfile

from surgcoach.data import model_data as md
from surgcoach.data.cache_audit import CACHE_META_NAME, inspect_video_tar
from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_file, write_verified_text
from surgcoach.data.splits import SPLIT_SHA256
from surgcoach.data.task_views import read_view

# The audited release surgcoach-data/2026-12-25, whose files were compared with the originals.
AUDITED_LIST_SHA256 = "284b898923851f66cbcacde4508bfa773e73e2c5c8c6f790b333733e88289203"
MANIFESTS = Path(__file__).resolve().parents[1] / "manifests"
README = MANIFESTS / md.VERSION / "README.md"
SUMMARY = MANIFESTS / "v2.1-rc1/views_summary.json"
SOURCE = {"tables": "v2.1-views-r2", "cholec80": "cache_1fps_v1_tars", "cholect50": "cache_t50_256_tars"}


def check_tables(folder: Path) -> None:
    """Read every row: one task per file, open splits only, and only recordings that the package holds."""
    images = md.archives()
    for task in md.TASKS:
        for split in ("train", "val"):
            used = {row["media_ref"].split("/")[-2] for row in read_view(folder / f"view_{task}.csv", split)}
            if not used <= set(images["cholect50" if task == "triplets" else "cholec80"]):
                raise ValueError(f"{task} needs a recording that is not in the package")
        header = (folder / f"view_{task}.csv").read_text(encoding="utf-8").splitlines()
        if {line.split(",", 2)[1] for line in header[1:]} != {"train", "val"}:
            raise ValueError(f"view_{task}.csv has rows of a closed split")


def expected_digests(root: Path, audited_sha256: str) -> dict[str, str]:
    """Digest of each package file from a source that the private folder cannot change."""
    if sha256_file(root / "release_manifest.json") != audited_sha256:
        raise ValueError("The private release is not the audited one")
    audited = json.loads((root / "release_manifest.json").read_text(encoding="utf-8"))["files"]
    views = json.loads(SUMMARY.read_text(encoding="utf-8"))["views"]
    wanted = {md.SUMMARY: sha256_file(SUMMARY), **{f"tables/view_{t}.csv": views[t]["sha256"] for t in md.TASKS}}
    if "cvs" in md.TASKS:  # Only after S53: the accepted candidate goes with its targets.
        acceptance = (json.loads(SUMMARY.read_text(encoding="utf-8")).get("cvs_authorization") or {}).get("acceptance")
        if not acceptance:
            raise PermissionError("Two Structures has no acceptance record of the project lead")
        wanted[md.CVS_ROWS] = acceptance["candidate_sha256"]
    for name in md.package_names() - set(wanted):
        part, file = name.split("/")
        wanted[name] = audited[f"{SOURCE[part]}/{file}"]["sha256"]
    return wanted


def build(root: Path, out: Path, audited_sha256: str = AUDITED_LIST_SHA256) -> dict[str, object]:
    out = ensure_safe_output_dir(out, protected_dirs=(root,))
    wanted = expected_digests(root, audited_sha256)
    check_tables(root / SOURCE["tables"])
    files: dict[str, dict[str, object]] = {}
    for name, digest in sorted(wanted.items()):
        part, file = name.split("/")
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file() or sha256_file(target) != digest:
            shutil.copyfile(root / SOURCE[part] / file, target)
            if sha256_file(target) != digest:
                raise ValueError(f"{name} is not the audited file")
        files[name] = {"sha256": digest, "bytes": target.stat().st_size}
        if part != "tables":
            checked = inspect_video_tar(target, target.stem)
            if checked["status"] != "OK":
                raise ValueError(f"{name}: {checked['issues'][:3]}")
            with tarfile.open(target) as tar:
                meta = tar.extractfile(f"{target.stem}/{CACHE_META_NAME}").read()
            files[name] |= {"images": checked["frames"], "meta_sha256": md.sha256_bytes(meta)}
            print(name, checked["frames"], flush=True)
    shutil.copyfile(README, out / "README.md")
    files["README.md"] = {"sha256": sha256_file(README), "bytes": README.stat().st_size}
    result = {"version": md.VERSION, "split_sha256": SPLIT_SHA256, "made_from": audited_sha256, "tasks": list(md.TASKS),
              "bytes": sum(e["bytes"] for e in files.values()), "files": dict(sorted(files.items()))}
    write_verified_text(out / md.LIST_NAME, json.dumps(result, indent=1) + "\n")
    md._same(md.files_below(out, strict=True), {md.LIST_NAME, *files}, "The new package", "Use a new, empty folder")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.root, args.out)
    print(json.dumps({k: v for k, v in result.items() if k != "files"} | {"files": len(result["files"]),
                     "list_sha256": sha256_file(args.out / md.LIST_NAME)}))


if __name__ == "__main__":
    main()
