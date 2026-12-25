"""Invented partitions only."""
import json

import pytest

from scripts.audits.compare_published_splits import FROZEN_SPLIT, assignments, compare, main

FROZEN = {"train": ["video01", "video02", "video03"], "val": ["video04"], "test": ["video05"]}


def test_both_leakage_directions_are_counted_and_totals_reconcile():
    report = compare({"train": [1, 2, 4, 5, 92], "test": [3]}, FROZEN)
    assert report["native_train_but_frozen_heldout"] == 2 and report["native_heldout_but_frozen_train"] == 1
    assert report["same_partition"] == 2 and sum(report["table"].values()) == report["shared"] == 5
    assert report["shared"] + report["not_in_frozen"] == report["native_recordings"] == 6


@pytest.mark.parametrize("split", [{"train": [1, "VID01"]}, {"train": [1], "test": [1]}, {"train": ["x"]},
                                   {"TRAIN": [1]}, {"training": [1]}, {"train": [1], "fold_1": [2]}, {}])
def test_unclear_partitions_are_refused(split):
    with pytest.raises(ValueError):
        assignments(split)


def test_command_uses_the_frozen_split_and_does_not_change_it(tmp_path, capsys):
    before = FROZEN_SPLIT.read_bytes()
    path = tmp_path / "native.json"
    path.write_text(json.dumps({"train": [1, 2], "test": [111]}))
    assert main(["--native", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["not_in_frozen"] == 1
    assert FROZEN_SPLIT.read_bytes() == before
