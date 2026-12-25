"""Synthetic builds and rows only."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from surgcoach.research.build_check import (ApprovedInterval, AuthorizedBackground, BlockedInterval, approved_intervals,
                                        compare_builds, read_rows, trace_supervision)

SPLITS = {"p1": "train", "p2": "val", "p3": "train", "p4": "test"}
APPROVED = [ApprovedInterval("p1", "train", 100, 200, 2), ApprovedInterval("p2", "val", 100, 200, 1)]
BLOCKED = [BlockedInterval("p1", 300, 400)]
BACKGROUND = [AuthorizedBackground("p1", "train", 390, 600, "synthetic policy")]


def row(parent="p1", frame=100, split="train", label=2, source="reviewed_segment"):
    return {"video_id": parent, "frame_idx": frame, "split": split, "label": label, "label_source": source}


def trace(*rows, approved=APPROVED, blocked=BLOCKED, held=("p3",), background=BACKGROUND):
    return trace_supervision(rows, approved, blocked, held=held, splits=SPLITS, background=background)


@pytest.mark.parametrize("change,status", [
    ({}, "traced"), ({"frame": 199}, "traced"), ({"frame": 200}, "no_matching_decision"),
    ({"frame": 99}, "no_matching_decision"), ({"label": 1}, "no_matching_decision"),
    ({"split": "val"}, "wrong_split"), ({"parent": "p9"}, "wrong_split"), ({"parent": "p3"}, "held_operation"),
    ({"frame": 300}, "blocked_interval"), ({"frame": 300, "label": 0, "source": "background"}, "blocked_interval"),
    ({"frame": 400, "label": 0, "source": "background"}, "background"),
    ({"frame": 150, "label": 0, "source": "background"}, "background_problem"),
    ({"frame": 500, "label": 1, "source": "background"}, "background_problem"),
    ({"frame": 600, "label": 0, "source": "background"}, "background_not_authorized"),
    ({"parent": "p4", "split": "test"}, "sealed_split"),
    ({"parent": "p4", "split": "test", "label": 0, "source": "background"}, "sealed_split"),
    ({"parent": "p2", "split": "val", "label": 1}, "traced")])
def test_each_row_has_one_status(change, status):
    assert trace(row(**change)) == {status: 1}


def test_repeated_rows_and_bad_values():
    assert trace(row(), row()) == {"repeated_row": 1, "traced": 1}
    for bad in (row(frame=1.0), row(label=True), row(source="zero_skipped"), row(frame=-1), row(label=-1), row(label=3)):
        with pytest.raises(ValueError):
            trace(bad)


def test_no_approval_means_no_authorized_supervision():
    rows = [row(p, f, s, g, source) for p, s in SPLITS.items() for f in (0, 150, 500) for g, source in
            ((0, "background"), (0, "reviewed_segment"), (1, "reviewed_segment"), (2, "reviewed_segment"))]
    for item in rows:
        assert not {"traced", "background"} & set(trace(item, approved=[], background=[], blocked=[], held=()))


OK, BLOCK = APPROVED[0], BLOCKED[0]


@pytest.mark.parametrize("change", [
    {"approved": [replace(OK, grade=g)]} for g in (-1, 3, True, 1.0, None)] + [
    {"approved": [replace(OK, start_frame=a, stop_frame=b)]} for a, b in ((-1, 5), (5, 5), (9, 5), (0, 5.0), (True, 5))] + [
    {"approved": [replace(OK, parent="p4", split="test")]}, {"approved": [replace(OK, split="val")]},
    {"approved": [replace(OK, parent="p9")]}, {"approved": [replace(OK, parent="p3")]},
    {"approved": [OK, replace(OK, start_frame=199, stop_frame=250)]}, {"approved": [OK, OK]},
    {"approved": [OK], "blocked": [replace(BLOCK, start_frame=199)]}, {"blocked": [replace(BLOCK, stop_frame=300)]},
    {"blocked": [replace(BLOCK, parent="P1")]}, {"held": ("P3",)}, {"held": "p3"},
    {"background": [replace(BACKGROUND[0], policy_reference=" ")]},
    {"background": [replace(BACKGROUND[0], parent="p4", split="test")]},
    {"background": [replace(BACKGROUND[0], start_frame=199)]}])
def test_contradictory_or_malformed_authorization_is_an_error(change):
    with pytest.raises(ValueError):
        trace(row(), **change)


def test_touching_intervals_are_valid():
    assert trace(row(), approved=[OK, replace(OK, start_frame=200, stop_frame=300, grade=1)]) == {"traced": 1}


def test_eligible_segments_keep_their_split_and_use():
    def segment(split="train", use="training"):
        return SimpleNamespace(parent_id="p1", split=split, start_frame=100, stop_frame=200, grade=2, intended_use=use)

    assert trace(row(), approved=approved_intervals([segment()])) == {"traced": 1}
    for bad in (segment(use="validation"), segment("val"), segment("test", None), segment("test", "training")):
        with pytest.raises(ValueError):
            approved_intervals([bad])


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
