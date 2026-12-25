"""Synthetic checks only. No real queue, phase file or supervision."""
import pytest

from surgcoach.research.queue_timing import Interval, compare_endpoints


def audit(rows, **changes):
    params = dict(proposed={(r.parent, r.segment) for r in rows},
                  deferred=set(), train_parents={"alpha", "beta"}, held_parents=set(),
                  first_clipping_frame={"alpha": 75, "beta": 101})
    return compare_endpoints(rows, **{**params, **changes})


def test_frame_exact_cut_against_enumeration():
    for start, end in [(0, 1), (1, 5), (3, 4)]:
        frames = range(start * 25, end * 25 + 1, 25)
        for cut in range(0, 153):
            result = audit([Interval("alpha", "a", start, end)],
                           first_clipping_frame={"alpha": cut})
            assert result["workbook_anchors"] == len(frames)
            assert result["capped_anchors"] == sum(t < cut for t in frames)
            assert result["removed_anchors"] == sum(t >= cut for t in frames)


def test_complete_coverage_before_filtering_and_unique_dispositions():
    rows = [Interval("alpha", "outer", 1, 9), Interval("alpha", "inner", 2, 3),
            Interval("alpha", "outside_queue", 9, 10), Interval("alpha", "touch", 10, 12),
            Interval("alpha", "reversed", 18, 15), Interval("beta", "held", 6, 1)]
    options = dict(proposed={(r.parent, r.segment) for r in rows if r.segment != "outside_queue"},
                   deferred={("alpha", "inner")}, held_parents={"beta"})
    result = audit(rows, **options)
    assert result == audit(rows[::-1], **options)
    assert result["deferred"] == result["held"] == result["invalid"] == 1
    assert result["overlap"] == 2
    assert result["compared"] == result["workbook_anchors"] == 0
    assert result["proposed"] == sum(result[k] for k in ("held", "invalid", "deferred", "overlap", "compared"))


def test_count_parents_and_segments_separately():
    result = audit([Interval("alpha", "a", 2, 3), Interval("alpha", "b", 4, 5),
                    Interval("beta", "a", 2, 4)])
    assert (result["compared"], result["parents"]) == (3, 2)
    assert (result["affected_segments"], result["affected_parents"]) == (2, 1)
    assert (result["workbook_anchors"], result["capped_anchors"]) == (7, 4)
    assert "alpha" not in str(result)


@pytest.mark.parametrize("changes", [
    {"train_parents": set()}, {"proposed": {("alpha", "missing")}},
    {"proposed": set()}, {"deferred": {("alpha", "missing")}},
    {"first_clipping_frame": {}}, {"first_clipping_frame": {"alpha": True}},
    {"first_clipping_frame": {"alpha": -1}},
])
def test_incomplete_or_unauthorized_inputs(changes):
    with pytest.raises(ValueError):
        audit([Interval("alpha", "a", 0, 1)], **changes)


def test_duplicate_keys_cannot_overwrite():
    with pytest.raises(ValueError):
        audit([Interval("alpha", "a", 0, 1), Interval("alpha", "a", 3, 4)])


def test_out_of_recording_end_cannot_dispute_neighbours():
    rows = [Interval("alpha", "typo", 1, 900), Interval("alpha", "a", 0, 1), Interval("alpha", "b", 2, 3)]
    options = dict(proposed={("alpha", "a"), ("alpha", "b")}, first_clipping_frame={"alpha": 1000})
    assert audit(rows, **options)["overlap"] == 2
    fixed = audit(rows, **options, recording_frames={"alpha": 1001})
    assert (fixed["overlap"], fixed["compared"]) == (0, 2)
    edge = dict(first_clipping_frame={"alpha": 75}, recording_frames={"alpha": 76})
    assert audit([Interval("alpha", "a", 1, 3)], **edge)["compared"] == 1
    assert audit([Interval("alpha", "a", 1, 4)], **edge)["invalid"] == 1
    for bad in ({}, {"alpha": 0}, {"alpha": 10.0}):
        with pytest.raises(ValueError):
            audit([Interval("alpha", "a", 0, 1)], recording_frames=bad)


def test_zero_length_row_is_invalid_as_in_the_ledger():
    from surgcoach.research.source_ledger import SourceRow, classify_rows
    rows = [Interval("alpha", "a", 0, 2), Interval("alpha", "empty", 1, 1)]
    result = audit(rows, proposed={("alpha", "a")}, first_clipping_frame={"alpha": 1000})
    assert (result["compared"], result["overlap"]) == (1, 0)
    ledger = classify_rows([SourceRow(r.parent, r.segment, r.start_second, r.end_second, False) for r in rows],
                           recording_frames={"alpha": 1000}, held_parents=set())
    assert ledger == {("alpha", "a"): "pending", ("alpha", "empty"): "invalid"}


def test_end_on_the_first_missing_frame_is_outside():
    options = dict(first_clipping_frame={"alpha": 74}, recording_frames={"alpha": 75})
    assert audit([Interval("alpha", "a", 1, 3)], **options)["invalid"] == 1


@pytest.mark.parametrize("cut", [100, 101, 5000])
def test_clipping_frame_must_exist_in_the_recording(cut):
    row = [Interval("alpha", "a", 0, 2)]
    with pytest.raises(ValueError, match="outside the recording"):
        audit(row, first_clipping_frame={"alpha": cut}, recording_frames={"alpha": 100})
    # The bad cut is reported even when the segment would be excluded for another reason.
    with pytest.raises(ValueError, match="outside the recording"):
        audit(row, deferred={("alpha", "a")}, first_clipping_frame={"alpha": cut}, recording_frames={"alpha": 100})
    assert audit(row, first_clipping_frame={"alpha": cut})["recording_bounds_checked"] == 0


def test_exact_cut_with_recording_bounds_against_enumeration():
    for total in (51, 76, 99):
        for cut in range(total):
            result = audit([Interval("alpha", "a", 0, 2)], first_clipping_frame={"alpha": cut},
                           recording_frames={"alpha": total})
            assert result["recording_bounds_checked"] == 1
            assert result["capped_anchors"] == sum(frame < cut for frame in (0, 25, 50))


def test_a_cut_without_a_recording_length_is_an_error():
    with pytest.raises(ValueError, match="recording length"):
        audit([Interval("alpha", "a", 0, 2)], first_clipping_frame={"alpha": 10, "beta": 10},
              recording_frames={"alpha": 100})
