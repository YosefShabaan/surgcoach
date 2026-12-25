"""The model-team data package: copy it to a local disk, check every file, open a task.

    python -m surgcoach.data.model_data <package folder> <local folder>

``open_task(<local folder>, "tools", "train")`` then returns a PyTorch dataset.

The list of files and digests is kept in Git, so a list that lies beside the data is never trusted.
Which names may exist at all follows from the frozen split. A file with any other name is refused,
in the package and in the local folder. Nothing here deletes a file that it did not make.

A normal run checks every file of the chosen tasks. ``--full`` checks every byte of the whole package, where it
accepts no extra file at all, and every file in the local folder, also of tasks that you did not choose.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterable
import json
from pathlib import Path
import re
import shutil
import tarfile
import tempfile

from surgcoach.data.cache_audit import CACHE_META_NAME, inspect_video_tar
from surgcoach.data.io_safety import sha256_bytes, sha256_file
from surgcoach.data.splits import SPLIT_SHA256, frozen_split_of
from surgcoach.data.two_structures import HELD_SURGERIES

VERSION = "surgcoach-model-data-1.0"
LIST_NAME = "release_manifest.json"
TRUSTED_LIST = Path(__file__).resolve().parents[3] / "manifests" / VERSION / LIST_NAME
TASKS = ("phase", "tools", "action", "triplets")  # Two Structures joins after its labels are accepted (S53).
SUMMARY = "tables/views_summary.json"
# Files that macOS and Windows add by themselves, with their first bytes. Only the real thing is ignored.
SYSTEM_FILES = {".DS_Store": b"\x00\x00\x00\x01Bud1", "Thumbs.db": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"}
APPLE_DOUBLE = b"\x00\x05\x16\x07"
CVS_ROWS = "tables/cvs_candidate_rows.csv"  # Travels with view_cvs.csv once the project lead accepts S53.
# Training and validation recordings that CholecT50 shares with Cholec80, without the quarantined 56.
CHOLECT50 = tuple(f"VID{n}" for n in (
    "01 02 05 06 08 10 12 14 18 22 23 25 26 27 29 35 36 40 42 43 47 48 49 50 51 52 57 60 62 65 66 70 73 78 79 80").split())


def archives() -> dict[str, tuple[str, ...]]:
    """Image archives of each source: training and validation, never test, held or quarantined."""
    split_of = frozen_split_of()
    cholec80 = tuple(v for v in sorted(split_of) if split_of[v] in ("train", "val") and v not in HELD_SURGERIES)
    if not {v.replace("VID", "video") for v in CHOLECT50} <= set(cholec80):
        raise ValueError("A CholecT50 recording is outside training and validation")
    return {"cholec80": cholec80, "cholect50": CHOLECT50}


def package_names(tasks: Iterable[str] | None = None) -> set[str]:
    """Every file that belongs to these tasks. Nothing else may be in the package."""
    tasks, images = tuple(TASKS if tasks is None else tasks), archives()
    if not tasks or not set(tasks) <= set(TASKS):
        raise ValueError(f"Choose from {', '.join(TASKS)}")
    sources = {"cholect50" if t == "triplets" else "cholec80" for t in tasks}
    return {SUMMARY, *({CVS_ROWS} if "cvs" in tasks else ()), *(f"tables/view_{t}.csv" for t in tasks), *(f"{s}/{v}.tar" for s in sources for v in images[s])}


def _from_the_system(path: Path) -> bool:
    """True for a genuine file of macOS or Windows. The name alone is not enough: any data can carry it."""
    name, size = path.name, path.stat().st_size
    if size > 1_000_000:
        return False
    if name.startswith("._"):  # macOS keeps the attributes of NAME in ._NAME.
        return path.with_name(name[2:]).exists() and path.read_bytes().startswith(APPLE_DOUBLE)
    if name == "desktop.ini":
        data = path.read_bytes()
        try:
            text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
        except UnicodeDecodeError:
            return False
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return bool(lines) and lines[0].startswith("[") and all(re.fullmatch(r"\[[^\]]+\]|;.*|[\w.{}, -]+=.*", line) for line in lines)
    return name in SYSTEM_FILES and path.read_bytes().startswith(SYSTEM_FILES[name])


def files_below(folder: Path, *, strict: bool = False) -> set[str]:
    """Every file. Genuine system files are left out unless ``strict``. They are never copied or read as data."""
    found = set()
    for path in folder.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"{path} is a link. Links are not part of the data")
        if not path.is_dir() and (strict or not _from_the_system(path)):
            found.add(path.relative_to(folder).as_posix())
    return found


def _same(found: set[str], wanted: set[str], where: str, advice: str) -> None:
    if extra := sorted(found - wanted):
        raise ValueError(f"{where} holds files that do not belong there: {extra[:5]}. {advice}")
    if missing := sorted(wanted - found):
        raise FileNotFoundError(f"{where} lacks {missing[:5]}. {advice}")


def trusted_list() -> dict[str, dict[str, object]]:
    """The committed file list, after its version, split and names were checked."""
    if not TRUSTED_LIST.is_file():
        raise FileNotFoundError(f"{TRUSTED_LIST} is missing. Install from a clone of the repository with: pip install -e .")
    listed = json.loads(TRUSTED_LIST.read_text(encoding="utf-8"))
    if (listed["version"], listed["split_sha256"]) != (VERSION, SPLIT_SHA256):
        raise ValueError("The file list belongs to another version or split")
    _same(set(listed["files"]), package_names() | {"README.md"}, "The file list", "Update the repository")
    return listed["files"]


def image_folder(name: str) -> str:
    """Where an archive is unpacked. The loader expects the CholecT50 names of the original ZIP."""
    source, tar = name.split("/")
    return f"images/{'cholect50/CholecT50/videos' if source == 'cholect50' else source}/{tar.removesuffix('.tar')}"


def _again(path: Path) -> str:
    return f"Delete {path} and prepare the data again"


def _image_list(folder: Path, entry: dict[str, object]) -> dict[str, str]:
    """Names and digests of a recording, after the list and the names in the folder were compared with the release."""
    meta = folder / CACHE_META_NAME
    if not folder.is_dir():
        raise FileNotFoundError(f"{folder} is missing. Prepare this task first")
    if not meta.is_file():
        raise ValueError(f"{folder} is not a finished copy. {_again(folder)}")
    if sha256_file(meta) != entry["meta_sha256"]:
        raise ValueError(f"{folder}: the image list is not the released one. {_again(folder)}")
    digests = json.loads(meta.read_text(encoding="utf-8"))["frame_sha256"]
    _same(files_below(folder), {CACHE_META_NAME, *digests}, str(folder), _again(folder))
    return digests


def _check_table(root: Path, name: str, entry: dict[str, object]) -> None:
    if not (root / name).is_file():
        raise FileNotFoundError(f"{root / name} is missing. Prepare this task first")
    if sha256_file(root / name) != entry["sha256"]:
        raise ValueError(f"{root / name} is not the released table. {_again(root / name)}")


def _check_images(folder: Path, entry: dict[str, object]) -> None:
    for name, digest in _image_list(folder, entry).items():
        if sha256_file(folder / name) != digest:
            raise ValueError(f"{folder / name} is not the released image. {_again(folder)}")


def _unpack(tar_path: Path, target: Path, entry: dict[str, object]) -> None:
    """Unpack beside the target, check every image, then move the finished folder into place."""
    if inspect_video_tar(tar_path, tar_path.stem)["status"] != "OK":  # Names, paths and digests of all members.
        raise ValueError(f"{tar_path.name} is damaged")
    with tarfile.open(tar_path) as tar:
        for member in tar.getmembers():
            if member.isfile():
                data = tar.extractfile(member).read()
                out = tar_path.parent / member.name
                out.parent.mkdir(exist_ok=True)
                out.write_bytes(data)
    if sha256_bytes((tar_path.parent / tar_path.stem / CACHE_META_NAME).read_bytes()) != entry["meta_sha256"]:
        raise ValueError(f"{tar_path.name}: the image list is not the released one")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        (tar_path.parent / tar_path.stem).rename(target)
    except OSError as error:
        raise RuntimeError(f"{target} appeared while it was being made. Is another copy running? Wait for it, then run again") from error


def _check_local_names(root: Path) -> None:
    """Refuse an unknown name. Another released task may be there from an earlier run."""
    known = {image_folder(n) for n in package_names() if n.endswith(".tar")}
    tables = {n for n in package_names() if n.startswith("tables/")}
    if extra := sorted(f for f in files_below(root) if f not in tables and f.rsplit("/", 1)[0] not in known):
        raise ValueError(f"The local folder holds files that do not belong there: {extra[:5]}. Move them away or use a new folder")


def check_package(package: Path) -> dict[str, int]:
    """Compare every byte of the package with the committed list. No extra file is accepted, not even a system file."""
    package, listed = Path(package), trusted_list()
    _same(files_below(package, strict=True), {LIST_NAME, *listed}, "The package", "The person who shares the folder removes them")
    if (package / LIST_NAME).read_bytes() != TRUSTED_LIST.read_bytes():
        raise ValueError("The package does not carry the committed file list")
    for name, entry in listed.items():
        if (package / name).stat().st_size != entry["bytes"] or sha256_file(package / name) != entry["sha256"]:
            raise ValueError(f"{name} is not the released file. Ask for a new copy of the package")
    return {"package_files": len(listed) + 1}


def check_local(local: Path, tasks: Iterable[str] | None = None, *, full: bool = False) -> dict[str, int]:
    """Compare the local files of these tasks with the committed list. ``full`` adds every other file that is there.

    ``not_checked`` counts the recordings of other tasks that are there and were not read.
    """
    root, listed = Path(local) / VERSION, trusted_list()
    names, images = package_names(tasks), 0
    others = {n for n in package_names() - names if (root / (image_folder(n) if n.endswith(".tar") else n)).exists()}
    if full:
        names, others = names | others, set()
    expected = {n for n in names if n.startswith("tables/")}
    for name in sorted(names - expected):
        folder = root / image_folder(name)
        _check_images(folder, listed[name])
        images += (count := len(files_below(folder)) - 1)
        if count != listed[name]["images"]:
            raise ValueError(f"{folder.name} has {count} images")
    for name in expected:
        _check_table(root, name, listed[name])
    _check_local_names(root)
    return {"tables": len(expected), "recordings": len(names - expected), "images": images,
            "not_checked": sum(n.endswith(".tar") for n in others)}


def prepare(package: Path, local: Path, tasks: Iterable[str] | None = None, *, full: bool = False) -> dict[str, int]:
    """Copy, check and unpack the tasks into ``local/<version>``. A second run keeps finished parts."""
    package, local, tasks = Path(package).resolve(), Path(local).resolve(), tuple(TASKS if tasks is None else tasks)
    if local.is_relative_to(package) or package.is_relative_to(local):
        raise ValueError("The local folder must be apart from the package")
    listed, names = trusted_list(), package_names(tasks)
    whole = check_package(package) if full else {}
    _same(files_below(package), {LIST_NAME, *listed}, "The package", "Tell the person who shares the folder. Do not change it yourself")
    if (package / LIST_NAME).read_bytes() != TRUSTED_LIST.read_bytes():
        raise ValueError("The package does not carry the committed file list. Update the repository, or ask for the current package")
    if sha256_file(package / "README.md") != listed["README.md"]["sha256"]:
        raise ValueError("The package README.md is not the released one")
    root = local / VERSION
    root.mkdir(parents=True, exist_ok=True)
    if left := sorted(str(p) for p in local.glob(".unpacking-*")):
        print(f"Note: {left} is from a stopped or a running copy. If no copy is running, you can delete it.")
    _check_local_names(root)
    with tempfile.TemporaryDirectory(prefix=".unpacking-", dir=local) as scratch:
        for name in sorted(names):
            entry, target = listed[name], root / (image_folder(name) if name.endswith(".tar") else name)
            if target.is_symlink() or target.exists():
                continue  # check_local reads all of it below.
            part = Path(scratch) / Path(name).name
            shutil.copyfile(package / name, part)
            if sha256_file(part) != entry["sha256"]:
                raise ValueError(f"{name} is not the released file. Ask for a new copy of the package")
            if part.suffix == ".tar":
                _unpack(part, target, entry)
                part.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                part.replace(target)
    return {**whole, **check_local(local, tasks, full=full)}


def open_task(local: str | Path, task: str, split: str, *, window: int = 8, **options):
    """Open one task of a prepared folder. ``split`` is ``"train"`` or ``"val"``.

    A sample is a dict: ``image`` [window, 3, 256, 256] from 0 to 1, ``history_mask`` [window],
    ``target``, ``video_id`` and ``timestamp_sec``. ``options`` go to ``TaskViewDataset``.
    """
    from surgcoach.data.task_views import TaskViewDataset

    root, listed = Path(local) / VERSION, trusted_list()
    table = f"tables/view_{task}.csv"
    for name in sorted(package_names((task,))):
        if name.endswith(".tar"):  # The list and the names now. The loader compares each image when it reads it.
            _image_list(root / image_folder(name), listed[name])
        else:
            _check_table(root, name, listed[name])
    return TaskViewDataset(root / table, root / "images" / ("cholect50" if task == "triplets" else "cholec80"), split, window=window, **options)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("package", type=Path, help="Folder with release_manifest.json, for example on a mounted drive")
    parser.add_argument("local", type=Path, help="Folder on a fast local disk")
    parser.add_argument("--tasks", nargs="+", choices=TASKS, default=list(TASKS))
    parser.add_argument("--full", action="store_true", help="Check every byte of the package and of the local folder")
    args = parser.parse_args()
    result = prepare(args.package, args.local, args.tasks, full=args.full)
    print(json.dumps({"version": VERSION, "checked": "everything" if args.full else args.tasks, **result}))
    if result["not_checked"]:
        print(f"Note: {result['not_checked']} recordings of other tasks are in the folder and were not checked. Use --full for them.")


if __name__ == "__main__":
    main()
