"""Synthetic clips only."""
import random

import pytest

from surgcoach.research.grouped_split import Clip, native_leakage, propose_split, summarize_split

SIZES = {"train": 8, "val": 3, "test": 3}


def clips(parents=14, seed=1):
    rng = random.Random(seed)
    return [Clip(f"p{p}/c{label}_{i}", f"p{p}", label) for p in range(parents) for label in "ABC"
            for i in range(rng.randint(0, 12) + (p % 3 != 0))]


def test_no_parent_is_shared_and_every_clip_is_counted():
    data = clips()
    split = propose_split(data, parents_per_split=SIZES, trials=500)
    report = summarize_split(data, split)
    assert set(split) == {c.parent for c in data}
    assert {s: r["parents"] for s, r in report.items()} == SIZES
    assert sum(r["clips"] for r in report.values()) == len(data)
    assert all(n >= 2 for r in report.values() for n in r["parents_by_class"].values())
    assert "p1" not in str(report)


def test_result_depends_only_on_content_and_seed():
    data = clips()
    shuffled = random.Random(5).sample(data, len(data))
    options = dict(parents_per_split=SIZES, trials=300)
    assert propose_split(data, **options) == propose_split(shuffled, **options)
    assert propose_split(data, **options, seed=1) != propose_split(data, **options, seed=2)


def test_more_trials_never_make_the_balance_worse():
    data = clips()

    def error(trials):
        report = summarize_split(data, propose_split(data, parents_per_split=SIZES, trials=trials))
        totals = {k: sum(r["clips_by_class"][k] for r in report.values()) for k in "ABC"}
        return sum((r["clips_by_class"][k] / totals[k] - SIZES[s] / 14) ** 2 for s, r in report.items() for k in "ABC")

    assert error(2000) <= error(50) + 1e-12


def test_impossible_support_is_an_error():
    data = clips() + [Clip("p0/rare", "p0", "RARE")]
    with pytest.raises(ValueError, match="support"):
        propose_split(data, parents_per_split=SIZES, trials=50)


@pytest.mark.parametrize("bad", [Clip("x", "", "A"), Clip("", "p", "A"), Clip("x", "p", " ")])
def test_unresolved_clip_must_be_quarantined_first(bad):
    with pytest.raises(ValueError):
        propose_split(clips() + [bad], parents_per_split=SIZES, trials=5)


def test_bad_inputs():
    data = clips()
    with pytest.raises(ValueError):
        propose_split(data + data[:1], parents_per_split=SIZES, trials=5)
    for sizes in ({"train": 14}, {**SIZES, "test": 4}, {"train": 11, "val": 3, "test": 0}):
        with pytest.raises(ValueError):
            propose_split(data, parents_per_split=sizes, trials=5)
    split = propose_split(data, parents_per_split=SIZES, trials=300)
    with pytest.raises(ValueError):
        summarize_split(data, {**split, "extra": "train"})
    with pytest.raises(ValueError):
        summarize_split(data, {**split, "p0": "holdout"})


def test_native_leakage():
    rows = [("a", "train"), ("a", "val"), ("a", "test"), ("b", "train"), ("b", "test"), ("c", "train")]
    assert native_leakage(rows) == {"parents": 3, "in_more_than_one": 2, "in_all_three": 1}


def test_search_finds_the_known_best_balance():
    # Six equal parents carry A and B. The unique balanced choice puts one big parent in each partition.
    data = [Clip(f"{p}/{label}{i}", p, label) for p, n in
            (("big1", 30), ("big2", 30), ("big3", 30), ("s1", 1), ("s2", 1), ("s3", 1))
            for label in "AB" for i in range(n)]
    sizes = {"train": 2, "val": 2, "test": 2}
    report = summarize_split(data, propose_split(data, parents_per_split=sizes, trials=2000))
    assert {r["clips"] for r in report.values()} == {62}


def test_empty_input_is_an_error():
    with pytest.raises(ValueError, match="No clips"):
        propose_split([], parents_per_split=SIZES)


@pytest.mark.parametrize("twin", ["P1", "ｐ1"])
def test_two_spellings_of_one_parent_are_an_error(twin):
    data = clips() + [Clip("twin/a", twin, "A")]
    with pytest.raises(ValueError, match="differ only"):
        propose_split(data, parents_per_split={**SIZES, "train": 9}, trials=5)


@pytest.mark.parametrize("options", [{"min_parents_per_class": 0}, {"min_parents_per_class": True}, {"trials": 0}])
def test_support_rule_cannot_be_switched_off(options):
    with pytest.raises(ValueError, match="positive"):
        propose_split(clips(), parents_per_split=SIZES, **{"trials": 5, **options})
