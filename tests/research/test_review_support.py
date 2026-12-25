"""Synthetic segments and reviews only."""
import random
from dataclasses import replace

import pytest

from surgcoach.research.review_support import (Candidate, agreement, blinded_forms, class_support, interval_iou,
                                           select_pilot)


def seg(name, parent, grade, dispute=False, split="train"):
    return Candidate(name, parent, split, 100, 600, grade, dispute)


# Grade 0 exists in three operations, and two of them also hold other grades.
POOL = [seg(f"s{i}", f"op{i % 10}", (0 if i % 10 < 3 and i < 10 else 1 + i % 2), i % 4 == 0) for i in range(40)]


def test_pilot_meets_every_rule_and_ignores_input_order():
    pilot = select_pilot(POOL, seed=7)
    assert len(pilot) == len({c.parent for c in pilot}) == 6
    assert sorted(c.grade for c in pilot) == [0, 0, 1, 1, 2, 2]
    assert sum(c.boundary_dispute for c in pilot) == 2
    assert select_pilot(random.Random(1).sample(POOL, len(POOL)), seed=7) == pilot


def test_pilot_refuses_other_splits_and_impossible_rules():
    with pytest.raises(ValueError, match="training"):
        select_pilot(POOL + [seg("v", "opv", 1, split="val")], seed=1)
    with pytest.raises(ValueError, match="No selection"):
        select_pilot([c for c in POOL if c.grade], seed=1, trials=20)
    with pytest.raises(ValueError, match="unique"):
        select_pilot(POOL + POOL[:1], seed=1)


def test_forms_hide_grade_parent_and_dispute():
    pilot = select_pilot(POOL, seed=7)
    forms, linkage = blinded_forms(pilot)
    assert set(forms[0]) == {"form_id", "start_frame", "stop_frame", "visibility", "reviewed_start",
                             "reviewed_stop", "minutes"}
    assert not any(c.segment_id in str(forms) or c.parent in str(forms) for c in pilot)
    assert list(linkage.values()) == [c.segment_id for c in pilot]
    assert "grade" not in repr(pilot[0]) and pilot[0].parent not in repr(pilot[0])


def test_half_open_overlap():
    assert interval_iou((0, 100), (0, 100)) == 1
    assert interval_iou((0, 100), (100, 200)) == 0
    assert interval_iou((0, 100), (50, 150)) == pytest.approx(1 / 3)
    with pytest.raises(ValueError):
        interval_iou((5, 5), (0, 1))


def review(form, visibility="assessable", start=0, stop=100):
    return {"form_id": form, "visibility": visibility, "reviewed_start": start, "reviewed_stop": stop}


def test_agreement_times_only_jointly_assessable_forms():
    pairs = [(review("a"), review("a", stop=50)), (review("b"), review("b", "unknown", None, None)),
             (review("c"), review("c"))]
    assert agreement(pairs) == {"forms": 3, "same_visibility": 2, "timed_forms": 2, "median_iou": 0.75,
                                "lowest_iou": 0.5, "largest_start_gap_frames": 0, "largest_stop_gap_frames": 50}
    with pytest.raises(ValueError, match="different forms"):
        agreement([(review("a"), review("b"))])
    with pytest.raises(ValueError, match="own form"):
        agreement([(review("a"), review("a"))] * 6)
    for start, stop in ((None, 100), (5, 5), (-1, 5), (0, 5.0)):
        with pytest.raises(ValueError, match="integer"):
            agreement([(review("a"), review("a", start=start, stop=stop))])
    with pytest.raises(ValueError, match="Visibility"):
        agreement([(review("a", None), review("a"))])


def test_support_counts_operations_and_worst_removal():
    items = [seg("a", "p1", 0), seg("b", "p1", 0), seg("c", "p2", 0), seg("d", "p1", 1), seg("e", "p3", 1),
             seg("f", "p4", 2), seg("g", "p5", 2)]
    report = class_support(items, minimum_parents=2)
    assert report["grades"][0] == {"segments": 3, "operations": 2, "fewest_segments_after_removing_one_operation": 1,
                                   "largest_share_of_one_operation": 0.667}
    assert report["distinct_operations"] == 5 and report["three_class_supported"]
    after = class_support(items, minimum_parents=2, accepted={"a", "b", "d", "e", "f", "g"})
    assert after["grades"][0]["operations"] == 1 and not after["three_class_supported"]
    assert not class_support(items[3:], minimum_parents=2)["three_class_supported"]


def test_sealed_grades_and_loose_types_are_refused():
    for change in ({"split": "test"}, {"split": "ood_test"}, {"grade": True}, {"grade": -1}, {"start_frame": -1}):
        with pytest.raises(ValueError):
            replace(seg("a", "p1", 1), **change)


def test_support_rejects_mixed_splits_and_unknown_ids():
    items = [seg("a", "p1", 0), seg("b", "p2", 1)]
    for call in (lambda: class_support(items, minimum_parents=1),
                 lambda: class_support(items, minimum_parents=2, accepted={"z"}),
                 lambda: class_support([items[0], replace(items[1], split="val")], minimum_parents=2)):
        with pytest.raises(ValueError):
            call()
