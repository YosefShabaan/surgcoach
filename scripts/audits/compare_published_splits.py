"""Compare published dataset partitions with the frozen project split (M01 and M06).

Reads public split files only. Output is aggregate counts. Video numbers are the public
Cholec80 numbers, where 1 to 80 are shared and a higher number is another recording.

    python scripts/audits/compare_published_splits.py --native CholecT50_splits.json

The split files come from github.com/CAMMA-public/camma_dataset_overlaps, which states a
non-commercial share-alike licence. They are not copied into this repository.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

PARTITIONS = ("train", "val", "test")
FROZEN_SPLIT = Path(__file__).resolve().parents[2] / "manifests" / "v1.0" / "splits_v1.json"


def assignments(split: dict[str, list]) -> dict[int, str]:
    """Map each recording number to its partition. A number may appear once only.

    Other partition names are refused. The leakage counts look for ``train``, so ``TRAIN``
    would hide an overlap.
    """
    if not split or not set(split) <= set(PARTITIONS):
        raise ValueError(f"Partition names must be among {PARTITIONS}. Rename them first")
    result: dict[int, str] = {}
    for name, recordings in split.items():
        for recording in recordings:
            digits = "".join(ch for ch in str(recording) if ch.isdigit())
            if not digits or int(digits) in result:
                raise ValueError("A recording has no number or is listed twice")
            result[int(digits)] = name
    return result


def compare(native: dict[str, list], frozen: dict[str, list]) -> dict[str, object]:
    """Count shared recordings by (native, frozen) partition and the two leakage directions."""
    a, b = assignments(native), assignments(frozen)
    shared = a.keys() & b.keys()
    table = Counter((a[key], b[key]) for key in shared)
    return {
        "native_recordings": len(a),
        "shared": len(shared),
        "not_in_frozen": len(a.keys() - shared),
        "table": {f"{x} -> {y}": n for (x, y), n in sorted(table.items())},
        "same_partition": sum(n for (x, y), n in table.items() if x == y),
        # A model trained on the native partition has seen these held-out recordings.
        "native_train_but_frozen_heldout": sum(n for (x, y), n in table.items() if x == "train" != y),
        # The native benchmark would score these recordings after project training saw them.
        "native_heldout_but_frozen_train": sum(n for (x, y), n in table.items() if y == "train" != x),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--frozen", type=Path, default=FROZEN_SPLIT)
    args = parser.parse_args(argv)
    native, frozen = (json.loads(p.read_text(encoding="utf-8")) for p in (args.native, args.frozen))
    print(json.dumps(compare(native, frozen), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
