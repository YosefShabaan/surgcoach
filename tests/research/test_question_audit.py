"""Synthetic questions only."""
import random
from dataclasses import replace

import pytest

from surgcoach.research.question_audit import (QuestionRow, audit_summary, normalize_text, pair_forms,
                                           review_rows)

PARENTS = {("a", "r1"): "p1", ("a", "r1x"): "p1", ("a", "r2"): "p2", ("b", "n1"): "p1"}
SPLITS = {"p1": "train", "p2": "val"}


def row(source="a", variant="old", form="class", recording="r1", frame=25, question="Is a tool visible?",
        answer="yes", split="train"):
    return QuestionRow(source, variant, form, frame, split, recording, question, answer)


def review(rows):
    return review_rows(rows, parents=PARENTS, splits=SPLITS)


def test_normalization_keeps_meaning():
    assert normalize_text("  Is a  TOOL visible ? ") == normalize_text("is a tool visible")
    assert normalize_text("２ tools") == "2 tools"
    assert normalize_text("left of right") != normalize_text("right of left")
    assert normalize_text("1.5") != normalize_text("15")


@pytest.mark.parametrize("change,reason", [
    ({"recording": "r9"}, "unverified_parent"), ({"split": "test"}, "split_mismatch"),
    ({"question": " ? "}, "blank_question"), ({"answer": "  "}, "blank_answer"), ({}, None)])
def test_each_exclusion_reason(change, reason):
    assert review([row(**change)]) == [reason]


def test_conflict_across_variants_excludes_both_sides():
    rows = [row(), row(variant="clean", recording="r1x", question="is a tool visible", answer="no")]
    assert review(rows) == ["conflicting_answers"] * 2
    assert review([rows[0], replace(rows[1], answer="YES")]) == [None, None]


def test_class_and_sentence_answers_are_not_a_conflict():
    assert review([row(), row(form="sentence", answer="Yes, one tool is visible.")]) == [None, None]


def test_blank_answer_does_not_create_a_conflict():
    assert review([row(), row(answer="")]) == [None, "blank_answer"]


@pytest.mark.parametrize("change", [{"split": "test"}, {"split": "val"}, {"recording": "r9"}, {"question": " "}])
def test_a_quarantined_answer_cannot_change_a_valid_row(change):
    valid = row()
    results = {tuple(review([valid, row(**{**change, "answer": answer})])) for answer in ("yes", "no", "", "other")}
    assert {r[0] for r in results} == {None}


def test_quarantine_does_not_hide_a_conflict_between_valid_rows():
    rows = [row(), row(answer="no"), row(answer="maybe", split="test")]
    assert review(rows) == ["conflicting_answers", "conflicting_answers", "split_mismatch"]
    assert review(rows[::-1]) == ["split_mismatch", "conflicting_answers", "conflicting_answers"]


def test_different_frames_and_parents_stay_apart():
    assert review([row(), row(frame=50, answer="no"),
                   row(recording="r2", split="val", answer="no")]) == [None] * 3


def test_pairs_use_content_and_keep_repeats_ambiguous():
    rows = [row(question=q, form=f) for f in ("class", "sentence") for q in ("q1", "q2", "q3")]
    rows += [row(question="q2"), row(question="q4"), row(question="q5", form="sentence")]
    expected = {"one_to_one": 2, "ambiguous": 1, "only_class": 1, "only_sentence": 1}
    for seed in range(5):
        random.Random(seed).shuffle(rows)
        assert pair_forms(rows, "class", "sentence", parents=PARENTS) == expected


def test_summary_reconciles_and_holds_no_text():
    rows = [row(), row(), row(source="b", recording="n1"), row(variant="clean", recording="r1x"),
            row(question="Other?", answer=""), row(split="val"), row(recording="secret")]
    summary = audit_summary(rows, parents=PARENTS, splits=SPLITS)
    assert summary["rows"] == summary["accepted_rows"] + sum(summary["excluded"].values()) == 7
    assert summary["families"] == 2
    assert summary["families_in_several_sources"] == 1
    assert summary["families_in_several_variants"] == 1
    assert summary["families_in_several_native_splits"] == 1
    assert summary["repeated_rows_within_a_variant"] == 2
    assert not any(word in str(summary).lower() for word in ("tool", "secret", "r1", "p1"))


def test_a_mapped_parent_needs_a_frozen_split():
    with pytest.raises(ValueError, match="frozen split"):
        review_rows([row()], parents=PARENTS, splits={"p1": "train"})


def test_repr_hides_content():
    assert "tool" not in repr(row()) and "r1" not in repr(row())
