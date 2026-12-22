"""Coverage register and freeze check for the external CholeCANE set (M08).

Neither function reads media, predictions or label values beyond a class name.
Nothing here runs an evaluation.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

MEDIA_STATES = ("verified", "failed", "unchecked")
FREEZE_FIELDS = ("frozen_on", "model_digest", "checkpoint_selected_on", "threshold_digest", "transform_digest",
                 "class_list", "primary_metric", "history_steps", "abstention_rule", "exposure_record",
                 "coverage_digest", "approved_by")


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
        if (row.operation, row.second) in seen:
            raise ValueError("One operation lists the same second twice")
        seen.add((row.operation, row.second))
        eligible[row.operation] += 0
        if row.media != "verified":
            reasons[f"media_{row.media}"] += 1
        elif not row.action:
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


def freeze_gaps(record: Mapping[str, object]) -> list[str]:
    """List what still prevents a request to run the external evaluation.

    An empty list means the form is complete. It is not an authorization.
    """
    gaps = [name for name in FREEZE_FIELDS if record.get(name) in (None, "", [], ())]
    if record.get("checkpoint_selected_on") not in (None, "", "val"):
        gaps.append("checkpoint_selected_on must be val")
    return gaps
