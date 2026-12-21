"""Resumable 1 FPS frame cache extractor for SurgCoach Data Release v1.0.

Decodes each Cholec80 MP4 once via PyAV, saves 256x256 JPEG (Q95) frames at 1 FPS
(every 25th frame), and writes a `_done.ok` marker per video so Colab disconnects
can resume cleanly without re-decoding finished surgeries.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import av
from PIL import Image


def extract_video_1fps(
    mp4_path: Path,
    out_video_dir: Path,
    size: int = 256,
    jpeg_quality: int = 95,
    fps_stride: int = 25,
) -> int:
    done_marker = out_video_dir / "_done.ok"
    if done_marker.exists():
        return -1

    out_video_dir.mkdir(parents=True, exist_ok=True)
    saved = 0
    with av.open(str(mp4_path)) as container:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"
        for idx, frame in enumerate(container.decode(video=0)):
            if idx % fps_stride != 0:
                continue
            sec = idx // fps_stride
            img = frame.to_image().convert("RGB").resize((size, size), Image.Resampling.BILINEAR)
            img.save(out_video_dir / f"{sec:06d}.jpg", format="JPEG", quality=jpeg_quality)
            saved += 1

    done_marker.write_text(json.dumps({"saved_frames": saved, "size": size}), encoding="utf-8")
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract resumable 1 FPS JPEG cache for Cholec80.")
    parser.add_argument("--videos-dir", type=Path, required=True, help="Path to Cholec80/videos")
    parser.add_argument("--cache-root", type=Path, required=True, help="Output directory for 1 FPS cache")
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--quality", type=int, default=95)
    args = parser.parse_args()

    mp4s = sorted(args.videos_dir.glob("video*.mp4"))
    if not mp4s:
        raise FileNotFoundError(f"No video*.mp4 files found in {args.videos_dir}")

    for i, mp4 in enumerate(mp4s, 1):
        vid = mp4.stem
        n = extract_video_1fps(mp4, args.cache_root / vid, size=args.size, jpeg_quality=args.quality)
        status = "skipped (already done)" if n == -1 else f"saved {n} frames"
        print(f"[{i:02d}/{len(mp4s):02d}] {vid}: {status}", flush=True)


if __name__ == "__main__":
    main()
