"""Make a small CholecT50 image cache in the format of the Cholec80 cache.

The source ZIP is 63 GB of full-size PNG, too slow to train from. This writes one tar per recording with
256x256 JPEG images, the source size, a digest for every image and the list of blank images. Triplet views
keep pointing to the original PNG name, and ``TaskViewDataset`` finds the small copy by the same key.
Test, held and quarantined recordings are left out. The five recordings outside Cholec80 are made only with
``--extra-recordings`` and go to their own folder, because using their labels is an owner decision.
"""
from __future__ import annotations

import argparse
import io
import json
from multiprocessing import Pool
import os
from pathlib import Path
import re
import shutil
import tarfile
import tempfile
import zipfile

from surgcoach.data.cache_audit import CACHE_FORMAT_VERSION, CACHE_META_NAME, inspect_video_tar, safe_unpack_tar
from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_bytes
from surgcoach.data.splits import frozen_split_of
from surgcoach.data.task_views import EXTRA_T50, QUARANTINED_T50
from surgcoach.data.two_structures import HELD_SURGERIES

MEMBER = re.compile(r"CholecT50/videos/(VID\d+)/(\d{6})\.png")
SIZE, QUALITY = 256, 95


def members(names: list[str], extra: bool = False) -> dict[str, list[str]]:
    """Image members of every allowed recording, in key order."""
    split_of = frozen_split_of()
    found: dict[str, list[str]] = {}
    for name in names:
        if match := MEMBER.fullmatch(name):
            vid, video = match.group(1), "video" + match.group(1)[3:]
            open_split = vid in EXTRA_T50 if extra else split_of.get(video) in ("train", "val")
            if open_split and vid != QUARANTINED_T50 and video not in HELD_SURGERIES:
                found.setdefault(vid, []).append(name)
    for vid, listed in found.items():
        listed.sort()
        if [int(MEMBER.fullmatch(n).group(2)) for n in listed] != list(range(len(listed))):
            raise ValueError(f"{vid}: image keys are not 0, 1, 2 and so on")
    return found


def pack(job: tuple[str, str, list[str], str]) -> tuple[str, int, int]:
    from PIL import Image

    source, vid, listed, out = job
    target = Path(out) / f"{vid}.tar"
    if target.is_file():
        done = inspect_video_tar(target, vid, expected_frames=len(listed), expected_size=SIZE)
        with zipfile.ZipFile(source) as archive:  # The checksums in the ZIP directory tell whether the source changed.
            current = {Path(m).stem + ".jpg": archive.getinfo(m).CRC for m in listed}
        if done["status"] == "OK" and done["meta"].get("source_crc32") == current:
            return vid, len(listed), len(done["meta"]["blank_images"])
    digests, crc, blank, sizes = {}, {}, [], set()
    # Build on the local disk, then copy, so that a mounted drive never holds half a file.
    stage = Path(tempfile.gettempdir()) / f"{vid}.tar"
    with zipfile.ZipFile(source) as archive, tarfile.open(stage, "w") as tar:
        def add(name: str, data: bytes) -> None:
            info = tarfile.TarInfo(f"{vid}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))

        for member in listed:
            image = Image.open(io.BytesIO(archive.read(member))).convert("RGB")  # The ZIP checksum is tested here.
            sizes.add(image.size)
            name = Path(member).stem + ".jpg"
            crc[name] = archive.getinfo(member).CRC
            if max(high for _, high in image.getextrema()) <= 16:
                blank.append(name)
            data = io.BytesIO()
            image.resize((SIZE, SIZE), Image.Resampling.BILINEAR).save(data, format="JPEG", quality=QUALITY)
            digests[name] = sha256_bytes(data.getvalue())
            add(name, data.getvalue())
        add(CACHE_META_NAME, json.dumps({
            "cache_version": CACHE_FORMAT_VERSION, "video_id": vid, "saved_frames": len(listed), "image_size": SIZE,
            "jpeg_quality": QUALITY, "source": "CholecT50.zip", "source_sizes": sorted(sizes), "source_crc32": crc,
            "blank_images": blank, "frame_sha256": digests}, indent=1).encode())
    check = inspect_video_tar(stage, vid, expected_frames=len(listed), expected_size=SIZE, decode_images=True)
    if check["status"] != "OK":
        raise RuntimeError(f"{vid}: {check['issues'][:5]}")
    shutil.copyfile(stage, target.with_suffix(".tar.tmp"))
    os.replace(target.with_suffix(".tar.tmp"), target)
    stage.unlink()
    return vid, len(listed), len(blank)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--t50-zip", type=Path, required=True, help="Read recording by recording, so a mounted drive works")
    parser.add_argument("--out-dir", type=Path, required=True, help="Private folder for VID*.tar")
    parser.add_argument("--unpack-to", type=Path, help="Also unpack to this folder, ready for TaskViewDataset")
    parser.add_argument("--extra-recordings", action="store_true", help="Only the five recordings outside Cholec80")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    out = ensure_safe_output_dir(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.t50_zip) as archive:
        jobs = [(str(args.t50_zip), vid, listed, str(out)) for vid, listed in sorted(members(archive.namelist(), args.extra_recordings).items())]
    total = blanks = 0
    with Pool(args.workers) as pool:
        for vid, images, blank in pool.imap_unordered(pack, jobs):
            total, blanks = total + images, blanks + blank
            print(vid, images, "blank", blank, flush=True)
            if args.unpack_to:
                safe_unpack_tar(out / f"{vid}.tar", args.unpack_to / "CholecT50" / "videos", expected_size=SIZE)
    print(json.dumps({"recordings": len(jobs), "images": total, "blank": blanks,
                      "bytes": sum(p.stat().st_size for p in out.glob("VID*.tar"))}))


if __name__ == "__main__":
    main()
