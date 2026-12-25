"""Channel mean and deviation of the training images, for E05. Also counts the images without a view, for E01.

    python scripts/audits/measure_normalization.py <local folder made by surgcoach.data.model_data> <new json file>

Every labelled image of the training split is read once: the phase table for Cholec80, the triplet table for CholecT50.
Validation images are only counted for E01. They never enter the mean.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np

from surgcoach.data.model_data import VERSION, open_task
from surgcoach.data.usage import no_view


def one(job: tuple[str, str, str, int, int]) -> tuple[np.ndarray, np.ndarray, int, int]:
    local, task, split, start, stop = job
    data = open_task(local, task, split, window=1)
    total, squares, pixels, hidden = np.zeros(3), np.zeros(3), 0, 0
    for i in range(start, min(stop, len(data))):
        x = data[i]["image"][0].numpy().astype(np.float64)
        total += x.sum(axis=(1, 2))
        squares += (x ** 2).sum(axis=(1, 2))
        pixels += x.shape[1] * x.shape[2]
        hidden += no_view(x, task)
    return total, squares, pixels, hidden


def main() -> None:
    local, out = sys.argv[1], Path(sys.argv[2])
    if out.exists():
        raise FileExistsError(f"{out} exists. Choose a new file")
    result: dict[str, object] = {"about": "Channel mean and deviation of all labelled training images, on a 0 to 1 scale.", "data": VERSION}
    for source, task in (("cholec80", "phase"), ("cholect50", "triplets")):
        entry: dict[str, object] = {}
        for split in ("train", "val"):
            n, step = len(open_task(local, task, split)), 4000
            with ProcessPoolExecutor() as pool:
                parts = list(pool.map(one, [(local, task, split, s, s + step) for s in range(0, n, step)]))
            total, squares, pixels, hidden = (sum(p[k] for p in parts) for k in range(4))
            if split == "train":
                mean = total / pixels
                entry |= {"images": n, "mean": mean.round(4).tolist(), "std": np.sqrt(squares / pixels - mean ** 2).round(4).tolist()}
            entry[f"{split}_without_view"] = int(hidden)
        result[source] = entry
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
