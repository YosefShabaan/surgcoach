"""S54 queue membership audit only. This module never creates or approves targets.

It rebuilds the first training review queue from three key lists and the frozen
split, then accounts for every excluded key. It takes no grades. The report counts
validation and test keys and never lists them. ``first_queue`` holds training keys
for private use with ``queue_timing``. Keep it out of public output.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

Key = tuple[str, str]
SPLITS = ("train", "val", "test")


@dataclass(frozen=True)
class QueueAudit:
    first_queue: frozenset[Key] = field(repr=False)
    counts: Mapping[str, int]


def _keys(values: Iterable[Key], name: str) -> set[Key]:
    items = list(values)
    for item in items:
        if (type(item) is not tuple or len(item) != 2
                or not all(isinstance(part, str) and part and part == part.strip() for part in item)):
            raise ValueError(f"Invalid key in {name}")
    if len(set(items)) != len(items):
        raise ValueError(f"Repeated key in {name}")
    return set(items)


def parent_split(frozen: Mapping[str, Iterable[str]]) -> dict[str, str]:
    """Flatten the frozen split. A parent may appear once in the whole file."""
    if set(frozen) != set(SPLITS):
        raise ValueError("Expected train, val and test only")
    result: dict[str, str] = {}
    for split in SPLITS:
        if isinstance(frozen[split], str):
            raise ValueError("Expected a list of parents")
        for parent in frozen[split]:
            if not isinstance(parent, str) or not parent or parent != parent.strip():
                raise ValueError("Invalid parent")
            if parent in result:
                raise ValueError("Parent repeated in the frozen split")
            result[parent] = split
    return result


def reconcile_queue(
    *,
    candidates: Iterable[Key],
    historical: Iterable[Key],
    deferred: Iterable[Key],
    frozen_split: Mapping[str, Iterable[str]],
) -> QueueAudit:
    """Rebuild ``historical & frozen training - deferred`` and count every exclusion.

    ``candidates`` are the rows still pending after holds, clocks and overlaps.
    A historical key outside the candidates, a parent outside the split or a
    deferral outside the historical training keys is an error, not a silent drop.
    """
    splits = parent_split(frozen_split)
    pool = _keys(candidates, "candidates")
    past = _keys(historical, "historical")
    defer = _keys(deferred, "deferred")
    if any(parent not in splits for parent, _ in pool):
        raise ValueError("Candidate parent is missing from the frozen split")
    if not past <= pool:
        raise ValueError("Historical proposal is missing from the candidates")

    train = {key for key in pool if splits[key[0]] == "train"}
    past_train = past & train
    if not defer <= past_train:
        raise ValueError("Deferral is outside the historical training proposals")
    first = past_train - defer
    past_splits = [splits[parent] for parent, _ in past]
    counts = {
        "candidates": len(pool),
        "candidate_parents": len({parent for parent, _ in pool}),
        "candidates_train": len(train),
        "historical": len(past),
        "historical_train": len(past_train),
        "historical_val_excluded": past_splits.count("val"),
        "historical_test_excluded": past_splits.count("test"),
        "deferred": len(defer),
        "first_queue": len(first),
        "first_queue_parents": len({parent for parent, _ in first}),
        "train_needing_exposure_audit": len(train - past),
    }
    return QueueAudit(frozenset(first), counts)


def compare_counts(observed: Mapping[str, int], expected: Mapping[str, int]) -> dict[str, tuple[int | None, int]]:
    """Return ``{name: (observed, expected)}`` for each mismatch. Unknown names are mismatches."""
    return {name: (observed.get(name), value) for name, value in expected.items()
            if observed.get(name) != value}


# Published in docs/datasets/03_CVS.md and issue #7. A private run is compared with
# these numbers. They are never used to select or repair a queue.
PUBLISHED_COUNTS = {
    "candidates": 282, "candidate_parents": 67, "candidates_train": 179,
    "historical": 146, "historical_train": 83, "historical_val_excluded": 9,
    "historical_test_excluded": 54, "deferred": 14, "first_queue": 69,
    "first_queue_parents": 20, "train_needing_exposure_audit": 96,
}
PUBLISHED_TIMING = {
    "compared": 69, "parents": 20, "workbook_anchors": 2732, "capped_anchors": 2658,
    "removed_anchors": 74, "affected_segments": 12,
}
