"""S54 timing audit only. This module never creates or approves targets.

The caller supplies the complete source interval inventory for each included
training surgery, including rows outside the historical queue. Frozen split
membership and source identity must be verified upstream. No grades or media
are needed. Do not infer that an unobserved interval is safe background.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable, Mapping

FPS = 25


@dataclass(frozen=True)
class Interval:
    parent: str
    segment: str
    start_second: int
    end_second: int


def _outside(row: Interval, recording_frames: Mapping[str, int] | None) -> bool:
    if recording_frames is None:
        return False
    total = recording_frames.get(row.parent)
    if type(total) is not int or total <= 0:
        raise ValueError("Missing or invalid recording length")
    return row.end_second * FPS >= total


def compare_endpoints(
    source: Iterable[Interval],
    *,
    proposed: set[tuple[str, str]],
    deferred: set[tuple[str, str]],
    train_parents: set[str],
    held_parents: set[str],
    first_clipping_frame: Mapping[str, int],
    recording_frames: Mapping[str, int] | None = None,
) -> dict[str, int]:
    """Compare workbook-inclusive and pre-clipping 1 Hz counts, by segment.

    Frame numbers are zero-based. Count each proposed segment once. A held
    parent takes precedence over invalid clocks, deferral and overlap, in
    that order. Both sides of an inclusive overlap are disputed. A missing
    phase boundary cannot silently stand in for the end of the recording.

    A row that does not end after it starts is invalid, as in ``source_ledger``.
    Pass ``recording_frames`` for any real queue. A row whose end lies outside the
    recording is then invalid and cannot dispute its neighbours. Without it, one
    mistyped end time can remove valid segments from the comparison.

    With ``recording_frames``, every given clipping frame must also exist in its
    recording, so ``cut == length`` is an error. ``recording_bounds_checked`` in the
    result is 0 when no lengths were given. Do not report such a run on a real queue.
    """
    if recording_frames is not None:
        for parent in first_clipping_frame.keys() & train_parents:
            cut, total = first_clipping_frame[parent], recording_frames.get(parent)
            if type(total) is not int or total <= 0:
                raise ValueError("Missing or invalid recording length")
            if type(cut) is not int or not 0 <= cut < total:
                raise ValueError("First clipping frame is outside the recording")
    rows = {}
    groups = defaultdict(list)
    invalid = set()
    for row in source:
        if (not isinstance(row.parent, str) or not row.parent.strip()
                or not isinstance(row.segment, str) or not row.segment.strip()
                or row.parent not in train_parents):
            raise ValueError("Expected identified training intervals only")
        key = (row.parent, row.segment)
        if key in rows:
            raise ValueError("Duplicate source key")
        rows[key] = row
        if (type(row.start_second) is not int or type(row.end_second) is not int
                or not 0 <= row.start_second < row.end_second
                or _outside(row, recording_frames)):
            invalid.add(key)
        else:
            groups[row.parent].append(row)
    if not proposed or not proposed <= rows.keys() or not deferred <= proposed:
        raise ValueError("Missing proposals or inconsistent queue membership")

    disputed = set()
    for parent, intervals in groups.items():
        ordered = sorted(intervals, key=lambda r: (r.start_second, r.end_second, r.segment))
        for i, left in enumerate(ordered):
            for right in ordered[i + 1:]:
                if right.start_second > left.end_second:
                    break
                disputed.update(((parent, left.segment), (parent, right.segment)))

    counts = Counter(held=0, invalid=0, deferred=0, overlap=0, compared=0,
                     workbook_anchors=0, capped_anchors=0, affected_segments=0)
    parents, affected = set(), set()
    for key in proposed:
        row = rows[key]
        if row.parent in held_parents:
            counts["held"] += 1
        elif key in invalid:
            counts["invalid"] += 1
        elif key in deferred:
            counts["deferred"] += 1
        elif key in disputed:
            counts["overlap"] += 1
        else:
            cut = first_clipping_frame.get(row.parent)
            if type(cut) is not int or cut < 0:
                raise ValueError("Missing or invalid first clipping frame")
            # An integer-second anchor t survives exactly when FPS * t < cut.
            stop = row.end_second + 1
            capped_stop = min(stop, (cut + FPS - 1) // FPS)
            full = stop - row.start_second
            capped = max(0, capped_stop - row.start_second)
            counts["compared"] += 1
            counts["workbook_anchors"] += full
            counts["capped_anchors"] += capped
            parents.add(row.parent)
            if full != capped:
                counts["affected_segments"] += 1
                affected.add(row.parent)
    return dict(counts, proposed=len(proposed), parents=len(parents),
                affected_parents=len(affected),
                recording_bounds_checked=int(recording_frames is not None),
                removed_anchors=counts["workbook_anchors"] - counts["capped_anchors"])
