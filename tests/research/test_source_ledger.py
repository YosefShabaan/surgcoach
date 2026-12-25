"""Synthetic checks only. No workbook row is stored here."""
from dataclasses import replace

import pytest

from surgcoach.research.source_ledger import PUBLISHED_LEDGER, SourceRow, classify_rows, summarize

FRAMES = {"alpha": 2500, "beta": 2500}


def run(rows, held=frozenset(), frames=FRAMES):
    return classify_rows(rows, recording_frames=frames, held_parents=set(held))


def test_each_row_gets_one_disposition():
    rows = [SourceRow("alpha", "reversed", 9, 2, False), SourceRow("alpha", "empty", 4, 4, True),
            SourceRow("alpha", "too_long", 1, 100, False), SourceRow("alpha", "a", 10, 20, False),
            SourceRow("alpha", "touch", 20, 30, True), SourceRow("alpha", "zero", 40, 50, True),
            SourceRow("alpha", "good", 60, 70, False), SourceRow("beta", "held", 1, 5, False)]
    result = run(rows, held={"beta"})
    assert result == run(rows[::-1], held={"beta"})
    assert summarize(result) == {"rows": 8, "invalid": 3, "overlap": 2, "held": 1, "all_zero": 1,
                                 "pending": 1, "pending_parents": 1}


def test_mistyped_end_does_not_dispute_neighbours():
    rows = [SourceRow("alpha", "typo", 5, 3000, False), SourceRow("alpha", "a", 6, 9, False),
            SourceRow("alpha", "b", 20, 25, False)]
    assert summarize(run(rows))["pending"] == 2
    assert summarize(run(rows, frames={"alpha": 100_000}))["overlap"] == 3


def test_recording_edge_is_frame_exact():
    row = SourceRow("alpha", "a", 0, 4, False)
    assert run([row], frames={"alpha": 101}) == {("alpha", "a"): "pending"}
    assert run([row], frames={"alpha": 100}) == {("alpha", "a"): "invalid"}


def test_nested_intervals_all_count_as_overlap():
    rows = [SourceRow("alpha", "outer", 0, 50, True), SourceRow("alpha", "x", 5, 6, False),
            SourceRow("alpha", "y", 40, 41, False), SourceRow("beta", "other", 5, 6, False)]
    assert summarize(run(rows))["overlap"] == 3


@pytest.mark.parametrize("change", [{"parent": ""}, {"segment": " a"}, {"parent": "unknown"},
                                    {"all_zero": 0}, {"all_zero": None}])
def test_bad_rows_are_errors(change):
    with pytest.raises(ValueError):
        run([replace(SourceRow("alpha", "a", 0, 4, False), **change)])


def test_duplicate_key_is_an_error_even_when_invalid():
    with pytest.raises(ValueError):
        run([SourceRow("alpha", "a", 9, 2, False), SourceRow("alpha", "a", 0, 4, False)])


@pytest.mark.parametrize("value", [1.0, True, None, "1"])
def test_non_integer_times_are_invalid(value):
    assert run([SourceRow("alpha", "a", value, 9, False)]) == {("alpha", "a"): "invalid"}


def test_published_ledger_adds_up():
    p = PUBLISHED_LEDGER
    assert p["rows"] == p["invalid"] + p["overlap"] + p["held"] + p["all_zero"] + p["pending"]


def test_order_of_dispositions():
    held_zero = SourceRow("alpha", "a", 0, 4, True)
    assert run([held_zero], held={"alpha"}) == {("alpha", "a"): "held"}
    assert run([held_zero, SourceRow("alpha", "b", 2, 6, False)], held={"alpha"})[("alpha", "a")] == "overlap"
    assert run([SourceRow("alpha", "a", -1, 4, False)]) == {("alpha", "a"): "invalid"}
    with pytest.raises(ValueError):
        run([held_zero], held={"Alpha"})
