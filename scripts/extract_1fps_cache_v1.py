"""Resumable 1 FPS .tar frame cache extractor for SurgCoach Data Release v1.0.

Decodes each Cholec80 MP4 once via PyAV into local temp SSD, packs 256x256 JPEG (Q95)
frames into ONE `.tar` archive per video (`<cache_root>/video01.tar` .. `video80.tar`)
to avoid Google Drive small-file throttling (80 files instead of ~184,000 tiny JPEGs).

Resumable: skips any video whose `<video_id>.tar` already exists.
Also provides `unpack_tars_to_local()` for fast Colab local SSD unpacking before training.
"""
from __future__ import annotations

import argparse
import shutil
import tarfile
import tempfile
from pathlib import Path

import av
from PIL import Image


def extract_video_to_tar(
    mp4_path: Path,
    out_tar_path: Path,
    size: int = 256,
    jpeg_quality: int = 95,
    fps_stride: int = 25,
) -> int:
    if out_tar_path.exists() and out_tar_path.stat().st_size > 0:
        return -1

    out_tar_path.parent.mkdir(parents=True, exist_ok=True)
    vid = mp4_path.stem
    saved = 0

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_vid_dir = Path(tmpdir) / vid
        tmp_vid_dir.mkdir(parents=True, exist_ok=True)

        with av.open(str(mp4_path)) as container:
            stream = container.streams.video[0]
            stream.thread_type = "AUTO"
            for idx, frame in enumerate(container.decode(video=0)):
                if idx % fps_stride != 0:
                    continue
                sec = idx // fps_stride
                img = frame.to_image().convert("RGB").resize((size, size), Image.Resampling.BILINEAR)
                img.save(tmp_vid_dir / f"{sec:06d}.jpg", format="JPEG", quality=jpeg_quality)
                saved += 1

        tmp_tar = Path(tmpdir) / f"{vid}.tar"
        with tarfile.open(tmp_tar, "w") as tf:
            tf.add(tmp_vid_dir, arcname=vid)

        shutil.move(str(tmp_tar), str(out_tar_path))

    return saved


def unpack_tars_to_local(tar_dir: Path, local_cache_root: Path) -> int:
    """Unpack video*.tar archives from Drive onto fast local SSD (e.g. /content/cache_1fps_v1)."""
    local_cache_root.mkdir(parents=True, exist_ok=True)
    tars = sorted(tar_dir.glob("video*.tar"))
    unpacked = 0
    for tp in tars:
        vid_dir = local_cache_root / tp.stem
        if vid_dir.exists() and any(vid_dir.iterdir()):
            continue
        with tarfile.open(tp, "r") as tf:
            tf.extractall(path=local_cache_root)
        unpacked += 1
    return unpacked


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract resumable 1 FPS .tar cache for Cholec80.")
    parser.add_argument("--videos-dir", type=Path, required=True, help="Path to Cholec80/videos")
    parser.add_argument("--cache-root", type=Path, required=True, help="Output directory for video*.tar files")
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--quality", type=int, default=95)
    args = parser.parse_args()

    mp4s = sorted(args.videos_dir.glob("video*.mp4"))
    if not mp4s:
        raise FileNotFoundError(f"No video*.mp4 files found in {args.videos_dir}")

    for i, mp4 in enumerate(mp4s, 1):
        vid = mp4.stem
        n = extract_video_to_tar(mp4, args.cache_root / f"{vid}.tar", size=args.size, jpeg_quality=args.quality)
        status = "skipped (already done)" if n == -1 else f"packed {n} frames -> {vid}.tar"
        print(f"[{i:02d}/{len(mp4s):02d}] {vid}: {status}", flush=True)


if __name__ == "__main__":
    main()
