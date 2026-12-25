"""Invented questions and scores only."""
import numpy as np
import pytest

from surgcoach.research.vqa_protocol import ScoredQuestion, answer_support, encode_questions, selective_report


def q(kind="tool", op="case1", correct=True, answerable=None):
    return ScoredQuestion(kind, op, correct, answerable)


def test_a_constant_type_is_visible():
    support = answer_support([("light", "a", "white"), ("light", "b", "white"), ("tool", "a", "hook"),
                              ("tool", "a", "hook"), ("tool", "b", "clip")])
    assert support["light"] == {"rows": 2, "operations": 2, "distinct_answers": 1, "majority_share": 1.0}
    assert support["tool"]["majority_share"] == pytest.approx(2 / 3)
    with pytest.raises(ValueError):
        answer_support([("tool", "a", " ")])


def test_abstaining_cannot_raise_the_score_over_all_rows():
    honest = [q(correct=c) for c in (True, True, False, False)]
    picky = [q(correct=c) for c in (True, True, None, None)]
    a, b = (selective_report(rows, ["tool"])["types"]["tool"] for rows in (honest, picky))
    assert (a["score_when_answered"], b["score_when_answered"]) == (0.5, 1.0)
    assert a["score_all_rows"] == b["score_all_rows"] == 0.5
    assert (a["answered_share"], b["answered_share"]) == (1.0, 0.5)


def test_justified_abstention_needs_an_independent_review():
    assert selective_report([q(correct=None)], ["tool"])["types"]["tool"]["justified_abstention"] is None
    rows = [q(correct=None, answerable=False), q(correct=False, answerable=False), q(correct=None, answerable=True)]
    assert selective_report(rows, ["tool"])["types"]["tool"]["justified_abstention"] == 0.5


def test_the_mean_covers_only_the_types_named_before_the_run():
    rows = [q(), q(correct=False), q("light"), q("size", correct=None)]
    report = selective_report(rows, ["tool"])
    assert report["mean_over_informative_types"]["score_all_rows"] == 0.5 and set(report["types"]) == {"tool", "light", "size"}
    # A type without any answer has no answered score, so no mean is invented.
    assert selective_report(rows, ["tool", "size"])["mean_over_informative_types"]["score_when_answered"] is None
    assert "case1" not in str(report) and "case1" not in repr(rows[0])
    for bad in ([], ["tool", "tool"], ["absent"]):
        with pytest.raises(ValueError):
            selective_report(rows, bad)


@pytest.mark.parametrize("change", [{"kind": ""}, {"op": " "}, {"correct": 1}, {"answerable": "no"},
                                    {"correct": True, "answerable": False}])
def test_invalid_scores_are_refused(change):
    with pytest.raises(ValueError):
        q(**change)


def words(text):
    return [len(word) for word in text.split()]


def test_questions_are_padded_and_never_cut():
    tokens, mask = encode_questions(words, ["is it on", "why"], max_tokens=4, pad_id=0)
    assert tokens.tolist() == [[2, 2, 2, 0], [3, 0, 0, 0]] and mask.sum(1).tolist() == [3, 1]
    assert tokens.dtype == np.int64
    with pytest.raises(ValueError, match="1 questions are longer"):
        encode_questions(words, ["is it on", "why"], max_tokens=2, pad_id=0)


@pytest.mark.parametrize("questions, encode", [([], words), ([" "], words), ([None], words), (["why"], lambda t: [])])
def test_blank_questions_are_refused(questions, encode):
    with pytest.raises(ValueError):
        encode_questions(encode, questions, max_tokens=4, pad_id=0)


@pytest.mark.parametrize("token", [-1, 3.75, 3.0, True, np.True_, np.float32(3), "3", None])
def test_token_ids_must_be_non_negative_integers(token):
    with pytest.raises(ValueError, match="integers"):
        encode_questions(lambda t: [1, token], ["why"], max_tokens=4, pad_id=0)


def test_numpy_token_ids_are_accepted():
    tokens, _ = encode_questions(lambda t: np.array([0, 5], dtype=np.int32), ["why"], max_tokens=2, pad_id=0)
    assert tokens.tolist() == [[0, 5]]
