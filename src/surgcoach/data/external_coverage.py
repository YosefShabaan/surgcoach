"""Coverage register, causal clip range and freeze check for the external CholeCANE set (M08).

No function here reads media, predictions or label values beyond a class name.
Nothing here runs an evaluation.
"""
from __future__ import annotations

import datetime
import math
import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction

MEDIA_STATES = ("verified", "failed", "unchecked")
FREEZE_FIELDS = ("frozen_on", "model_digest", "checkpoint_selected_on", "threshold_digest", "transform_digest",
                 "class_list", "primary_metric", "history_steps", "abstention_rule", "exposure_record",
                 "coverage_digest", "requested_by")
PLACEHOLDERS = frozenset({"", "-", "?", "n/a", "na", "none", "null", "pending", "tba", "tbd", "todo", "unknown"})


@dataclass(frozen=True)
class ExternalRow:
    operation: str = field(repr=False)
    second: int
    media: str
    action: str | None
    complete_history: bool
    split: str = "ood_test"


def coverage(rows: Sequence[ExternalRow]) -> dict[str, object]:
    """Count every row once, by the first reason it cannot be scored.

    A row needs verified media and a listed action. Incomplete history is counted
    separately and does not remove the row.
    """
    seen, reasons = set(), Counter()
    eligible, support, histories = defaultdict(int), defaultdict(set), 0
    for row in rows:
        if row.split != "ood_test":
            raise ValueError("Every external row must stay in ood_test")
        if row.media not in MEDIA_STATES or type(row.second) is not int or row.second < 0:
            raise ValueError("Unknown media state or invalid second")
        if (not _text(row.operation) or type(row.complete_history) is not bool
                or not (row.action is None or _text(row.action))):
            raise ValueError("Invalid operation, action or history flag. Use None for no listed action")
        if (row.operation, row.second) in seen:
            raise ValueError("One operation lists the same second twice")
        seen.add((row.operation, row.second))
        eligible[row.operation] += 0
        if row.media != "verified":
            reasons[f"media_{row.media}"] += 1
        elif row.action is None:
            reasons["no_listed_action"] += 1
        else:
            reasons["eligible"] += 1
            eligible[row.operation] += 1
            support[row.action].add(row.operation)
            histories += bool(row.complete_history)
    return {
        "rows": len(rows),
        "status": dict(sorted(reasons.items())),
        "eligible_with_complete_history": histories,
        "operations": len(eligible),
        "operations_without_eligible_rows": sum(n == 0 for n in eligible.values()),
        "operations_by_action": {name: len(ops) for name, ops in sorted(support.items())},
    }


def _text(value: object) -> bool:
    return isinstance(value, str) and value == value.strip() and value.casefold() not in PLACEHOLDERS


def _date(value: object) -> bool:
    try:
        return isinstance(value, str) and datetime.date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _valid(name: str, value: object) -> bool:
    if name.endswith("_digest"):
        return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None
    if name == "frozen_on":
        return _date(value)
    if name == "history_steps":
        return type(value) is int and value > 0
    if name == "class_list":
        return (isinstance(value, (list, tuple)) and len(value) > 0 and all(map(_text, value))
                and len({v.casefold() for v in value}) == len(value))
    return _text(value)


def freeze_gaps(record: Mapping[str, object]) -> list[str]:
    """List what still prevents a request to run the external evaluation.

    A blank, placeholder or badly typed value counts as a gap, and so does an unknown
    field. An empty list means the form is complete. It is not an authorization. The
    ``requested_by`` field names who asks for the run, and approval is recorded elsewhere.
    """
    gaps = [name for name in FREEZE_FIELDS if not _valid(name, record.get(name))]
    if "checkpoint_selected_on" not in gaps and record["checkpoint_selected_on"] != "val":
        gaps.append("checkpoint_selected_on must be val")
    return gaps + ["unknown field"] * len(set(record) - set(FREEZE_FIELDS))


def causal_frame_range(
    *, clip_start: Fraction, fps: Fraction, frames: int, second: int, duration: Fraction
) -> range:
    """Return the clip frames shown inside ``[second + 1 - duration, second + 1)``.

    A published clip can run past the second that its label describes. Frames that start
    at or after the end of that second are future frames and are dropped. Frame ``i`` starts
    at ``clip_start + i / fps``. Use the frame rate of each file, because it differs between
    recordings. An empty range means that the clip has no frame for this window.
    """
    if any(type(v) not in (int, Fraction) for v in (clip_start, fps, duration)) or fps <= 0 or duration <= 0:
        raise ValueError("Times and frame rate must be exact. Use Fraction, for example Fraction(60000, 1001)")
    if any(type(v) is not int or v < 0 for v in (frames, second)):
        raise ValueError("Frame count and second must be non-negative integers")
    stop = math.ceil((second + 1 - clip_start) * fps)
    first = math.ceil((second + 1 - duration - clip_start) * fps)
    return range(min(max(first, 0), frames), min(max(stop, 0), frames))
