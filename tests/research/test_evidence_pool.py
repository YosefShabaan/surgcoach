"""Synthetic evidence only."""
import random

import pytest

from surgcoach.research.evidence_pool import Evidence, Query, annotation_overlap, build_index, eligible, retrieve

ALLOWED = ("phase_record", "tool_record")


def item(name="e1", origin="phase_record", parent="p1", source=100, available=125, text="Dissection started", **extra):
    return {"evidence_id": name, "origin": origin, "parent": parent, "source_frame": source,
            "available_frame": available, "text": text, **extra}


def index(*rows):
    return build_index(rows, allowed_origins=ALLOWED)[0]


def words(question, text):
    return len(set(question.lower().split()) & set(text.lower().split()))


QUERY = Query("p1", 500, "What started")


def names(items):
    return [e.evidence_id for e in items]


def test_an_allowed_earlier_item_is_returned():
    assert names(retrieve(index(item()), QUERY, score=words)) == ["e1"]


@pytest.mark.parametrize("change", [
    {"parent": "p2"}, {"source": 500, "available": 500}, {"source": 501, "available": 501},
    {"available": 501}, {"text": "what STARTED?"}])
def test_ineligible_items_lead_to_abstention(change):
    assert retrieve(index(item(**change)), QUERY, score=words) == []


def test_the_scorer_never_sees_a_refused_item():
    seen = []
    pool = index(item(), item("e2", parent="p2", text="other"), item("e3", available=900, text="future"))
    retrieve(pool, QUERY, score=lambda q, t: seen.append(t) or 0)
    assert seen == ["Dissection started"]


def test_origin_is_checked_before_indexing():
    rows = [item(), item("e2", origin="ssg_vqa"), item("e3", origin="SSG_VQA "), item("e4", origin=None),
            item("e5", origin="unknown"), item("e6", origin=""), item("e7", origin="qa_annotation"),
            item("e8", origin="Phase_Record")]
    pool, refused = build_index(rows, allowed_origins=ALLOWED)
    assert names(pool) == ["e1"] and refused == {"origin": 7}


@pytest.mark.parametrize("origins", [
    (), "phase_record", ("",), (" ",), (None,), ("unknown",), ("qa_annotation",), ("phase_record", "ssg_vqa"),
    ("Cholec80_VQA",), ("Cholec80-VQA",), ("SSG-VQA",), ("ssg vqa",), ("SSGVQA",), ("ＳＳＧ_VQA",), ("SurgViVQA",),
    ("Phase_Record",), ("phase_record ",)])
def test_only_registered_origins_can_be_permitted(origins):
    with pytest.raises(ValueError):
        build_index([item()], allowed_origins=origins)


def test_extra_fields_are_dropped_and_answers_change_nothing():
    pools = [index(item(answer=a, reference_answer=a, question="q")) for a in ("yes", "no")]
    assert pools[0] == pools[1]
    assert not hasattr(pools[0][0], "answer") and not hasattr(QUERY, "answer")
    with pytest.raises(TypeError):
        Query("p1", 500, "q", answer="yes")


def test_normalized_duplicates_return_once_as_the_earliest():
    pool = index(item("late", source=200, available=200, text="dissection  STARTED."), item("early"))
    assert names(retrieve(pool, QUERY, score=words)) == ["early"]


def test_future_items_cannot_change_an_earlier_result():
    base = [item(f"e{i}", source=i * 50, available=i * 50 + 10, text=f"event {i}") for i in range(9)]
    before = retrieve(index(*base), QUERY, score=words)
    future = [item(f"f{i}", source=600 + i, available=600 + i, text=f"event {i}") for i in range(9)]
    mixed = future + base
    random.Random(3).shuffle(mixed)
    assert retrieve(index(*mixed), QUERY, score=words) == before
    assert len(before) == 5


@pytest.mark.parametrize("change,reason", [
    ({"available": 99}, "invalid_time"), ({"source": True}, "invalid_time"), ({"source": 1.0}, "invalid_time"),
    ({"text": " "}, "empty_value"), ({"parent": ""}, "empty_value")])
def test_invalid_rows_are_counted(change, reason):
    pool, refused = build_index([item(**change)], allowed_origins=ALLOWED)
    assert pool == () and refused == {reason: 1}


def test_missing_availability_is_refused_and_repeated_ids_fail():
    row = item()
    del row["available_frame"]
    assert build_index([row], allowed_origins=ALLOWED) == ((), {"missing_field": 1})
    with pytest.raises(ValueError, match="unique"):
        index(item(), item())


def test_offline_audit_finds_a_relabelled_annotation():
    pool = index(item(), item("e2", text="Note: yes, one tool is visible now"))
    assert len(eligible(pool, QUERY)) == 2
    assert annotation_overlap(pool, ["Yes, one tool is visible", " "]) == 1
    assert "tool" not in repr(pool)


@pytest.mark.parametrize("change", [
    {"origin": "qa_annotation"}, {"origin": "Phase_Record"}, {"origin": None}, {"available_frame": 99},
    {"source_frame": True}, {"source_frame": -1}, {"text": " "}, {"parent": ""}])
@pytest.mark.parametrize("call", [eligible, lambda i, q: retrieve(i, q, score=lambda *a: pytest.fail("scored"))])
def test_an_index_built_by_hand_gets_the_same_checks(change, call):
    good = dict(evidence_id="e1", origin="phase_record", parent="p1", source_frame=100, available_frame=125, text="a")
    bad = Evidence(**{**good, "evidence_id": "e2", **change})
    assert len(eligible([Evidence(**good)], QUERY)) == 1
    with pytest.raises(ValueError, match="refuse"):
        call([Evidence(**good), bad], QUERY)


def test_a_repeated_identifier_or_a_plain_row_is_refused_at_query_time():
    pool = index(item())
    with pytest.raises(ValueError, match="unique"):
        eligible(pool * 2, QUERY)
    with pytest.raises(ValueError, match="refuse"):
        eligible([item()], QUERY)
