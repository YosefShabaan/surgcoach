"""Synthetic rejection matrix and positive controls for the R11 review contract."""
from __future__ import annotations

import copy
from dataclasses import replace
import datetime
import hashlib
import json
from pathlib import Path
import pickle

import pytest

from surgcoach.research.review_contract import (
    DECISION_FIELDS,
    FILE_FIELDS,
    FRAME_UNIT,
    SCHEMA_VERSION,
    Protocol,
    ReviewContractError,
    ReviewPolicy,
    Segment,
    evaluate_review,
    ledger_digest,
    load_decision_file,
    parse_split,
)

SOURCE = "a" * 64
SPLIT_FILE = json.dumps({"train": ["op_train"], "val": ["op_val"], "test": ["op_test"]}).encode()
SPLIT = hashlib.sha256(SPLIT_FILE).hexdigest()
LEDGER = (
    Segment("seg_train", "op_train", "train", 100, 200, 1000, 1),
    Segment("seg_other", "op_train", "train", 300, 400, 1000, 0),
    Segment("seg_val", "op_val", "val", 100, 200, 1000, 2),
    Segment("seg_test", "op_test", "test", 100, 200, 1000, 2),
)
POLICY = ReviewPolicy(
    source_sha256=SOURCE, split_sha256=SPLIT, ledger_sha256=ledger_digest(LEDGER), fps=25,
    reviewers=frozenset({"R1"}), protocols={"p1": Protocol(datetime.date(2026, 1, 1))}, boundary_rules=frozenset({"b1"}),
    authorized_uses=frozenset({"training"}), held_parents=frozenset(), as_of=datetime.date(2026, 6, 1),
)
DECISION = {
    "segment_id": "seg_train", "parent_id": "op_train", "split": "train",
    "start_frame": 100, "stop_frame": 180, "boundary_rule": "b1",
    "visibility": "assessable", "disposition": "accept", "reviewer": "R1",
    "decided_on": "2026-02-01", "protocol_version": "p1", "intended_use": "training",
}


def document(*decisions, **changes):
    return {"schema_version": SCHEMA_VERSION, "source_sha256": SOURCE, "split_sha256": SPLIT,
            "ledger_sha256": POLICY.ledger_sha256, "frame_unit": FRAME_UNIT, "fps": 25,
            "decisions": [copy.deepcopy(d) for d in decisions], **changes}


def run(doc, ledger=LEDGER, policy=POLICY, split_file=SPLIT_FILE):
    return evaluate_review(ledger, split_file, policy, doc)


def with_ledger(ledger, *decisions):
    """Pin a changed ledger everywhere, so that only the rule under test can fail."""
    digest = ledger_digest(ledger)
    return {"doc": document(*decisions, ledger_sha256=digest), "ledger": ledger,
            "policy": replace(POLICY, ledger_sha256=digest)}


def reasons(doc, **kwargs):
    with pytest.raises(ReviewContractError) as caught:
        run(doc, **kwargs)
    return caught.value.reasons


# Positive controls

def test_no_decision_file_means_no_supervision():
    result = run(None)
    assert result.eligible == ()
    assert result.counts == {"segments": 4, "decisions": 0, "eligible": 0}


def test_valid_decision_enables_only_its_segment():
    result = run(document(DECISION))
    assert [s.segment_id for s in result.eligible] == ["seg_train"]
    only = result.eligible[0]
    assert (only.start_frame, only.stop_frame, only.grade, only.intended_use) == (100, 180, 1, "training")


def test_validation_needs_its_own_authorization():
    entry = {**DECISION, "segment_id": "seg_val", "parent_id": "op_val", "split": "val",
             "intended_use": "validation"}
    assert reasons(document(entry)) == {"use_not_authorized": 1}
    allowed = replace(POLICY, authorized_uses=frozenset({"validation"}))
    assert [s.split for s in run(document(entry), policy=allowed).eligible] == ["val"]
    assert reasons(document(DECISION), policy=allowed) == {"use_not_authorized": 1}


@pytest.mark.parametrize("disposition", ["reject", "defer"])
@pytest.mark.parametrize("visibility", ["assessable", "not_assessable", "unknown"])
def test_valid_negative_decisions_enable_nothing(disposition, visibility):
    result = run(document({**DECISION, "disposition": disposition, "visibility": visibility}))
    assert result.eligible == () and result.counts[disposition] == 1


