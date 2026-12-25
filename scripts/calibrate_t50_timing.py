"""Measure the frame offset between CholecT50 images and the Cholec80 videos.

For sampled keys of each shared recording, the CholecT50 image is compared with every Cholec80
frame within two seconds of ``key * 25``. No label is read. The report has one row per recording.

Only training recordings of the frozen split are opened. Validation, test, held and quarantined
recordings are refused before any media file is touched, and so is a report that already names one.
"""
from __future__ import annotations

import argparse
from collections import Counter
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
import zipfile

import numpy as np

from surgcoach.data.splits import SPLIT_SHA256, frozen_split_of
from surgcoach.data.two_structures import HELD_SURGERIES

FPS, REACH, SIZE = 25, 50, (107, 60)
QUARANTINED = "VID56"


def allowed_recordings(split_of: dict[str, str]) -> frozenset[str]:
    return frozenset(f"VID{v[5:]}" for v, s in split_of.items() if s == "train" and v not in HELD_SURGERIES) - {QUARANTINED}


def open_report(path: Path, allowed: frozenset[str], keys: int) -> dict[str, object]:
    """Start or resume a report. One made without the training-only rule is refused, not cleaned."""
    if not path.is_file():
        return {"population": "train", "split_sha256": SPLIT_SHA256, "keys_asked": keys, "recordings": {}}
    report = json.loads(path.read_text(encoding="utf-8"))
    if (report.get("population"), report.get("split_sha256")) != ("train", SPLIT_SHA256) or not set(report["recordings"]) <= allowed:
        raise SystemExit("The report was not made under the training-only rule. Keep it as evidence and write a new file")
    if report.get("keys_asked") != keys:
        raise SystemExit("The report was made with another --keys. Write a new file")
    return report


def small(image) -> np.ndarray:
    pixels = np.asarray(image.convert("L").resize(SIZE), dtype=np.float32)
    return pixels - pixels.mean()


def offsets_of(mp4: Path, images: dict[int, np.ndarray]) -> dict[int, tuple[int, float, float]]:
    """Return offset in frames, error there, and error at ``key * 25``, for each key that decodes."""
    import av

    result = {}
    with av.open(str(mp4)) as box:
        stream = box.streams.video[0]
        stream.thread_type = "AUTO"
        first = float((stream.start_time or 0) * stream.time_base)
        for key, target in sorted(images.items()):
            box.seek(int((first + max(0, key - 3)) / stream.time_base), stream=stream, backward=True)
            errors = {}
            for frame in box.decode(stream):
                index = round((float(frame.pts * stream.time_base) - first) * FPS)
                if index > key * FPS + REACH:
                    break
                if index >= key * FPS - REACH:
                    errors[index - key * FPS] = float(np.abs(small(frame.to_image()) - target).mean())
            if 0 in errors:
                best = min(errors, key=lambda d: (errors[d], abs(d)))
                result[key] = (best, errors[best], errors[0])
    return result


def main() -> None:
    from PIL import Image

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--videos-dir", type=Path, required=True)
    parser.add_argument("--t50-zip", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--keys", type=int, default=12, help="Keys sampled per recording")
    parser.add_argument("--only")
    args = parser.parse_args()
    allowed = allowed_recordings(frozen_split_of())
    asked = set(args.only.split(",")) if args.only else set(allowed)
    if not asked <= allowed:
        raise SystemExit(f"Not training recordings: {sorted(asked - allowed)}. Nothing was opened")
    whole = open_report(args.out, allowed, args.keys)
    report = whole["recordings"]
    with zipfile.ZipFile(args.t50_zip) as archive:
        keys: dict[str, list[int]] = {}
        for name in archive.namelist():
            match = re.fullmatch(r"CholecT50/videos/(VID\d+)/(\d{6})\.png", name)
            if match and match.group(1) in asked:
                keys.setdefault(match.group(1), []).append(int(match.group(2)))
        for vid in sorted(keys):
            mp4 = args.videos_dir / f"video{int(vid[3:]):02d}.mp4"
            if vid in report or not mp4.is_file():
                continue
            chosen = sorted(keys[vid])
            if len(chosen) < args.keys + 10:
                print(vid, "skipped: too few images", flush=True)
                continue
            chosen = [chosen[i] for i in np.linspace(5, len(chosen) - 6, args.keys, dtype=int)]
            images = {}
            for key in chosen:
                image = Image.open(io.BytesIO(archive.read(f"CholecT50/videos/{vid}/{key:06d}.png")))
                if max(hi for _, hi in image.convert("RGB").getextrema()) > 16:
                    images[key] = small(image)
            # Seeking inside a mounted Drive file is slow and can drop the mount, so copy it first.
            with tempfile.TemporaryDirectory() as temp:
                found = offsets_of(Path(shutil.copyfile(mp4, Path(temp) / mp4.name)), images)
            votes = Counter(best for best, _, _ in found.values())
            report[vid] = {"keys": len(found), "offset_frames": votes.most_common(1)[0][0] if votes else None,
                           "votes": dict(sorted(votes.items())), "by_key": {k: v[0] for k, v in found.items()},
                           "median_error_best": float(np.median([v[1] for v in found.values()])) if found else None,
                           "median_error_at_zero": float(np.median([v[2] for v in found.values()])) if found else None}
            args.out.write_text(json.dumps(whole, indent=1) + "\n", encoding="utf-8")
            print(vid, json.dumps({k: v for k, v in report[vid].items() if k != "by_key"}), flush=True)


if __name__ == "__main__":
    main()
