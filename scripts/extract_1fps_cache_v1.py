"""Resumable, verified 1 FPS .tar frame cache extractor for SurgCoach V1.1.

Copies each Cholec80 MP4 once to local temp SSD (hashing it on the way), decodes the copy
via PyAV while checking frame timestamps, packs 256x256 JPEG (Q95) frames plus
`_cache_meta.json` into ONE `.tar` archive per video (`<cache_root>/video01.tar` ..
`video80.tar`) and writes via atomic temp file + `os.replace`. An existing archive is
skipped only if it verifies and was built from the same source with the same settings.

All tar unpacking delegates to `surgcoach.data.cache_audit.safe_unpack_tar` to guard
against path traversal, unsafe member types, and partial unpacks.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import tarfile
import tempfile
import time

from surgcoach.data.cache_audit import (
    CACHE_FORMAT_VERSION,
    CACHE_META_NAME,
    inspect_video_tar,
    remove_orphan_folders,
    safe_unpack_tar,
)
from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_file


def _copy_and_hash(src: Path, dst: Path) -> tuple[str, int]:
    digest, size = hashlib.sha256(), 0
    with src.open("rb") as fin, dst.open("wb") as fout:
        for chunk in iter(lambda: fin.read(1 << 20), b""):
            digest.update(chunk)
            fout.write(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def extract_video_to_tar(
    mp4_path: Path,
    out_tar_path: Path,
    size: int = 256,
    jpeg_quality: int = 95,
    fps_stride: int = 25,
    *,
    expected_frames: int | None = None,
    expected_decoded_frames: int | None = None,
) -> int:
    """Extract 1 FPS RGB JPEGs from mp4_path into an atomic, self-describing tar archive.

    Returns the number of frames packed, or -1 if the existing archive was kept.
    Raises ValueError if frame timestamps or frame counts are not as expected.
    """
    import av
    from PIL import Image

    vid = mp4_path.stem
    out_tar_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        local_mp4 = Path(tmpdir) / mp4_path.name
        source_sha, source_size = _copy_and_hash(mp4_path, local_mp4)
        if source_size != mp4_path.stat().st_size:
            raise ValueError(f"{vid}: short read while copying {mp4_path}")

        wanted = {
            "cache_version": CACHE_FORMAT_VERSION,
            "source_sha256": source_sha,
            "source_size_bytes": source_size,
            "fps_stride": fps_stride,
            "image_size": size,
            "jpeg_quality": jpeg_quality,
        }
        if out_tar_path.exists():
            audit = inspect_video_tar(out_tar_path, vid, expected_frames=expected_frames, expected_size=size)
            if audit["status"] == "OK":
                old = audit["meta"]
                decoded = old.get("decoded_frames")
                if (
                    all(old.get(key) == value for key, value in wanted.items())
                    and decoded is not None
                    and expected_decoded_frames in (None, decoded)
                ):
                    return -1
            # Set it aside before rebuilding. A failed rebuild must not leave a rejected cache in use.
            os.replace(out_tar_path, out_tar_path.with_name(out_tar_path.name + ".stale"))

        tmp_vid_dir = Path(tmpdir) / "frames" / vid
        tmp_vid_dir.mkdir(parents=True)
        decoded = saved = 0
        max_error = 0.0
        first_time = None

        with av.open(str(local_mp4)) as container:
            stream = container.streams.video[0]
            stream.thread_type = "AUTO"
            source_fps = str(stream.average_rate)
            for idx, frame in enumerate(container.decode(video=0)):
                decoded += 1
                if idx % fps_stride != 0:
                    continue
                if frame.pts is None:
                    raise ValueError(f"{vid}: missing pts at frame index {idx}")
                frame_time = float(frame.pts * stream.time_base)
                if first_time is None:
                    first_time = frame_time
                # fps_stride is also the required source FPS (one saved frame per second)
                error = abs(frame_time - first_time - idx / fps_stride)
                if error > 0.5 / fps_stride:
                    raise ValueError(
                        f"{vid}: timestamp off by {error * 1000:.1f} ms at frame index {idx} "
                        f"(not constant {fps_stride} FPS)"
                    )
                max_error = max(max_error, error)
                source_width, source_height = frame.width, frame.height
                img = frame.to_image().convert("RGB").resize((size, size), Image.Resampling.BILINEAR)
                img.save(tmp_vid_dir / f"{saved:06d}.jpg", format="JPEG", quality=jpeg_quality)
                saved += 1

        if decoded == 0:
            raise ValueError(f"{vid}: no video frames decoded")
        if expected_decoded_frames is not None and decoded != expected_decoded_frames:
            raise ValueError(f"{vid}: decoded {decoded} frames, expected {expected_decoded_frames}")
        if expected_frames is not None and saved != expected_frames:
            raise ValueError(f"{vid}: extracted {saved} frames, expected {expected_frames}")

        meta = {
            **wanted,
            "video_id": vid,
            "source_filename": mp4_path.name,
            "saved_frames": saved,
            "decoded_frames": decoded,
            "max_time_error_ms": max_error * 1000,
            "source_width": source_width,
            "source_height": source_height,
            "source_fps": source_fps,
            "frame_sha256": {p.name: sha256_file(p) for p in sorted(tmp_vid_dir.glob("*.jpg"))},
        }
        (tmp_vid_dir / CACHE_META_NAME).write_text(
            json.dumps(meta, indent=2) + "\n",
            encoding="utf-8",
        )

        fd, stage_name = tempfile.mkstemp(
            prefix=f".{vid}.tar.",
            suffix=".tmp",
            dir=out_tar_path.parent,
        )
        os.close(fd)
        stage_tar = Path(stage_name)
        try:
            with tarfile.open(stage_tar, "w") as tf:
                tf.add(tmp_vid_dir, arcname=vid)
            check = inspect_video_tar(
                stage_tar, vid, expected_frames=saved, expected_size=size, decode_images=True
            )
            if check["status"] != "OK":
                raise RuntimeError(f"Staged archive verification failed for {vid}: {check['issues']}")
            os.replace(stage_tar, out_tar_path)
            out_tar_path.with_name(out_tar_path.name + ".stale").unlink(missing_ok=True)
        finally:
            stage_tar.unlink(missing_ok=True)

    return saved


def unpack_tars_to_local(
    tar_dir: Path,
    local_cache_root: Path,
    *,
    expected_counts: dict[str, int] | None = None,
    expected_size: int | None = 256,
    verify_all_images: bool = False,
    only: set[str] | None = None,
) -> int:
    """Safely unpack video*.tar archives onto fast local SSD with staging and verification."""
    ensure_safe_output_dir(local_cache_root)
    remove_orphan_folders(tar_dir, local_cache_root)
    tars = [p for p in sorted(tar_dir.glob("video*.tar")) if only is None or p.stem in only]
    unpacked = 0
    for tp in tars:
        exp_n = expected_counts.get(tp.stem) if expected_counts else None
        result = safe_unpack_tar(
            tp,
            local_cache_root,
            expected_frames=exp_n,
            expected_size=expected_size,
            verify_all_images=verify_all_images,
        )
        if result["status"] == "UNPACKED_VERIFIED":
            unpacked += 1
    return unpacked


def _read_expected_counts(path: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    with path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            vid = row["video_id"].strip()
            if vid in counts:
                raise ValueError(f"Duplicate video_id {vid!r} in {path}")
            counts[vid] = int(row["decoded_frames"])
    return counts


def _write_report(path: Path, videos: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps({"videos": videos}, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Extract resumable verified 1 FPS .tar cache for Cholec80.")
    parser.add_argument("--videos-dir", type=Path, required=True, help="Path to read-only Cholec80/videos")
    parser.add_argument("--cache-root", type=Path, required=True, help="Output directory for video*.tar files")
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--quality", type=int, default=95)
    parser.add_argument("--fps-stride", type=int, default=25)
    parser.add_argument("--expected-counts", type=Path, help="CSV with columns video_id,decoded_frames")
    parser.add_argument("--only", help="Comma-separated video ids, e.g. video01,video02")
    parser.add_argument("--report", type=Path, help="JSON report, rewritten after every video")
    args = parser.parse_args(argv)

    ensure_safe_output_dir(args.cache_root, raw_root=args.videos_dir)
    if args.report:
        ensure_safe_output_dir(args.report.parent, raw_root=args.videos_dir)

    mp4s = {p.stem: p for p in args.videos_dir.glob("video*.mp4")}
    if not mp4s:
        raise FileNotFoundError(f"No video*.mp4 files found in {args.videos_dir}")
    counts = _read_expected_counts(args.expected_counts) if args.expected_counts else None
    if args.only is not None:
        vids = sorted({v.strip() for v in args.only.split(",") if v.strip()})
        if not vids:
            parser.error("--only names no videos")
    else:
        vids = sorted(set(mp4s) | set(counts or ()))

    report: dict[str, dict] = {}
    for i, vid in enumerate(vids, 1):
        tar_path = args.cache_root / f"{vid}.tar"
        entry = {"status": "failed", "frames": None, "error": None}
        started = time.monotonic()
        try:
            if vid not in mp4s:
                raise FileNotFoundError(f"{vid}.mp4 not found in {args.videos_dir}")
            expected_decoded = expected_saved = None
            if counts is not None:
                if vid not in counts:
                    raise ValueError(f"{vid} is missing from {args.expected_counts}")
                expected_decoded = counts[vid]
                expected_saved = math.ceil(expected_decoded / args.fps_stride)
            n = extract_video_to_tar(
                mp4s[vid],
                tar_path,
                size=args.size,
                jpeg_quality=args.quality,
                fps_stride=args.fps_stride,
                expected_frames=expected_saved,
                expected_decoded_frames=expected_decoded,
            )
            if n == -1:
                entry.update(status="skipped", frames=inspect_video_tar(tar_path, vid)["frames"])
                message = "skipped (verified)"
            else:
                entry.update(status="packed", frames=n)
                message = f"packed {n} frames -> {vid}.tar"
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
            message = f"FAILED: {entry['error']}"
        entry["seconds"] = round(time.monotonic() - started, 3)
        entry["tar_bytes"] = tar_path.stat().st_size if tar_path.is_file() else None
        report[vid] = entry
        if args.report:
            _write_report(args.report, report)
        print(f"[{i:02d}/{len(vids):02d}] {vid}: {message}", flush=True)

    failed = [vid for vid, entry in report.items() if entry["status"] == "failed"]
    if failed:
        print(f"{len(failed)} video(s) failed: {', '.join(failed)}", flush=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
