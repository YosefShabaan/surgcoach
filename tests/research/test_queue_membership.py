"""Synthetic checks only. No real queue, grade or phase file."""
import inspect
import json
from pathlib import Path
import random

import pytest

from surgcoach.research.queue_membership import (
    PUBLISHED_COUNTS,
    PUBLISHED_TIMING,
    compare_counts,
    parent_split,
    reconcile_queue,
)
from surgcoach.research.queue_timing import Interval, compare_endpoints

FROZEN = {"train": ["alpha", "beta"], "val": ["gamma"], "test": ["delta"]}
CANDIDATES = [("alpha", "1"), ("alpha", "2"), ("beta", "1"), ("beta", "2"),
              ("gamma", "1"), ("gamma", "2"), ("delta", "1")]
BASE = dict(candidates=CANDIDATES, historical=[("alpha", "1"), ("alpha", "2"), ("beta", "1"),
                                               ("gamma", "1"), ("delta", "1")],
            deferred=[("alpha", "2")], frozen_split=FROZEN)


def test_every_key_is_accounted_for():
    audit = reconcile_queue(**BASE)
    assert audit.first_queue == {("alpha", "1"), ("beta", "1")}
    assert audit.counts == {
        "candidates": 7, "candidate_parents": 4, "candidates_train": 4, "historical": 5,
        "historical_train": 3, "historical_val_excluded": 1, "historical_test_excluded": 1,
        "deferred": 1, "first_queue": 2, "first_queue_parents": 2, "train_needing_exposure_audit": 1,
    }


def test_order_does_not_matter_and_report_has_no_keys():
    expected = reconcile_queue(**BASE)
    for seed in range(5):
        mixed = {k: random.Random(seed).sample(v, len(v)) if isinstance(v, list) else v for k, v in BASE.items()}
        assert reconcile_queue(**mixed) == expected
    assert not any(name in str(expected.counts) for name in ("alpha", "gamma", "delta"))


def test_moving_a_parent_out_of_training_removes_its_segments():
    moved = {"train": ["alpha"], "val": ["gamma", "beta"], "test": ["delta"]}
    audit = reconcile_queue(**{**BASE, "frozen_split": moved})
    assert audit.first_queue == {("alpha", "1")}
    assert audit.counts["historical_val_excluded"] == 2


def test_no_grade_can_be_passed():
    assert set(inspect.signature(reconcile_queue).parameters) == {
        "candidates", "historical", "deferred", "frozen_split"}
    with pytest.raises(ValueError):
        reconcile_queue(**{**BASE, "candidates": [("alpha", "1", 2)]})


@pytest.mark.parametrize("change", [
    {"candidates": CANDIDATES + [("unknown", "1")]},
    {"candidates": CANDIDATES + [("alpha", "1")]},
    {"candidates": [("alpha", " 1")]},
    {"candidates": [["alpha", "1"]]},
    {"historical": [("alpha", "missing")]},
    {"historical": [("alpha", "1")] * 2, "deferred": []},
    {"deferred": [("gamma", "1")]},
    {"deferred": [("beta", "2")]},
    {"deferred": [("alpha", "2")] * 2},
    {"frozen_split": {**FROZEN, "val": ["gamma", "alpha"]}},
    {"frozen_split": {**FROZEN, "train": ["alpha", "alpha", "beta"]}},
    {"frozen_split": {**FROZEN, "train": "alpha"}},
    {"frozen_split": {"train": ["alpha", "beta"], "val": ["gamma", "delta"]}},
])
def test_inconsistent_inputs_are_errors(change):
    with pytest.raises(ValueError):
        reconcile_queue(**{**BASE, **change})


def test_published_counts_are_internally_consistent():
    c = PUBLISHED_COUNTS
    assert c["historical"] == c["historical_train"] + c["historical_val_excluded"] + c["historical_test_excluded"]
    assert c["first_queue"] == c["historical_train"] - c["deferred"]
    assert c["train_needing_exposure_audit"] == c["candidates_train"] - c["historical_train"]
    t = PUBLISHED_TIMING
    assert t["removed_anchors"] == t["workbook_anchors"] - t["capped_anchors"]
    assert (t["compared"], t["parents"]) == (c["first_queue"], c["first_queue_parents"])


def test_differences_are_reported_not_hidden():
    observed = {**PUBLISHED_COUNTS, "candidates": 278}
    assert compare_counts(observed, PUBLISHED_COUNTS) == {"candidates": (278, 282)}
    assert compare_counts({}, {"first_queue": 69}) == {"first_queue": (None, 69)}
    assert compare_counts(PUBLISHED_COUNTS, PUBLISHED_COUNTS) == {}


def synthetic_queue_of_published_size():
    """Build synthetic keys that match the published sizes under the real frozen split."""
    path = Path(__file__).resolve().parents[2] / "manifests" / "v1.0" / "splits_v1.json"
    frozen = json.loads(path.read_text(encoding="utf-8"))
    train, val, test = (frozen[name] for name in ("train", "val", "test"))

    def spread(parents, total, start=0):
        return [(parents[i % len(parents)], f"synthetic{start + i}") for i in range(total)]

    first = spread(train[:20], 69)
    deferred = spread(train[20:25], 14, 100)
    other = spread(train[:43], 96, 200)
    past_val, more_val = spread(val[:9], 9, 300), spread(val[:10], 23, 400)
    past_test, more_test = spread(test[:14], 54, 500), spread(test[:14], 17, 600)
    return dict(candidates=first + deferred + other + past_val + more_val + past_test + more_test,
                historical=first + deferred + past_val + past_test, deferred=deferred, frozen_split=frozen)


def test_published_sizes_pass_through_membership_and_timing():
    """An arithmetic control. It proves the code can reproduce the totals, not that the real queue does."""
    inputs = synthetic_queue_of_published_size()
    audit = reconcile_queue(**inputs)
    assert compare_counts(audit.counts, PUBLISHED_COUNTS) == {}

    keys = sorted(audit.first_queue)
    lengths = [40] * 41 + [39] * 28
    assert sum(lengths) == PUBLISHED_TIMING["workbook_anchors"]
    clock, rows, last = {}, [], {}
    for (parent, segment), length in zip(keys, lengths):
        start = clock.get(parent, 0)
        rows.append(Interval(parent, segment, start, start + length - 1))
        clock[parent] = start + length + 1
        last[parent] = rows[-1]
    # Cut the final segment of twelve parents: ten lose six anchors and two lose seven.
    cuts = {parent: (row.end_second + 1) * 25 for parent, row in last.items()}
    for parent, lost in zip(sorted(last)[:12], [6] * 10 + [7] * 2):
        cuts[parent] -= lost * 25
    timing = compare_endpoints(rows, proposed=set(keys), deferred=set(),
                               train_parents=set(parent_split(inputs["frozen_split"])) & set(last),
                               held_parents=set(), first_clipping_frame=cuts)
    assert compare_counts(timing, PUBLISHED_TIMING) == {}


def test_printing_the_audit_does_not_list_keys():
    assert "alpha" not in repr(reconcile_queue(**BASE))


def test_specific_errors_protect_the_accounting():
    with pytest.raises(ValueError, match="missing from the candidates"):
        reconcile_queue(**{**BASE, "historical": BASE["historical"] + [("beta", "9")]})
    with pytest.raises(ValueError, match="list of parents"):
        parent_split({"train": "alpha", "val": [], "test": []})
    with pytest.raises(ValueError, match="Invalid parent"):
        parent_split({"train": ["alpha", " beta"], "val": [], "test": []})
