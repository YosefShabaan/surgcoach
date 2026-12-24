"""Safe tar extraction and completeness verification for SurgCoach 1 FPS frame caches."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import tarfile
from typing import Any

from surgcoach.data.io_safety import sha256_file

CACHE_FORMAT_VERSION = "surgcoach_1fps_tar_v1.2"
CACHE_META_NAME = "_cache_meta.json"
UNPACK_OK_NAME = "_unpack_ok.json"


def _validate_tar_member(member: tarfile.TarInfo, video_id: str) -> PurePosixPath:
    if not member.isfile() and not member.isdir():
        raise ValueError(f"Unsafe tar member type (link/device) in {video_id}.tar: {member.name!r}")
    p = PurePosixPath(member.name)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError(f"Path traversal detected in {video_id}.tar: {member.name!r}")
    if not p.parts or p.parts[0] != video_id:
        raise ValueError(
            f"Unexpected tar member outside {video_id}/ in {video_id}.tar: {member.name!r}"
        )
    return p


def _verify_jpeg_readable(path: Path, expected_size: int | None = None) -> tuple[bool, str | None]:
    if not path.is_file() or path.stat().st_size == 0:
        return False, f"empty_or_missing:{path.name}"
    try:
        from PIL import Image
    except ImportError:
        # Check JPEG SOI/EOI markers when Pillow is unavailable
        raw = path.read_bytes()
        if len(raw) < 4 or raw[:2] != b"\xff\xd8" or raw[-2:] != b"\xff\xd9":
            return False, f"invalid_jpeg_markers:{path.name}"
        return True, None
    try:
        with Image.open(path) as im:
            im.load()
            if im.mode not in {"RGB", "L"}:
                return False, f"unexpected_mode:{im.mode}:{path.name}"
            if expected_size is not None and im.size != (expected_size, expected_size):
                return False, f"unexpected_size:{im.size}:{path.name}"
    except Exception as exc:
        return False, f"corrupt_image:{path.name}:{exc}"
    return True, None


def _frame_is_valid(data: bytes, expected_size: int | None) -> bool:
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            return im.mode == "RGB" and (expected_size is None or im.size == (expected_size, expected_size))
    except Exception:
        return False


def _changed_frames(meta: dict[str, Any], digests: dict[str, str]) -> list[str]:
    """Name the frames whose content is not the content that was extracted."""
    recorded = meta.get("frame_sha256")
    if not isinstance(recorded, dict):
        return ["not_recorded"]
    return sorted(name for name in recorded.keys() | digests.keys() if recorded.get(name) != digests.get(name))


class VerifiedCache:
    """Read images of an unpacked cache and compare each one with the digest made at extraction."""

    def __init__(self) -> None:
        self._meta: dict[Path, dict[str, Any] | None] = {}

    def meta(self, folder: Path) -> dict[str, Any] | None:
        """Metadata of one recording, or None for a folder that no cache tool made."""
        if folder not in self._meta:
            path = folder / CACHE_META_NAME
            meta = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
            if meta is not None and meta.get("video_id") != folder.name:
                raise ValueError(f"The cache in {folder.name} belongs to {meta.get('video_id')}")
            self._meta[folder] = meta
        return self._meta[folder]

    def read(self, path: Path) -> bytes:
        data, meta = path.read_bytes(), self.meta(path.parent)
        if meta is not None and hashlib.sha256(data).hexdigest() != meta["frame_sha256"].get(path.name):
            raise ValueError(f"{path.parent.name}/{path.name} is not the image that was extracted")
        return data


def inspect_video_tar(
    tar_path: Path,
    video_id: str,
    *,
    expected_frames: int | None = None,
    expected_size: int | None = 256,
    decode_images: bool = False,
) -> dict[str, Any]:
    """Validate a single video*.tar archive for safety, metadata, and exact sequential JPEG keys.

    Every image is compared with its SHA-256 in the metadata. Images are decoded only when
    ``decode_images`` is True.
    """
    if not tar_path.is_file() or tar_path.stat().st_size == 0:
        return {"video_id": video_id, "status": "MISSING_OR_EMPTY", "frames": 0, "issues": ["missing_or_empty_tar"]}

    issues: list[str] = []
    jpg_names: list[str] = []
    meta: dict[str, Any] | None = None
    seen: set[str] = set()
    digests: dict[str, str] = {}
    try:
        with tarfile.open(tar_path, "r") as tf:
            for member in tf.getmembers():
                rel = _validate_tar_member(member, video_id)
                if str(rel) in seen:
                    issues.append(f"duplicate_member:{member.name}")
                seen.add(str(rel))
                if member.isdir():
                    continue
                if len(rel.parts) == 2 and rel.parts[1] == CACHE_META_NAME:
                    fobj = tf.extractfile(member)
                    if fobj is not None:
                        meta = json.loads(fobj.read().decode("utf-8"))
                elif len(rel.parts) == 2 and rel.parts[1].endswith(".jpg"):
                    if member.size <= 0:
                        issues.append(f"zero_byte_frame:{rel.parts[1]}")
                    jpg_names.append(rel.parts[1])
                    data = tf.extractfile(member).read()
                    digests[rel.parts[1]] = hashlib.sha256(data).hexdigest()
                    if decode_images and not _frame_is_valid(data, expected_size):
                        issues.append(f"corrupt_frame:{rel.parts[1]}")
                else:
                    issues.append(f"unexpected_member:{member.name}")
    except (tarfile.TarError, json.JSONDecodeError, ValueError, OSError) as exc:
        return {"video_id": video_id, "status": "CORRUPT_TAR", "frames": 0, "issues": [str(exc)]}

    if not isinstance(meta, dict):
        meta = None

    if meta is not None:
        if meta.get("video_id") != video_id:
            issues.append(f"meta_video_id_mismatch:{meta.get('video_id')}")
        if meta.get("saved_frames") != len(jpg_names):
            issues.append(f"meta_frame_count_mismatch:{meta.get('saved_frames')}!={len(jpg_names)}")
        if expected_size is not None and meta.get("image_size") != expected_size:
            issues.append(f"meta_image_size_mismatch:{meta.get('image_size')}!={expected_size}")
        issues += [f"frame_digest:{name}" for name in _changed_frames(meta, digests)]
    else:
        issues.append("missing_cache_meta")

    expected_set = {f"{i:06d}.jpg" for i in range(len(jpg_names))}
    if set(jpg_names) != expected_set:
        issues.append("non_contiguous_frame_indices")
    if expected_frames is not None and len(jpg_names) != expected_frames:
        issues.append(f"frame_count_mismatch:{len(jpg_names)}!={expected_frames}")

    return {
        "video_id": video_id,
        "status": "OK" if not issues else "INCOMPLETE",
        "frames": len(jpg_names),
        "cache_version": meta.get("cache_version") if meta else None,
        "meta": meta,
        "issues": issues,
    }


def _unpacked_folder_matches(
    target_dir: Path,
    video_id: str,
    tar_path: Path,
    expected_frames: int | None,
    expected_size: int | None,
) -> int | None:
    """Return the frame count if target_dir is an intact unpack of exactly this tar, else None."""
    try:
        marker = json.loads((target_dir / UNPACK_OK_NAME).read_text(encoding="utf-8"))
        frames = marker["frames"]
        if (
            marker["video_id"] != video_id
            or (expected_frames is not None and frames != expected_frames)
            or (expected_size is not None and marker["image_size"] != expected_size)
            or marker["tar_size_bytes"] != tar_path.stat().st_size
            or marker["tar_sha256"] != sha256_file(tar_path)
        ):
            return None
        meta = json.loads((target_dir / CACHE_META_NAME).read_text(encoding="utf-8"))
        jpgs = list(target_dir.glob("*.jpg"))
        if len(jpgs) != frames or _changed_frames(meta, {p.name: sha256_file(p) for p in jpgs}):
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return frames


def safe_unpack_tar(
    tar_path: Path,
    local_cache_root: Path,
    *,
    expected_frames: int | None = None,
    expected_size: int | None = 256,
    verify_all_images: bool = False,
) -> dict[str, Any]:
    """Safely extract video*.tar into a staging folder, verify, and atomically rename."""
    video_id = tar_path.stem
    local_cache_root.mkdir(parents=True, exist_ok=True)
    target_dir = local_cache_root / video_id

    if target_dir.exists():
        frames = _unpacked_folder_matches(target_dir, video_id, tar_path, expected_frames, expected_size)
        if frames is not None:
            return {"video_id": video_id, "status": "SKIPPED_VERIFIED", "frames": frames}
        shutil.rmtree(target_dir)

    stage_root = local_cache_root / f".{video_id}.unpacking.{os.getpid()}"
    if stage_root.exists():
        shutil.rmtree(stage_root)
    stage_root.mkdir(parents=True, exist_ok=True)

    try:
        with tarfile.open(tar_path, "r") as tf:
            members = tf.getmembers()
            names = [str(_validate_tar_member(member, video_id)) for member in members]
            if len(set(names)) != len(names):
                raise ValueError(f"Duplicate member names in {video_id}.tar")
            for member in members:
                rel = PurePosixPath(member.name)
                dest = stage_root.joinpath(*rel.parts)
                if member.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(member)
                if src is None:
                    raise ValueError(f"Could not read tar member {member.name!r}")
                with src, dest.open("wb") as out_f:
                    shutil.copyfileobj(src, out_f)

        stage_vid_dir = stage_root / video_id
        if not stage_vid_dir.is_dir():
            raise ValueError(f"Missing directory {video_id}/ after extracting {tar_path}")

        jpgs = sorted(stage_vid_dir.glob("*.jpg"))
        expected_set = {f"{i:06d}.jpg" for i in range(len(jpgs))}
        if {p.name for p in jpgs} != expected_set:
            raise ValueError(f"Non-contiguous frames extracted from {tar_path}")
        if expected_frames is not None and len(jpgs) != expected_frames:
            raise ValueError(f"Expected {expected_frames} frames in {tar_path}, got {len(jpgs)}")

        meta = json.loads((stage_vid_dir / CACHE_META_NAME).read_text(encoding="utf-8"))
        if meta.get("video_id") != video_id:
            raise ValueError(f"{tar_path.name} holds the images of {meta.get('video_id')}")
        changed = _changed_frames(meta, {p.name: sha256_file(p) for p in jpgs})
        if changed:
            raise ValueError(f"Frames in {tar_path.name} differ from their recorded digests: {changed[:5]}")
        check_paths = jpgs if verify_all_images else (jpgs[:1] + jpgs[-1:] if len(jpgs) > 1 else jpgs)
        for jp in check_paths:
            ok, err = _verify_jpeg_readable(jp, expected_size=expected_size)
            if not ok:
                raise ValueError(f"Image verification failed for {video_id}/{jp.name}: {err}")

        (stage_vid_dir / UNPACK_OK_NAME).write_text(
            json.dumps(
                {
                    "video_id": video_id,
                    "frames": len(jpgs),
                    "image_size": expected_size,
                    "cache_version": CACHE_FORMAT_VERSION,
                    "source_tar": tar_path.name,
                    "tar_size_bytes": tar_path.stat().st_size,
                    "tar_sha256": sha256_file(tar_path),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        os.replace(stage_vid_dir, target_dir)
    finally:
        if stage_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)

    return {"video_id": video_id, "status": "UNPACKED_VERIFIED", "frames": len(jpgs)}


def archive_matches_size(tar_path: Path, source: Path) -> bool:
    """Quick check that an archive was made from a source of this size. Not an integrity check."""
    try:
        with tarfile.open(tar_path) as tf:
            meta = json.loads(tf.extractfile(f"{tar_path.stem}/{CACHE_META_NAME}").read())
        return (meta["cache_version"], meta["source_size_bytes"]) == (CACHE_FORMAT_VERSION, source.stat().st_size)
    except (OSError, KeyError, ValueError, tarfile.TarError, TypeError):
        return False


def remove_orphan_folders(tar_dir: Path, local_cache_root: Path) -> list[str]:
    """Delete unpacked folders whose archive is gone, for example because it was rejected."""
    orphans = [p for p in sorted(local_cache_root.glob("video*"))
               if p.is_dir() and not (tar_dir / f"{p.name}.tar").is_file()]
    unknown = [p.name for p in orphans if not (p / UNPACK_OK_NAME).is_file()]
    if unknown:  # Not made by this tool, so do not delete it and do not read it.
        raise ValueError(f"Folders without an archive or a marker in the local cache: {unknown[:5]}")
    for folder in orphans:
        shutil.rmtree(folder)
    return [p.name for p in orphans]


def verify_cache_completeness(
    cache_dir: Path,
    expected_counts: dict[str, int],
    *,
    mode: str = "auto",
    expected_size: int | None = 256,
) -> dict[str, Any]:
    """Audit completeness of either video*.tar archives or unpacked 1 FPS video folders."""
    if not cache_dir.exists():
        return {
            "cache_dir": str(cache_dir),
            "status": "BLOCKED_CACHE_MISSING",
            "expected_videos": len(expected_counts),
            "verified_videos": 0,
            "missing_videos": sorted(expected_counts),
            "incomplete_videos": [],
            "details": {},
        }

    if mode == "auto":
        has_tars = any(cache_dir.glob("*.tar"))
        mode = "tar" if has_tars else "dir"

    missing: list[str] = []
    incomplete: list[str] = []
    verified = 0
    details: dict[str, Any] = {}

    for vid, exp_n in sorted(expected_counts.items()):
        if mode == "tar":
            tar_path = cache_dir / f"{vid}.tar"
            if not tar_path.exists():
                missing.append(vid)
                details[vid] = {"status": "MISSING", "expected_frames": exp_n}
                continue
            info = inspect_video_tar(tar_path, vid, expected_frames=exp_n, expected_size=expected_size)
            details[vid] = info
            if info["status"] == "OK":
                verified += 1
            else:
                incomplete.append(vid)
        elif mode == "dir":
            vdir = cache_dir / vid
            if not vdir.is_dir():
                missing.append(vid)
                details[vid] = {"status": "MISSING", "expected_frames": exp_n}
                continue
            marker = vdir / UNPACK_OK_NAME
            jpgs = sorted(vdir.glob("*.jpg"))
            issues: list[str] = []
            if not marker.is_file():
                issues.append("missing_unpack_ok_marker")
            if len(jpgs) != exp_n:
                issues.append(f"frame_count_mismatch:{len(jpgs)}!={exp_n}")
            expected_set = {f"{i:06d}.jpg" for i in range(exp_n)}
            if {p.name for p in jpgs} != expected_set:
                issues.append("non_contiguous_or_missing_frames")
            if jpgs:
                ok_first, err_first = _verify_jpeg_readable(jpgs[0], expected_size=expected_size)
                ok_last, err_last = _verify_jpeg_readable(jpgs[-1], expected_size=expected_size)
                if not ok_first:
                    issues.append(str(err_first))
                if not ok_last:
                    issues.append(str(err_last))
            if not issues:
                verified += 1
                details[vid] = {"status": "OK", "frames": len(jpgs), "issues": []}
            else:
                incomplete.append(vid)
                details[vid] = {"status": "INCOMPLETE", "frames": len(jpgs), "issues": issues}
        else:
            raise ValueError(f"Unknown cache audit mode: {mode!r}")

    status = "READY" if (not missing and not incomplete) else "INCOMPLETE"
    return {
        "cache_dir": str(cache_dir),
        "mode": mode,
        "status": status,
        "expected_videos": len(expected_counts),
        "verified_videos": verified,
        "missing_videos": missing,
        "incomplete_videos": incomplete,
        "details": details,
    }
