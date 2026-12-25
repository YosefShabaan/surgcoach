"""Synthetic rows only."""
from fractions import Fraction

import pytest

from surgcoach.research.external_coverage import (FREEZE_FIELDS, ExternalRow, causal_frame_range, coverage,
                                              freeze_gaps)


def row(op="x1", second=0, media="verified", action="Clipping", history=True, **kw):
    return ExternalRow(op, second, media, action, history, **kw)


def test_every_row_has_one_status_and_empty_operations_stay_visible():
    report = coverage([row(), row(second=1, history=False), row("x2", media="unchecked"),
                       row("x3", media="failed", action=None), row("x3", 1, action=None), row("x4", action="Cutting")])
    assert report["status"] == {"eligible": 3, "media_failed": 1, "media_unchecked": 1, "no_listed_action": 1}
    assert sum(report["status"].values()) == report["rows"] == 6
    assert (report["operations"], report["operations_without_eligible_rows"]) == (4, 2)
    assert report["eligible_with_complete_history"] == 2
    assert report["operations_by_action"] == {"Clipping": 1, "Cutting": 1}
    assert "x1" not in str(report) and "x1" not in repr(row())


@pytest.mark.parametrize("rows", [
    [row(split="train")], [row(split="val")], [row(media="ok")], [row(second=-1)], [row(second=True)],
    [row(), row(action="Cutting")], [row(op=" ")], [row(action=" ")], [row(action="")], [row(history=1)]])
def test_invalid_input_is_rejected(rows):
    with pytest.raises(ValueError):
        coverage(rows)


FORM = {
    "frozen_on": "2026-12-23", "model_digest": "a" * 64, "checkpoint_selected_on": "val", "threshold_digest": "b" * 64,
    "transform_digest": "c" * 64, "class_list": ["Clipping", "Cutting"], "primary_metric": "macro F1",
    "history_steps": 3, "abstention_rule": "count as wrong", "exposure_record": "synthetic record",
    "coverage_digest": "d" * 64, "requested_by": "role AI3"}


def test_complete_form_and_every_missing_field():
    assert tuple(FORM) == FREEZE_FIELDS and freeze_gaps(FORM) == []
    assert freeze_gaps({}) == list(FREEZE_FIELDS)
    for name in FREEZE_FIELDS:
        assert freeze_gaps({k: v for k, v in FORM.items() if k != name}) == [name]


@pytest.mark.parametrize("name", FREEZE_FIELDS)
@pytest.mark.parametrize("value", [None, "", " ", "\t\n", "\u00a0", "TBD", "unknown", " padded", [], (), {}, 0, True, float("nan")])
def test_empty_placeholder_or_mistyped_values_are_gaps(name, value):
    assert freeze_gaps(FORM | {name: value}) == [name]


@pytest.mark.parametrize("change", [
    {"frozen_on": "2026-02-30"}, {"frozen_on": "20261223"}, {"model_digest": "a" * 63}, {"model_digest": "A" * 64},
    {"history_steps": -1}, {"history_steps": 3.0}, {"class_list": ["Clipping", " "]},
    {"class_list": ["Clipping", "clipping"]}, {"class_list": "Clipping"}])
def test_malformed_values_are_gaps(change):
    assert freeze_gaps(FORM | change) == list(change)


def test_selection_split_and_unknown_fields():
    for split in ("ood_test", "test", "train"):
        assert freeze_gaps(FORM | {"checkpoint_selected_on": split}) == ["checkpoint_selected_on must be val"]
    assert freeze_gaps(FORM | {"approved_by": "someone"}) == ["unknown field"]


@pytest.mark.parametrize("fps, frames", [(Fraction(60000, 1001), 180), (Fraction(60000, 1001), 179), (Fraction(125), 375),
                                         (Fraction(25), 75)])
def test_no_frame_after_the_labelled_second_is_kept(fps, frames):
    # The clip covers [9, 12) and its label describes second 10, so [11, 12) is the future.
    times = [9 + Fraction(i) / fps for i in range(frames)]
    kept = causal_frame_range(clip_start=Fraction(9), fps=fps, frames=frames, second=10, duration=Fraction(2))
    assert list(kept) == [i for i, t in enumerate(times) if t < 11]
    assert abs(len(kept) - 2 * fps) <= 1
    last = causal_frame_range(clip_start=Fraction(9), fps=fps, frames=frames, second=10, duration=Fraction(1))
    assert list(last) == [i for i, t in enumerate(times) if 10 <= t < 11]


def test_frame_range_at_the_clip_edges():
    base = dict(clip_start=Fraction(9), fps=Fraction(25), frames=75)
    assert len(causal_frame_range(**base, second=8, duration=Fraction(1))) == 0
    assert len(causal_frame_range(**base, second=30, duration=Fraction(1))) == 0
    # A clip cut at the start of a recording has less history. Nothing is repeated to fill it.
    assert causal_frame_range(clip_start=0, fps=25, frames=50, second=0, duration=2) == range(0, 25)


@pytest.mark.parametrize("change", [{"fps": 59.94}, {"fps": 0}, {"clip_start": 9.0}, {"frames": -1}, {"second": True},
                                    {"duration": Fraction(0)}])
def test_frame_range_needs_exact_input(change):
    with pytest.raises(ValueError):
        causal_frame_range(**{**dict(clip_start=9, fps=25, frames=75, second=10, duration=1), **change})
