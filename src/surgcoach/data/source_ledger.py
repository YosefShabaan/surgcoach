"""S54 source ledger audit only. This module never creates or approves targets.

It assigns one disposition to every workbook row, in a fixed order, so that two
people counting the same workbook get the same totals. It needs clocks and one
flag for all-zero rows. It takes no grade values.

Order: invalid clock, overlap, held recording, all-zero, pending. Overlap uses
inclusive end seconds and every row with a valid clock, including held and all-zero
rows. A row is invalid when a time is not an integer, when it does not end after it
starts, or when it ends outside the recording.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

FPS = 25
DISPOSITIONS = ("invalid", "overlap", "held", "all_zero", "pending")


@dataclass(frozen=True)
class SourceRow:
    parent: str
    segment: str
    start_second: int
    end_second: int
    all_zero: bool


def classify_rows(
    rows: Iterable[SourceRow],
    *,
    recording_frames: Mapping[str, int],
    held_parents: set[str],
) -> dict[tuple[str, str], str]:
    """Return ``{(parent, segment): disposition}``. Keep the result private."""
    if not held_parents <= set(recording_frames):
        # A misspelled hold must not silently release a recording.
        raise ValueError("Held recording is missing from the recording list")
    result: dict[tuple[str, str], str] = {}
    usable: dict[str, list[SourceRow]] = defaultdict(list)
    zero = {}
    for row in rows:
        if not all(isinstance(v, str) and v and v == v.strip() for v in (row.parent, row.segment)):
            raise ValueError("Row without identity")
        if type(row.all_zero) is not bool:
            raise ValueError("The all-zero flag must be a boolean")
        frames = recording_frames.get(row.parent)
        if type(frames) is not int or frames <= 0:
            raise ValueError("Missing or invalid recording length")
        key = (row.parent, row.segment)
        if key in zero:
            raise ValueError("Duplicate source key")
        zero[key] = row.all_zero
        if (type(row.start_second) is not int or type(row.end_second) is not int
                or not 0 <= row.start_second < row.end_second
                or row.end_second * FPS >= frames):
            result[key] = "invalid"
        else:
            usable[row.parent].append(row)

    for parent, items in usable.items():
        ordered = sorted(items, key=lambda r: (r.start_second, r.end_second, r.segment))
        for i, left in enumerate(ordered):
            for right in ordered[i + 1:]:
                if right.start_second > left.end_second:
                    break
                result[(parent, left.segment)] = result[(parent, right.segment)] = "overlap"
        for row in items:
            key = (parent, row.segment)
            if key not in result:
                result[key] = ("held" if parent in held_parents else "all_zero" if zero[key] else "pending")
    return result


def summarize(dispositions: Mapping[tuple[str, str], str]) -> dict[str, int]:
    """Aggregate counts without identifiers."""
    counts = Counter(dispositions.values())
    return {"rows": len(dispositions), **{name: counts[name] for name in DISPOSITIONS},
            "pending_parents": len({key[0] for key, value in dispositions.items() if value == "pending"})}


# Published in docs/datasets/03_CVS.md. Compare with these. Never tune a rule to match them.
PUBLISHED_LEDGER = {"rows": 572, "invalid": 5, "overlap": 76, "held": 3, "all_zero": 206,
                    "pending": 282, "pending_parents": 67}
