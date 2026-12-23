"""Compare two clean builds and trace supervised rows to decisions (K04).

This module reads finished manifests. It builds nothing and approves nothing.
"""
from __future__ import annotations

import csv
import hashlib
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

LABEL_SOURCES = ("reviewed_segment", "background")
GRADES = (0, 1, 2)
# The same rule as the R11 contract. The sealed test split has no use on purpose.
USE_BY_SPLIT = {"train": "training", "val": "validation"}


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
    """One reviewed interval. Build it from the review contract with ``approved_intervals``."""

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


@dataclass(frozen=True)
class AuthorizedBackground:
    """Frames that a named, approved policy allows as background. None exists today."""

    parent: str = field(repr=False)
    split: str
    start_frame: int
    stop_frame: int
    policy_reference: str


def approved_intervals(eligible: Iterable[object]) -> list[ApprovedInterval]:
    """Convert the eligible segments of the R11 contract. The use must fit the split."""
    result = []
    for item in eligible:
        if item.split not in USE_BY_SPLIT or USE_BY_SPLIT[item.split] != item.intended_use:
            raise ValueError("The authorized use does not fit the split")
        result.append(ApprovedInterval(item.parent_id, item.split, item.start_frame, item.stop_frame, item.grade))
    return result


def _bounds_ok(item: object) -> bool:
    return type(item.start_frame) is int and type(item.stop_frame) is int and 0 <= item.start_frame < item.stop_frame


def _overlap(a: object, b: object) -> bool:
    return a.start_frame < b.stop_frame and b.start_frame < a.stop_frame


def _by_parent(items: Iterable[object]) -> dict[str, list]:
    groups: dict[str, list] = defaultdict(list)
    for item in items:
        groups[item.parent].append(item)
    return groups


def _check_intervals(approved, blocked, background, held, splits) -> None:
    """An approval that contradicts the split, a hold or another interval is an error."""
    if not set(splits.values()) <= {"train", "val", "test"}:
        raise ValueError("Unknown split")
    if isinstance(held, str) or not set(held) <= set(splits):
        # A misspelled hold must not silently release an operation.
        raise ValueError("A held operation is missing from the frozen split")
    for item in (*approved, *blocked, *background):
        if not _bounds_ok(item) or item.parent not in splits:
            raise ValueError("Interval with invalid bounds or an unknown operation")
    for item in (*approved, *background):
        if item.split not in USE_BY_SPLIT or splits[item.parent] != item.split:
            raise ValueError("Supervision is limited to the frozen training and validation operations")
        if item.parent in held:
            raise ValueError("Supervision was approved for a held operation")
    if any(type(item.grade) is not int or item.grade not in GRADES for item in approved):
        raise ValueError("An approved grade must be 0, 1 or 2")
    if any(not isinstance(i.policy_reference, str) or not i.policy_reference.strip() for i in background):
        raise ValueError("Background needs a reference to the approved policy")
    stops, allowed = _by_parent(blocked), _by_parent(background)
    for parent, items in _by_parent(approved).items():
        ordered = sorted(items, key=lambda i: i.start_frame)
        if any(_overlap(a, b) for a, b in zip(ordered, ordered[1:])):
            raise ValueError("Two approved intervals overlap")
        if any(_overlap(a, b) for a in items for b in stops.get(parent, []) + allowed.get(parent, [])):
            raise ValueError("An approved interval overlaps a blocked or background interval")


def trace_supervision(
    rows: Sequence[dict[str, object]],
    approved: Sequence[ApprovedInterval],
    blocked: Sequence[BlockedInterval],
    *,
    held: Collection[str],
    splits: dict[str, str],
    background: Sequence[AuthorizedBackground] = (),
) -> dict[str, int]:
    """Count supervised rows by the first problem found, or as traced.

    A row holds ``video_id``, ``frame_idx``, ``split``, ``label`` and ``label_source``.
    A reviewed row must fall in one approved interval of its own split and grade. A
    background row must have grade 0 and fall in an ``AuthorizedBackground`` interval.
    Without one, every background row is reported as unauthorized. A test row is always
    a problem. Contradictory approvals raise an error. Only ``traced`` and ``background``
    are acceptable in a release.
    """
    _check_intervals(approved, blocked, background, held, splits)
    reviewed, stops, allowed = _by_parent(approved), _by_parent(blocked), _by_parent(background)
    result: Counter = Counter()
    seen = set()
    for row in rows:
        parent, frame, label = row["video_id"], row["frame_idx"], row["label"]
        if (type(frame) is not int or frame < 0 or type(label) is not int or label not in GRADES
                or row["label_source"] not in LABEL_SOURCES):
            raise ValueError("A row has an invalid frame, label or label source")

        def covering(groups: dict[str, list]) -> list:
            return [i for i in groups.get(parent, []) if i.start_frame <= frame < i.stop_frame]

        inside = covering(reviewed)
        if (parent, frame) in seen:
            result["repeated_row"] += 1
        elif parent not in splits or row["split"] != splits[parent]:
            result["wrong_split"] += 1
        elif row["split"] not in USE_BY_SPLIT:
            result["sealed_split"] += 1
        elif parent in held:
            result["held_operation"] += 1
        elif covering(stops):
            result["blocked_interval"] += 1
        elif row["label_source"] == "background":
            if inside or label != 0:
                result["background_problem"] += 1
            else:
                result["background" if covering(allowed) else "background_not_authorized"] += 1
        elif len(inside) != 1 or inside[0].grade != label:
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
