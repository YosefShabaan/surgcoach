"""Staging a release copies only what a task needs and refuses changed files."""
import json

import pytest

pytest.importorskip("PIL")

from scripts import release_package as rp
from scripts.build_t50_cache import pack
from surgcoach.data.io_safety import sha256_file
from tests.test_t50_cache import make_zip


def release(tmp_path):
    root = tmp_path / "root"
    for folder in rp.PARTS:
        (root / folder).mkdir(parents=True)
        (root / folder / "a.csv").write_text(folder)
    make_zip(tmp_path / "z.zip", ["VID02"])
    names = [f"CholecT50/videos/VID02/{k:06d}.png" for k in range(4)]
    for folder in ("cache_1fps_v1_tars", "cache_t50_256_tars"):
        pack((str(tmp_path / "z.zip"), "VID02", names, str(root / folder)))
    (root / "cache_1fps_v1_tars/VID02.tar").rename(root / "cache_1fps_v1_tars/video02.tar")
    for closed in ("video04", "video15"):  # A test and a held recording.
        (root / f"cache_1fps_v1_tars/{closed}.tar").write_bytes(b"closed")
    return root


def test_stage_leaves_out_test_and_held_recordings(tmp_path, monkeypatch):
    monkeypatch.setattr(rp, "safe_unpack_tar", lambda tar, place: None)
    root, local = release(tmp_path), tmp_path / "local"
    listed = rp.make(root)["files"]
    assert listed["cache_1fps_v1_tars/video04.tar"]["split"] == "test" and listed["cache_1fps_v1_tars/video15.tar"]["split"] == "held"
    rp.stage(root, local, list(rp.NEEDS))
    assert [p.name for p in (local / "cache_1fps_v1_tars").iterdir()] == ["video02.tar"]
    assert not any((local / folder).exists() for folder in rp.DATA_TEAM_ONLY)


def test_stage_checks_every_file(tmp_path):
    root, local = release(tmp_path), tmp_path / "local"
    rp.make(root)
    digest = sha256_file(root / rp.NAME)
    assert rp.stage(root, local, ["triplets"], digest) == {"copied": 2, "kept": 0}
    assert (local / "images/t50/CholecT50/videos/VID02/000003.jpg").is_file() and not (local / "images/cholec80").exists()
    assert rp.stage(root, local, ["triplets"]) == {"copied": 0, "kept": 2}
    with pytest.raises(ValueError, match="announced"):
        rp.stage(root, local, ["triplets"], "0" * 64)
    (root / "v2.1-views-r2/a.csv").write_text("changed")
    (local / "v2.1-views-r2/a.csv").unlink()
    with pytest.raises(ValueError, match="differs"):
        rp.stage(root, local, ["triplets"])
    listed = json.loads((root / rp.NAME).read_text())
    (root / rp.NAME).write_text(json.dumps({**listed, "split_sha256": "x"}))
    with pytest.raises(ValueError, match="another version"):
        rp.stage(root, local, ["triplets"])
