"""Synthetic checks only. No real queue, phase file or supervision."""
import pytest

from surgcoach.data.queue_timing import Interval, compare_endpoints


def audit(rows, **changes):
    params = dict(proposed={(r.parent, r.segment) for r in rows},
                  deferred=set(), train_parents={"alpha", "beta"}, held_parents=set(),
                  first_clipping_frame={"alpha": 75, "beta": 101})
    return compare_endpoints(rows, **{**params, **changes})


def test_frame_exact_cut_against_enumeration():
    for start, end in [(0, 0), (1, 5), (3, 3)]:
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
