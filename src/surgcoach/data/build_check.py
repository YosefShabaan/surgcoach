"""Compare two clean builds and trace supervised rows to decisions (K04).

This module reads finished manifests. It builds nothing and approves nothing.
"""
from __future__ import annotations

import csv
import hashlib
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path

LABEL_SOURCES = ("reviewed_segment", "background")


def tree_digests(root: Path) -> dict[str, str]:
    """Hash every file under a build. A symbolic link is refused."""
    if not root.is_dir():
        raise ValueError("A build must be a directory")
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("A build must not contain links")
        if path.is_file():
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(block)
            result[path.relative_to(root).as_posix()] = digest.hexdigest()
    return result


def compare_builds(first: Path, second: Path) -> dict[str, object]:
    """Report whether two separate, non-empty builds hold the same bytes."""
    a, b = first.resolve(), second.resolve()
    if a == b or a in b.parents or b in a.parents:
        raise ValueError("Compare two separate destinations")
    left, right = tree_digests(first), tree_digests(second)
    if not left or not right:
        raise ValueError("A build is empty")
    return {"files": len(left), "identical": left == right,
            "changed": sorted(k for k in left.keys() & right.keys() if left[k] != right[k]),
            "only_first": sorted(left.keys() - right.keys()), "only_second": sorted(right.keys() - left.keys())}


@dataclass(frozen=True)
class ApprovedInterval:
    parent: str = field(repr=False)
    split: str
    start_frame: int
    stop_frame: int
    grade: int


@dataclass(frozen=True)
class BlockedInterval:
    parent: str = field(repr=False)
    start_frame: int
    stop_frame: int


def trace_supervision(
    rows: Sequence[dict[str, object]],
    approved: Sequence[ApprovedInterval],
    blocked: Sequence[BlockedInterval],
    *,
    held: Collection[str],
    splits: dict[str, str],
) -> dict[str, int]:
    """Count supervised rows by the first problem found, or as traced.

    A row holds ``video_id``, ``frame_idx``, ``split``, ``label`` and ``label_source``.
    A reviewed row must fall in one approved interval of its own split and grade. A
    background row must have grade 0 and must not touch a blocked or approved interval.
    """
    result: Counter = Counter()
    seen = set()
    for row in rows:
        parent, frame = row["video_id"], row["frame_idx"]
        if type(frame) is not int or type(row["label"]) is not int or row["label_source"] not in LABEL_SOURCES:
            raise ValueError("A row has an invalid frame, label or label source")
        inside = [i for i in approved if i.parent == parent and i.start_frame <= frame < i.stop_frame]
        in_blocked = any(i.parent == parent and i.start_frame <= frame < i.stop_frame for i in blocked)
        if (parent, frame) in seen:
            result["repeated_row"] += 1
        elif parent not in splits or row["split"] != splits[parent]:
            result["wrong_split"] += 1
        elif parent in held:
            result["held_operation"] += 1
        elif in_blocked:
            result["blocked_interval"] += 1
        elif row["label_source"] == "background":
            result["background_problem" if inside or row["label"] != 0 else "background"] += 1
        elif len(inside) != 1 or inside[0].split != row["split"] or inside[0].grade != row["label"]:
            result["no_matching_decision"] += 1
        else:
            result["traced"] += 1
        seen.add((parent, frame))
    return dict(sorted(result.items()))


def read_rows(path: Path) -> list[dict[str, object]]:
    """Read the five needed columns of a CSV manifest."""
    with path.open(newline="", encoding="utf-8") as handle:
        return [{"video_id": r["video_id"], "frame_idx": int(r["frame_idx"]), "split": r["split"],
                 "label": int(r["label"]), "label_source": r["label_source"]} for r in csv.DictReader(handle)]