def test_result_does_not_depend_on_order():
    other = {**DECISION, "segment_id": "seg_other", "start_frame": 300, "stop_frame": 400}
    assert run(document(DECISION, other)) == run(document(other, DECISION))


# Rejection matrix. Each case changes one thing in the valid control.

@pytest.mark.parametrize("change, code", [
    ({"segment_id": "missing"}, "unknown_segment"),
    ({"parent_id": "op_val"}, "parent_mismatch"),
    ({"split": "val"}, "split_mismatch"),
    ({"reviewer": "someone"}, "untrusted_reviewer"),
    ({"boundary_rule": "unresolved"}, "boundary_rule"),
    ({"visibility": "unknown"}, "visibility_not_confirmed"),
    ({"visibility": "not_assessable"}, "visibility_not_confirmed"),
    ({"visibility": "yes"}, "visibility_value"),
    ({"disposition": "approved"}, "disposition_value"),
    ({"protocol_version": "p0"}, "protocol_version"),
    ({"decided_on": "2025-12-31"}, "protocol_not_in_force"),
    ({"decided_on": "2026-06-02"}, "decision_date"),
    ({"decided_on": "2026-02-30"}, "decision_date"),
    ({"decided_on": "20260201"}, "decision_date"),
    ({"decided_on": "٢٠٢٦-٠٢-٠١"}, "decision_date"),
    ({"intended_use": "validation"}, "use_split_mismatch"),
    ({"start_frame": 99}, "reviewed_bounds"),
    ({"stop_frame": 201}, "reviewed_bounds"),
    ({"start_frame": 180, "stop_frame": 180}, "reviewed_bounds"),
    ({"start_frame": 180, "stop_frame": 100}, "reviewed_bounds"),
    ({"start_frame": -1}, "reviewed_bounds"),
    ({"start_frame": 100.0}, "decision_types"),
    ({"start_frame": True}, "decision_types"),
    ({"start_frame": "100"}, "decision_types"),
    ({"stop_frame": 180.0}, "decision_types"),
    ({"stop_frame": True}, "decision_types"),
    ({"reviewer": ""}, "decision_types"),
    ({"reviewer": " R1"}, "decision_types"),
    ({"disposition": True}, "decision_types"),
    ({"segment_id": ["seg_train"]}, "decision_types"),
])
def test_one_bad_field_rejects_the_file(change, code):
    assert code in reasons(document({**DECISION, **change}))


@pytest.mark.parametrize("name", sorted(DECISION_FIELDS))
def test_every_field_is_required(name):
    assert reasons(document({k: v for k, v in DECISION.items() if k != name})) == {"decision_fields": 1}


def test_id_with_a_boolean_is_not_a_decision():
    assert reasons(document({"segment_id": "seg_train", "approved": True})) == {"decision_fields": 1}
    assert reasons(document({**DECISION, "approved": True})) == {"decision_fields": 1}


@pytest.mark.parametrize("second", ["accept", "reject"])
def test_repeated_segment_is_rejected_in_either_order(second):
    other = {**DECISION, "disposition": second}
    assert reasons(document(DECISION, other)) == {"repeated_segment": 1}
    assert reasons(document(other, DECISION)) == {"repeated_segment": 1}


@pytest.mark.parametrize("change, code", [
    ({"source_sha256": "c" * 64}, "stale_source"),
    ({"split_sha256": "c" * 64}, "stale_split"),
    ({"ledger_sha256": "c" * 64}, "stale_ledger"),
    ({"frame_unit": "seconds"}, "frame_unit"),
    ({"fps": 1}, "frame_unit"),
    ({"fps": 25.0}, "frame_unit"),
    ({"schema_version": "segment-review/0"}, "schema_version"),
])
def test_stale_file_is_rejected(change, code):
    assert reasons(document(DECISION, **change)) == {code: 1}
    assert reasons(document(**change)) == {code: 1}


@pytest.mark.parametrize("exclusion", ["skipped", "overlap", "provisional", "invalid_clock"])
def test_hard_exclusion_survives_a_valid_looking_decision(exclusion):
    ledger = (replace(LEDGER[0], exclusions=(exclusion,)),) + LEDGER[1:]
    assert reasons(**with_ledger(ledger, DECISION)) == {"hard_exclusion": 1}
    assert run(**with_ledger(ledger, {**DECISION, "disposition": "reject"})).eligible == ()


