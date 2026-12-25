"""Measure every cached training and validation image. Nothing is removed or relabelled.

One row per image goes to a private CSV. Test images are not opened. Flags are decided later from
the training distribution, see ``analyze_training_data.py``.
"""
from __future__ import annotations

import argparse
import csv
import gzip
from multiprocessing import Pool
from pathlib import Path
import re

import numpy as np

from surgcoach.data.cache_audit import VerifiedCache
from surgcoach.data.io_safety import ensure_safe_output_dir
from surgcoach.data.splits import frozen_split_of
from surgcoach.data.task_views import EXTRA_T50
from surgcoach.data.two_structures import HELD_SURGERIES

COLUMNS = ("video_id", "timestamp_sec", "split", "max", "mean", "std", "dark_share", "bright_share", "sharpness", "contrast",
           "saturation", "dark_channel", "red_share", "change", "dhash")


def measure(image: np.ndarray, before: np.ndarray | None) -> tuple[list[object], np.ndarray]:
    """Return the measures of one RGB image and its small grey copy."""
    import cv2

    grey = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    h, w = grey.shape
    middle = grey[h // 8:h - h // 8, w // 8:w - w // 8]  # The corners are often the black edge of the scope.
    hsv = cv2.cvtColor(image, cv2.COLOR_RGB2HSV)
    low, high = np.percentile(middle, (5, 95))
    dark_channel = cv2.erode(image.min(axis=2), np.ones((9, 9), np.uint8))[h // 8:h - h // 8, w // 8:w - w // 8]
    small = cv2.resize(grey, (64, 64), interpolation=cv2.INTER_AREA).astype(np.float32)
    tiny = cv2.resize(grey, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (tiny[:, 1:] > tiny[:, :-1]).ravel()
    rgb = image.reshape(-1, 3).mean(axis=0) + 1e-6
    values = [int(grey.max()), grey.mean(), grey.std(), (middle <= 16).mean(), (middle >= 250).mean(),
              cv2.Laplacian(middle, cv2.CV_64F).var(), high - low, hsv[..., 1].mean(), dark_channel.mean(),
              rgb[0] / rgb.sum(), -1.0 if before is None else np.abs(small - before).mean(),
              f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"]
    return [v if isinstance(v, (int, str)) else round(float(v), 4) for v in values], small


def recording(job: tuple[str, str, str, str]) -> list[list[object]]:
    import cv2

    folder, video, split, suffix = job
    cv2.setNumThreads(1)
    rows, before, last = [], None, None
    cache = VerifiedCache()
    for path in sorted(Path(folder).glob(f"*{suffix}")):
        second = int(path.stem)
        data = np.frombuffer(cache.read(path), np.uint8)
        image = cv2.cvtColor(cv2.imdecode(data, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        values, small = measure(image, before if last == second - 1 else None)
        rows.append([video, second, split, *values])
        before, last = small, second
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images-root", type=Path, required=True, help="Folder with one folder per recording")
    parser.add_argument("--out", type=Path, required=True, help="Private .csv.gz file")
    parser.add_argument("--suffix", default=".jpg")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    ensure_safe_output_dir(args.out.parent, protected_dirs=(args.images_root,)).mkdir(parents=True, exist_ok=True)
    split_of = frozen_split_of()
    jobs = []
    for folder in sorted(p for p in args.images_root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        video = re.sub(r"^VID(?=\d{2}$)", "video", folder.name)
        split = "held" if video in HELD_SURGERIES else "extra" if folder.name in EXTRA_T50 else split_of.get(video)
        if split is None:
            raise ValueError(f"{folder.name} is not a known recording")
        if split != "test":
            jobs.append((str(folder), folder.name, split, args.suffix))
    with Pool(args.workers) as pool, gzip.open(args.out, "wt", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(COLUMNS)
        for rows in pool.imap(recording, jobs):
            writer.writerows(rows)
    print("recordings measured:", len(jobs))


if __name__ == "__main__":
    main()
