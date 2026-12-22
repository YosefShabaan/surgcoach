"""Synthetic builds and rows only."""
import pytest

from surgcoach.data.build_check import (ApprovedInterval, BlockedInterval, compare_builds, read_rows,
                                        trace_supervision)

SPLITS = {"p1": "train", "p2": "val", "p3": "train"}
APPROVED = [ApprovedInterval("p1", "train", 100, 200, 2), ApprovedInterval("p2", "val", 100, 200, 1)]
BLOCKED = [BlockedInterval("p1", 300, 400)]


def row(parent="p1", frame=100, split="train", label=2, source="reviewed_segment"):
    return {"video_id": parent, "frame_idx": frame, "split": split, "label": label, "label_source": source}


def trace(*rows):
    return trace_supervision(rows, APPROVED, BLOCKED, held={"p3"}, splits=SPLITS)


@pytest.mark.parametrize("change,status", [
    ({}, "traced"), ({"frame": 199}, "traced"), ({"frame": 200}, "no_matching_decision"),
    ({"frame": 99}, "no_matching_decision"), ({"label": 1}, "no_matching_decision"),
    ({"split": "val"}, "wrong_split"), ({"parent": "p9"}, "wrong_split"), ({"parent": "p3"}, "held_operation"),
    ({"frame": 300}, "blocked_interval"), ({"frame": 300, "label": 0, "source": "background"}, "blocked_interval"),
    ({"frame": 400, "label": 0, "source": "background"}, "background"),
    ({"frame": 150, "label": 0, "source": "background"}, "background_problem"),
    ({"frame": 500, "label": 1, "source": "background"}, "background_problem"),
    ({"parent": "p2", "split": "val", "label": 1}, "traced")])
def test_each_row_has_one_status(change, status):
    assert trace(row(**change)) == {status: 1}


def test_repeated_rows_and_bad_values():
    assert trace(row(), row()) == {"repeated_row": 1, "traced": 1}
    for bad in (row(frame=1.0), row(label=True), row(source="zero_skipped")):
        with pytest.raises(ValueError):
            trace(bad)


def test_no_decisions_means_no_traced_rows():
    assert trace_supervision([row()], [], [], held=(), splits=SPLITS) == {"no_matching_decision": 1}


def build(root, **files):
    root.mkdir()
    for name, text in files.items():
        (root / name).write_text(text)
    return root


def test_builds_are_compared_by_bytes(tmp_path):
    a, b = build(tmp_path / "a", m="1", s="2"), build(tmp_path / "b", m="1", s="2")
    assert compare_builds(a, b) == {"files": 2, "identical": True, "changed": [], "only_first": [], "only_second": []}
    (b / "s").write_text("3")
    (b / "extra").write_text("")
    report = compare_builds(a, b)
    assert not report["identical"] and report["changed"] == ["s"] and report["only_second"] == ["extra"]


def test_unsafe_build_comparisons_fail(tmp_path):
    a, empty = build(tmp_path / "a", m="1"), build(tmp_path / "empty")
    inner = build(a / "inner", m="1")
    for pair in ((a, a), (a, inner), (a, empty), (a, tmp_path / "missing")):
        with pytest.raises(ValueError):
            compare_builds(*pair)
    linked = build(tmp_path / "linked", m="1")
    (linked / "link").symlink_to(a / "m")
    with pytest.raises(ValueError, match="links"):
        compare_builds(linked, tmp_path / "a")


def test_manifest_reader(tmp_path):
    path = tmp_path / "m.csv"
    path.write_text("video_id,frame_idx,split,label,label_source,extra\np1,100,train,2,reviewed_segment,x\n")
    assert trace(*read_rows(path)) == {"traced": 1}