def held_inputs(ledger, *decisions, held=("op_train",)):
    inputs = with_ledger(ledger, *decisions)
    return {**inputs, "policy": replace(inputs["policy"], held_parents=frozenset(held))}


HELD = tuple(replace(row, exclusions=("held",)) if row.parent_id == "op_train" else row for row in LEDGER)


def test_hold_covers_every_segment_of_the_operation():
    for entry in (DECISION, {**DECISION, "segment_id": "seg_other", "start_frame": 300, "stop_frame": 400}):
        assert reasons(**held_inputs(HELD, entry)) == {"hard_exclusion": 1}
        assert run(**held_inputs(HELD, {**entry, "disposition": "reject"})).eligible == ()


@pytest.mark.parametrize("marked", [0, 1])
@pytest.mark.parametrize("held", [(), ("op_train",)])
def test_partly_marked_hold_rejects_the_ledger(marked, held):
    ledger = tuple(replace(row, exclusions=("held",)) if i == marked else row for i, row in enumerate(LEDGER))
    assert reasons(**held_inputs(ledger, DECISION, held=held)) == {"ledger_hold": 1}
    with pytest.raises(ReviewContractError):
        run(None, ledger=ledger, policy=held_inputs(ledger, held=held)["policy"])


def test_hold_missing_from_the_whole_ledger_is_found():
    assert reasons(**held_inputs(LEDGER, DECISION)) == {"ledger_hold": 2}
    assert reasons(**held_inputs(LEDGER, DECISION, held=("Op_train",))) == {"policy_hold": 1}


def test_segment_exclusion_stays_separate_from_a_hold():
    other = {**DECISION, "segment_id": "seg_other", "start_frame": 300, "stop_frame": 400}
    ledger = (replace(LEDGER[0], exclusions=("skipped",)),) + LEDGER[1:]
    assert [s.segment_id for s in run(**with_ledger(ledger, other)).eligible] == ["seg_other"]
    both = (replace(HELD[0], exclusions=("overlap", "held")),) + HELD[1:]
    assert reasons(**held_inputs(both, DECISION)) == {"hard_exclusion": 1}


def test_reversed_bounds_reject_the_file_for_any_disposition():
    for disposition in ("reject", "defer"):
        bad = {**DECISION, "segment_id": "seg_other", "disposition": disposition,
               "start_frame": 400, "stop_frame": 300}
        assert reasons(document(DECISION, bad)) == {"reviewed_bounds": 1}
    ledger = (replace(LEDGER[0], start_frame=200, stop_frame=100, exclusions=("invalid_clock",)),) + LEDGER[1:]
    bad = {**DECISION, "disposition": "reject", "start_frame": 180, "stop_frame": 100}
    assert reasons(**with_ledger(ledger, bad)) == {"reviewed_bounds": 1}


def test_relabelled_test_parent_is_rejected():
    ledger = LEDGER[:3] + (replace(LEDGER[3], split="train"),)
    entry = {**DECISION, "segment_id": "seg_test", "parent_id": "op_test"}
    forged = SPLIT_FILE.replace(b'["op_train"]', b'["op_train", "op_test"]').replace(b'"test": ["op_test"]', b'"test": []')
    assert reasons(document(entry), ledger=ledger, split_file=forged) == {"split_digest": 1}
    assert reasons(**with_ledger(ledger, entry)) == {"ledger_split": 1}


def test_changed_ledger_value_is_rejected():
    ledger = (replace(LEDGER[0], grade=2),) + LEDGER[1:]
    assert reasons(document(DECISION), ledger=ledger) == {"ledger_digest": 1}
    assert run(document(DECISION), ledger=LEDGER[::-1]) == run(document(DECISION))


def test_unflagged_overlap_is_rejected():
    extra = Segment("seg_overlap", "op_train", "train", 199, 250, 1000, 2)
    assert reasons(**with_ledger(LEDGER + (extra,), DECISION)) == {"ledger_overlap": 2}
    flagged = replace(extra, exclusions=("skipped",))
    assert reasons(**with_ledger(LEDGER + (flagged,), DECISION)) == {"ledger_overlap": 1}
    touching = replace(extra, start_frame=200)
    assert len(run(**with_ledger(LEDGER + (touching,), DECISION)).eligible) == 1
    elsewhere = replace(extra, parent_id="op_val", split="val", start_frame=300, stop_frame=400)
    assert len(run(**with_ledger(LEDGER + (elsewhere,), DECISION)).eligible) == 1


