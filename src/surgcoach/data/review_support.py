"""Pilot selection, blinded forms, agreement and class support (R12, R14).

These tools prepare and count human decisions. They make none. Any record that
links a form to its segment, and every per-segment result, stays private.
"""
from __future__ import annotations

import random
import statistics
from collections import Counter, defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

GRADES = (0, 1, 2)


def _interval(start: object, stop: object) -> bool:
    return type(start) is int and type(stop) is int and 0 <= start < stop


@dataclass(frozen=True)
class Candidate:
    segment_id: str = field(repr=False)
    parent: str = field(repr=False)
    split: str
    start_frame: int
    stop_frame: int
    grade: int = field(repr=False)
    boundary_dispute: bool = False

    def __post_init__(self) -> None:
        if type(self.grade) is not int or self.grade not in GRADES or not _interval(self.start_frame, self.stop_frame):
            raise ValueError("Expected a grade of 0, 1 or 2 and a non-empty interval")
        if self.split not in ("train", "val"):
            raise ValueError("Test grades are sealed and are never counted here")


def select_pilot(
    candidates: Sequence[Candidate], *, seed: int, per_grade: int = 2, disputes: int = 2, trials: int = 2000
) -> list[Candidate]:
    """Pick segments from different operations with the required number of boundary disputes."""
    if len({c.segment_id for c in candidates}) != len(candidates):
        raise ValueError("Segment identifiers must be unique")
    if any(c.split != "train" for c in candidates):
        raise ValueError("The pilot uses training segments only")
    pool = sorted(candidates, key=lambda c: c.segment_id)
    rng = random.Random(seed)
    scarce_first = sorted(GRADES, key=lambda g: len({c.parent for c in pool if c.grade == g}))
    for _ in range(trials):
        chosen, used = [], set()
        for grade in scarce_first:
            for _ in range(per_grade):
                options = [c for c in pool if c.grade == grade and c.parent not in used]
                if not options:
                    break
                pick = rng.choice(options)
                chosen.append(pick)
                used.add(pick.parent)
        if len(chosen) == per_grade * len(GRADES) and sum(c.boundary_dispute for c in chosen) == disputes:
            rng.shuffle(chosen)
            return chosen
    raise ValueError("No selection met the rules. Relax a rule on purpose, not in code")


def blinded_forms(pilot: Sequence[Candidate]) -> tuple[list[dict[str, object]], dict[str, str]]:
    """Return forms without grade, parent or dispute flag, and the private linkage."""
    forms, linkage = [], {}
    for number, item in enumerate(pilot, 1):
        form_id = f"form-{number:02d}"
        linkage[form_id] = item.segment_id
        forms.append({"form_id": form_id, "start_frame": item.start_frame, "stop_frame": item.stop_frame,
                      "visibility": None, "reviewed_start": None, "reviewed_stop": None, "minutes": None})
    return forms, linkage


def interval_iou(a: tuple[int, int], b: tuple[int, int]) -> float:
    """Overlap of two half-open intervals divided by their union."""
    if any(not 0 <= start < stop for start, stop in (a, b)):
        raise ValueError("Intervals must be non-empty and half-open")
    shared = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    return shared / (a[1] - a[0] + b[1] - b[0] - shared)


def agreement(pairs: Sequence[tuple[dict[str, object], dict[str, object]]]) -> dict[str, object]:
    """Compare two independent reviews of the same forms. Return aggregates only.

    Timing is compared only where both reviewers called the segment assessable. Each form
    counts once, so a repeated form is an error.
    """
    if not pairs:
        raise ValueError("No reviews to compare")
    forms = [a["form_id"] for a, _ in pairs]
    if any(not isinstance(f, str) or not f.strip() for f in forms) or len(set(forms)) != len(forms):
        raise ValueError("Every pair needs its own form")
    same, ious, starts, stops = 0, [], [], []
    for a, b in pairs:
        if a["form_id"] != b["form_id"]:
            raise ValueError("Reviews belong to different forms")
        for review in (a, b):
            if review["visibility"] not in ("assessable", "not_assessable", "unknown"):
                raise ValueError("Visibility is missing or unknown to the form")
            if review["visibility"] == "assessable" and not _interval(review["reviewed_start"], review["reviewed_stop"]):
                raise ValueError("An assessable form needs integer start and stop frames")
        same += a["visibility"] == b["visibility"]
        if a["visibility"] == b["visibility"] == "assessable":
            ious.append(interval_iou((a["reviewed_start"], a["reviewed_stop"]),
                                     (b["reviewed_start"], b["reviewed_stop"])))
            starts.append(abs(a["reviewed_start"] - b["reviewed_start"]))
            stops.append(abs(a["reviewed_stop"] - b["reviewed_stop"]))
    return {"forms": len(pairs), "same_visibility": same, "timed_forms": len(ious),
            "median_iou": statistics.median(ious) if ious else None, "lowest_iou": min(ious) if ious else None,
            "largest_start_gap_frames": max(starts, default=None),
            "largest_stop_gap_frames": max(stops, default=None)}


def class_support(
    items: Sequence[Candidate], *, minimum_parents: int, accepted: Collection[str] | None = None
) -> dict[str, object]:
    """Count segments and operations per grade, and the worst loss from removing one operation.

    Set ``minimum_parents`` before looking at the result. ``accepted`` limits the count to
    reviewed segments. A missing or thin grade makes a three-class comparison unsupported.
    """
    if type(minimum_parents) is not int or minimum_parents < 2:
        raise ValueError("Require at least two operations per grade")
    known = {c.segment_id for c in items}
    if len(known) != len(items):
        raise ValueError("Segment identifiers must be unique")
    if accepted is not None and not set(accepted) <= known:
        raise ValueError("An accepted segment is not in the list")
    if len({c.split for c in items}) > 1:
        raise ValueError("Count one split at a time")
    counts: dict[int, Counter] = defaultdict(Counter)
    for item in items:
        if accepted is None or item.segment_id in accepted:
            counts[item.grade][item.parent] += 1
    grades = {}
    for grade in GRADES:
        by_parent = counts[grade]
        total = sum(by_parent.values())
        largest = max(by_parent.values(), default=0)
        grades[grade] = {"segments": total, "operations": len(by_parent),
                         "fewest_segments_after_removing_one_operation": total - largest,
                         "largest_share_of_one_operation": round(largest / total, 3) if total else None}
    return {"grades": grades, "distinct_operations": len({p for c in counts.values() for p in c}),
            "three_class_supported": all(g["operations"] >= minimum_parents for g in grades.values())}
