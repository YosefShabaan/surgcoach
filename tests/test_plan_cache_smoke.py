"""Synthetic facts only. No recording is opened."""
import io
import json
from pathlib import Path
import tarfile

import pytest

from scripts import plan_cache_smoke
from scripts.plan_cache_smoke import build_card, expected_samples, main

SPLIT = {"train": ["alpha", "beta"], "val": ["gamma"], "test": ["delta"]}
FACTS = {"parent": "alpha", "source_sha256": "a" * 64, "source_bytes": 900_000_000, "frames": 50_001,
         "fps": 25, "width": 854, "height": 480, "permission_reference": "synthetic"}


def card(tmp_path, held=frozenset({"beta"}), free=10**12, **change):
    return build_card({**FACTS, **change}, SPLIT, set(held), tmp_path / "new", kib_per_image=(10, 60), free_bytes=free)


@pytest.fixture
def frozen(tmp_path, monkeypatch):
    path = tmp_path / "frozen.json"
    path.write_text(json.dumps(SPLIT))
    monkeypatch.setattr(plan_cache_smoke, "FROZEN_SPLIT", path)


def test_sample_count_matches_the_extractor_rule():
    for frames in range(1, 130):
        assert expected_samples(frames, 25) == len([i for i in range(frames) if i % 25 == 0])


def test_ready_card(tmp_path):
    result = card(tmp_path)
    assert result["status"] == "READY_FOR_APPROVAL" and result["problems"] == []
    assert (result["expected_images"], result["last_frame_index"]) == (2001, 50_000)
    assert not (tmp_path / "new").exists()


@pytest.mark.parametrize("change, problem", [
    ({"parent": "gamma"}, "not_in_frozen_training"), ({"parent": "delta"}, "not_in_frozen_training"),
    ({"parent": "other"}, "not_in_frozen_training"), ({"source_sha256": ""}, "missing_source_digest"),
    ({"permission_reference": " "}, "missing_permission"), ({"fps": 30}, "unexpected_frame_rate"),
    ({"width": 640}, "unexpected_dimensions"),
])
def test_each_failed_precondition_blocks(tmp_path, change, problem):
    result = card(tmp_path, **change)
    assert result["status"] == "BLOCKED" and result["problems"] == [problem]


def test_hold_space_and_existing_destination_block(tmp_path):
    assert card(tmp_path, held={"alpha"})["problems"] == ["recording_on_hold"]
    need = card(tmp_path)["working_space_needed"]
    assert need >= 3 * card(tmp_path)["archive_bytes_estimate"][1] - 3
    assert card(tmp_path, free=need - 1)["problems"] == ["not_enough_space"]
    assert card(tmp_path, free=need)["problems"] == []
    (tmp_path / "new").mkdir()
    assert card(tmp_path)["problems"] == ["destination_exists"]


def test_archive_estimate_contains_a_real_tar(tmp_path):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for i in range(200):
            item = tarfile.TarInfo(f"alpha/{i:06d}.jpg")
            item.size = 10_300 + 250 * i
            archive.addfile(item, io.BytesIO(bytes(item.size)))
    low, high = card(tmp_path, frames=200 * 25)["archive_bytes_estimate"]
    assert low <= len(stream.getvalue()) <= high


@pytest.mark.parametrize("change", [{"frames": 0}, {"frames": 1.5}, {"frames": True}, {"extra": 1}])
def test_malformed_facts_are_errors(tmp_path, change):
    with pytest.raises(ValueError):
        card(tmp_path, **change)


def test_command_writes_one_private_card(tmp_path, capsys, frozen):
    paths = {name: tmp_path / f"{name}.json" for name in ("facts", "split", "held", "card")}
    for name, value in (("facts", FACTS), ("split", SPLIT), ("held", ["beta"])):
        paths[name].write_text(json.dumps(value))
    args = [f"--{k}={v}" for k, v in paths.items()] + [f"--destination={tmp_path / 'deep' / 'new'}"]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == {"status": "READY_FOR_APPROVAL", "problems": []}
    assert json.loads(paths["card"].read_text())["recording"]["parent"] == "alpha"
    assert not (tmp_path / "deep").exists()
    with pytest.raises(FileExistsError):
        main(args)


def test_inconsistent_split_or_hold_is_an_error(tmp_path):
    def plan(split, held=frozenset(), sizes=(10, 60)):
        return build_card(FACTS, split, set(held), tmp_path / "new", kib_per_image=sizes, free_bytes=10**12)

    for split in ({**SPLIT, "test": ["delta", "alpha"]}, {"train": ["alpha"]}, {**SPLIT, "train": "alphabet"}):
        with pytest.raises(ValueError):
            plan(split)
    with pytest.raises(ValueError, match="held"):
        plan(SPLIT, held={"Alpha"})
    for sizes in ((0, 5), (9, 5), (10, float("inf")), (float("nan"), 5)):
        with pytest.raises(ValueError):
            plan(SPLIT, sizes=sizes)


def test_command_refuses_unsafe_paths_and_reports_blocks(tmp_path, frozen):
    paths = {name: tmp_path / f"{name}.json" for name in ("facts", "split", "held")}
    for name, value in (("facts", {**FACTS, "parent": "gamma"}), ("split", SPLIT), ("held", ["beta"])):
        paths[name].write_text(json.dumps(value))
    base = [f"--{k}={v}" for k, v in paths.items()]
    assert main(base + [f"--destination={tmp_path / 'new'}", f"--card={tmp_path / 'card.json'}"]) == 1
    with pytest.raises(ValueError, match="outside"):
        main(base + [f"--destination={tmp_path / 'x'}", f"--card={tmp_path / 'x'}"])
    with pytest.raises(ValueError, match="under a file"):
        main(base + [f"--destination={paths['held'] / 'new'}", f"--card={tmp_path / 'c2.json'}"])
    (tmp_path / "link").symlink_to(tmp_path / "absent")
    paths["facts"].write_text(json.dumps(FACTS))
    assert main(base + [f"--destination={tmp_path / 'link'}", f"--card={tmp_path / 'c3.json'}"]) == 1
    paths["held"].write_text('{"alpha": 1}')
    with pytest.raises(ValueError, match="list of names"):
        main(base + [f"--destination={tmp_path / 'y'}", f"--card={tmp_path / 'c4.json'}"])


def test_empty_hold_list_blocks(tmp_path):
    assert card(tmp_path, held=())["problems"] == ["no_holds_listed"]


def test_command_accepts_only_the_frozen_split(tmp_path):
    moved = json.loads(plan_cache_smoke.FROZEN_SPLIT.read_text())
    assert {k: len(v) for k, v in moved.items()} == {"train": 50, "val": 14, "test": 16}
    moved["train"].append(moved["test"].pop())
    (tmp_path / "split.json").write_text(json.dumps(moved))
    args = [f"--{k}={tmp_path / k}.json" for k in ("facts", "split", "held", "card")] + [f"--destination={tmp_path / 'new'}"]
    with pytest.raises(ValueError, match="frozen V1 split"):
        main(args)
    assert not (tmp_path / "card.json").exists()