def test_superseded_protocol_only_covers_its_own_dates():
    policy = replace(POLICY, protocols={
        "p1": Protocol(datetime.date(2026, 1, 1), datetime.date(2026, 2, 28)),
        "p2": Protocol(datetime.date(2026, 3, 1)),
    })
    for day, ok in (("2026-01-01", True), ("2026-02-28", True), ("2026-03-01", False)):
        doc = document({**DECISION, "decided_on": day})
        if ok:
            assert len(run(doc, policy=policy).eligible) == 1
        else:
            assert reasons(doc, policy=policy) == {"protocol_not_in_force": 1}
    assert len(run(document({**DECISION, "decided_on": "2026-06-01", "protocol_version": "p2"}), policy=policy).eligible) == 1


@pytest.mark.parametrize("name", sorted(FILE_FIELDS))
def test_every_file_field_is_required(name):
    doc = document(DECISION)
    del doc[name]
    assert reasons(doc) == {"file_fields": 1}


def test_file_shape_is_checked():
    assert reasons(document(DECISION, extra=1)) == {"file_fields": 1}
    assert reasons({**document(), "decisions": {"0": DECISION}}) == {"file_shape": 1}
    assert reasons({**document(), "decisions": ["seg_train"]}) == {"decision_fields": 1}


def test_sealed_test_can_never_be_enabled():
    base = {**DECISION, "segment_id": "seg_test", "parent_id": "op_test", "split": "test"}
    policy = replace(POLICY, authorized_uses=frozenset({"training", "validation"}))
    for use in ("training", "validation", "test"):
        assert "use_split_mismatch" in reasons(document({**base, "intended_use": use}), policy=policy)
    with pytest.raises(ReviewContractError, match="policy_use"):
        run(None, policy=replace(POLICY, authorized_uses=frozenset({"test"})))


def test_missing_grade_cannot_become_a_label():
    ledger = (replace(LEDGER[0], grade=None),) + LEDGER[1:]
    assert reasons(**with_ledger(ledger, DECISION)) == {"missing_grade": 1}


def test_one_bad_entry_blocks_the_good_ones():
    bad = {**DECISION, "segment_id": "seg_other", "start_frame": 300, "stop_frame": 400, "reviewer": "x"}
    assert reasons(document(DECISION, bad)) == {"untrusted_reviewer": 1}


# Trusted inputs are checked too, even without a decision file.

@pytest.mark.parametrize("change, code", [
    ({"split": "val"}, "ledger_split"),
    ({"parent_id": "unknown"}, "ledger_split"),
    ({"stop_frame": 1001}, "ledger_bounds"),
    ({"start_frame": 200}, "ledger_bounds"),
    ({"start_frame": 100.0}, "ledger_bounds"),
    ({"start_frame": -1}, "ledger_bounds"),
    ({"parent_id": 7}, "ledger_identity"),
    ({"split": "holdout"}, "ledger_split"),
    ({"exclusions": ([],)}, "ledger_exclusion"),
    ({"grade": 3}, "ledger_grade"),
    ({"grade": True}, "ledger_grade"),
    ({"exclusions": ("hold",)}, "ledger_exclusion"),
    ({"exclusions": "held"}, "ledger_exclusion"),
    ({"exclusions": ["held"]}, "ledger_exclusion"),
    ({"exclusions": ("invalid_clock",), "start_frame": 1.5}, "ledger_bounds"),
    ({"segment_id": "seg_other"}, "ledger_duplicate"),
])
def test_bad_ledger_is_rejected(change, code):
    ledger = (replace(LEDGER[0], **change),) + LEDGER[1:]
    assert code in reasons(None, ledger=ledger)


