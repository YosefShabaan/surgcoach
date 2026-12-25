"""The manifests in Git are the released ones, and S51 compares files with them."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts import check_s51
from surgcoach.data.io_safety import sha256_file
from surgcoach.data.splits import SPLIT_SHA256, frozen_split_of
from surgcoach.data.two_structures import HELD_SURGERIES

ROOT = Path(__file__).resolve().parents[1]
FROZEN = {
    "v1.0/splits_v1.json": "a28ef4212881240a9c1bad0a66b92ebb83e1498adfa9b6517405440287ea2764",
    "v1.0/summary.json": "ef10e6fa4db919e98fa8e76fecea053294a4faadce9c4806f92e04f01a731fe0",
    "v2.0/summary_v2.json": "9d4ed5ffa9cc5160ce4b875a365c644687a31abfe747b0e37ea358ff5b4e079a",
}


def read(name):
    return json.loads((ROOT / "manifests" / name).read_text())


@pytest.mark.parametrize("name", FROZEN)
def test_frozen_files_never_change(name):
    assert sha256_file(ROOT / "manifests" / name) == FROZEN[name]


def test_the_split_is_whole():
    split_of = frozen_split_of()
    assert set(split_of) == {f"video{n:02d}" for n in range(1, 81)}
    assert [list(split_of.values()).count(s) for s in ("train", "val", "test")] == [50, 14, 16]
    assert FROZEN["v1.0/splits_v1.json"] == SPLIT_SHA256 and set(HELD_SURGERIES) == {"video15", "video37"}


def test_every_summary_names_the_same_release():
    trusted = json.loads(check_s51.TRUSTED.read_text())
    v2, views = read("v2.1-rc1/summary_v2.json"), read("v2.1-rc1/views_summary.json")
    assert v2["sha256"]["manifest_multitask_v2.csv"] == views["manifest_sha256"] == trusted["release_outputs"]["v2_1_manifest_csv"]
    assert sha256_file(ROOT / "manifests/v2.1-rc1/summary_v2.json") == trusted["release_outputs"]["v2_1_summary_json"]
    assert views["split_sha256"] == trusted["pinned_inputs"]["splits_v1"] == SPLIT_SHA256
    assert views["cvs_authorization"] is None and views["extra_recordings"] is False


def test_s51_needs_all_nine_files_and_shows_no_path(tmp_path):
    names = ("a", "b", "c")
    paths = {n: tmp_path / f"secret_{n}" for n in names}
    for n, p in paths.items():
        p.write_text(n)
    trusted = {n: sha256_file(p) for n, p in paths.items()}
    assert check_s51.check(paths, trusted)["status"] == "PASS"
    assert check_s51.check({"a": paths["a"]}, trusted)["status"] == "PARTIAL"
    assert check_s51.check({**paths, "b": paths["a"]}, trusted)["status"] == "FAIL"  # The same file twice.
    paths["c"].unlink()
    result = check_s51.check(paths, trusted)
    assert result["status"] == "FAIL" and result["files"]["c"] == "MISSING" and "secret" not in json.dumps(result)
    with pytest.raises(ValueError, match="Unknown"):
        check_s51.check({"z": paths["a"]}, trusted)
    split = ROOT / "manifests/v1.0/splits_v1.json"
    run = subprocess.run([sys.executable, str(ROOT / "scripts/check_s51.py"), f"splits_v1={split}"], capture_output=True, text=True,
                         env={"PYTHONPATH": str(ROOT / "src"), "PATH": ""})
    result = json.loads(run.stdout)
    assert run.returncode == 1 and (result["status"], result["matches"], result["of"]) == ("PARTIAL", 1, 9)
