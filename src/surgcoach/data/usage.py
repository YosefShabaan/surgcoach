"""Small helpers for the quality policies E01 to E06 in docs/DATA_QUALITY.md. All are optional.

    data = open_task(local, "action", "train")
    sampler = WeightedRandomSampler(sampling_weights(data, "sqrt_class"), num_samples=len(data))

They never change a label, remove a sample or touch validation.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
import json
from pathlib import Path

import numpy as np

STATISTICS = Path(__file__).resolve().parents[3] / "configs" / "normalization.json"
# Least red 1.5% of the training images. Nearly all of them show cloth, the room or the inside of the trocar.
RED_SHARE_LIMIT = {"cholec80": 0.3388, "cholect50": 0.3543}


def _runs(rows: Sequence[Mapping[str, str]]) -> list[int]:
    """Number the runs: neighbouring seconds of one recording with an unchanged label."""
    numbers, last, number = [0] * len(rows), None, -1
    for i in sorted(range(len(rows)), key=lambda i: (rows[i]["video_id"], int(rows[i]["timestamp_sec"]))):
        now = (rows[i]["video_id"], int(rows[i]["timestamp_sec"]), rows[i]["target"])
        if last is None or (now[0], now[2]) != (last[0], last[2]) or now[1] != last[1] + 1:
            number += 1
        numbers[i], last = number, now
    return numbers


def sampling_weights(dataset, by: str) -> list[float]:
    """Weights for ``WeightedRandomSampler``, in the order of the dataset. Training only.

    ``"sqrt_class"``: one over the square root of the label's count. For tools and triplets a label is the exact set.
    ``"run"``: every run of one unchanged label counts the same, however long it lasts.
    """
    rows = dataset.rows
    if any(row["split"] != "train" for row in rows):
        raise ValueError("Only training may be resampled. Leave validation as it is")
    if by not in ("sqrt_class", "run"):
        raise ValueError("Choose sqrt_class or run")
    keys = [row["target"] for row in rows] if by == "sqrt_class" else _runs(rows)
    counts = Counter(keys)
    return [counts[k] ** (-0.5 if by == "sqrt_class" else -1.0) for k in keys]


def normalization(task: str) -> tuple[list[float], list[float]]:
    """Channel mean and standard deviation of the training images of this task's source, on a 0 to 1 scale."""
    entry = json.loads(STATISTICS.read_text(encoding="utf-8"))["cholect50" if task == "triplets" else "cholec80"]
    return entry["mean"], entry["std"]


def no_view(image, task: str) -> bool:
    """True for a black, flat or outside view. ``image`` is [3, H, W] from 0 to 1.

    Use it to report validation results a second time without these images. Keep them in training.
    """
    rgb = np.asarray(image, dtype=np.float32) * 255
    grey = np.tensordot(np.array([0.299, 0.587, 0.114], dtype=np.float32), rgb, axes=1)
    means = rgb.reshape(3, -1).mean(axis=1) + 1e-6
    return bool(grey.max() <= 16.5 or grey.std() < 2
                or means[0] / means.sum() < RED_SHARE_LIMIT["cholect50" if task == "triplets" else "cholec80"])


def recording_mean(scores: Iterable[float], video_ids: Iterable[str]) -> float:
    """Mean over recordings of the mean score in each, so that a long operation does not count more."""
    groups: dict[str, list[float]] = defaultdict(list)
    for score, video in zip(scores, video_ids, strict=True):
        groups[video].append(float(score))
    if not groups:
        raise ValueError("No scores")
    return float(np.mean([np.mean(g) for g in groups.values()]))