@pytest.mark.parametrize("change", [
    {"source_sha256": ""}, {"split_sha256": "A" * 64}, {"ledger_sha256": None}, {"reviewers": "R1"},
    {"reviewers": frozenset({1})}, {"boundary_rules": "b1"}, {"held_parents": "op_val"}, {"fps": 0}, {"fps": 25.0},
    {"protocols": [("p1", Protocol(datetime.date(2026, 1, 1)))]},
    {"protocols": {1: Protocol(datetime.date(2026, 1, 1))}},
    {"protocols": {"p1": datetime.date(2026, 1, 1)}},
    {"protocols": {"p1": Protocol("2026-01-01")}},
    {"protocols": {"p1": Protocol(datetime.date(2026, 2, 1), datetime.date(2026, 1, 1))}},
    {"protocols": {"p1": Protocol(datetime.date(2026, 1, 1), "2026-02-01")}},
    {"as_of": "2026-06-01"},
    {"as_of": datetime.datetime(2026, 6, 1)},
])
def test_bad_policy_is_rejected(change):
    assert reasons(None, policy=replace(POLICY, **change))


def test_ledger_accepts_the_whole_recording_and_rejects_other_rows():
    whole = (replace(LEDGER[2], start_frame=0, stop_frame=1000),)
    assert run(**{**with_ledger(whole), "doc": None}).counts["segments"] == 1
    assert reasons(None, ledger=[{}]) == {"ledger_shape": 1}


def test_invalid_clock_row_can_be_rejected_but_not_accepted():
    broken = replace(LEDGER[0], start_frame=200, stop_frame=100, exclusions=("invalid_clock",))
    entry = {**DECISION, "disposition": "reject", "start_frame": 0, "stop_frame": 1}
    for row in (broken, replace(broken, start_frame=None, stop_frame=None)):
        ledger = (row,) + LEDGER[1:]
        assert run(**with_ledger(ledger, entry)).counts["reject"] == 1
        assert reasons(**with_ledger(ledger, {**entry, "stop_frame": 0})) == {"reviewed_bounds": 1}
        assert reasons(**with_ledger(ledger, {**entry, "start_frame": -1})) == {"reviewed_bounds": 1}


def test_one_day_protocol_is_valid():
    day = datetime.date(2026, 2, 1)
    assert len(run(document(DECISION), policy=replace(POLICY, protocols={"p1": Protocol(day, day)})).eligible) == 1


@pytest.mark.parametrize("split_file", [None, SPLIT_FILE.decode(), memoryview(SPLIT_FILE)])
def test_split_must_be_raw_bytes(split_file):
    assert reasons(None, split_file=split_file) == {"split_digest": 1}


def test_messages_hold_no_identifiers():
    with pytest.raises(ReviewContractError) as caught:
        run(document({**DECISION, "reviewer": "private_name", "parent_id": "private_case"}))
    assert str(caught.value) == "Review input rejected: parent_mismatch=1, untrusted_reviewer=1"
    assert str(pickle.loads(pickle.dumps(caught.value))) == str(caught.value)


# Files

def test_file_round_trip(tmp_path):
    path = tmp_path / "decisions.json"
    path.write_text(json.dumps(document(DECISION)), encoding="utf-8")
    assert len(run(load_decision_file(path)).eligible) == 1


@pytest.mark.parametrize("text", ["", "[]", "null", "{", '{"decisions": [], "decisions": []}', "[" * 100_000])
def test_malformed_file_is_an_error(tmp_path, text):
    path = tmp_path / "decisions.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ReviewContractError) as caught:
        load_decision_file(path)
    assert caught.value.__context__ is None
    with pytest.raises(ReviewContractError) as caught:
        load_decision_file(tmp_path / "private\0name.json")
    with pytest.raises(ReviewContractError) as caught:
        load_decision_file(tmp_path / "private_name.json")
    assert "private_name" not in str(caught.value) and caught.value.__context__ is None


def test_frozen_split_loads():
    frozen = Path(__file__).resolve().parents[2] / "manifests" / "v1.0" / "splits_v1.json"
    parents = parse_split(frozen.read_bytes())
    assert [list(parents.values()).count(s) for s in ("train", "val", "test")] == [50, 14, 16]


@pytest.mark.parametrize("content", [
    {"train": ["x"], "val": ["x"], "test": []}, {"train": ["x"], "val": []},
    {"train": "x", "val": [], "test": []}, {"train": [1], "val": [], "test": []},
])
def test_bad_split_file_is_rejected(content):
    with pytest.raises(ReviewContractError, match="split_file"):
        parse_split(json.dumps(content).encode())
