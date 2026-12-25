"""The one step after S53, on made-up files. No real label is accepted here."""
import argparse
import csv
import json
import shutil
import subprocess
import sys

import pytest

torch = pytest.importorskip("torch")

from scripts import activate_two_structures as step, build_model_data as builder, build_task_views, build_v1_weak_candidate, build_v2_release
from surgcoach.data import model_data as md
from surgcoach.data.io_safety import sha256_file
from surgcoach.data.splits import SPLIT_FILE
from tests.test_build_determinism import ROOT, V1_SYNTHETIC_BUILD, _create_synthetic_raw_fixture, digests, write_minimal_ooxml_xlsx
from tests.test_model_data import make_tar


@pytest.fixture
def made_up(tmp_path):
    """A small raw folder, its V1.1 build, and the summaries that Git would hold for it."""
    raw = tmp_path / "raw"
    black = _create_synthetic_raw_fixture(raw)
    # Seconds 0 to 3 of a training and a validation recording. One more pair overlaps and must stay under review.
    write_minimal_ooxml_xlsx(raw / "Cholec80-CVS/cholec80-CVS.xlsx",
                             ["Video", "initial_minute", "initial_second", "final_minute", "final_second", "Two Structures"],
                             [[2, 0, 0, 0, 3, 1], [1, 0, 0, 0, 3, 2], [3, 0, 0, 0, 3, 1], [3, 0, 1, 0, 3, 2]])
    lists = raw / "Cross-CholeAct/metadata/cross_CholeAct"
    (lists / "Cholec80_Action/csvs/train.csv").write_text("".join(
        f"/x/Cholec80_Action/videos/{v}/00_00_Dissecting.mp4 0\n/x/Cholec80_Action/videos/{v}/00_03_Coagulating.mp4 5\n"
        for v in ("video01", "video02")))
    (lists / "CholeCANE_Action/csvs/train.csv").write_text("/x/CholeCANE_Action/videos/CholeCANE_01/00_02_Idle.mp4 7\n")
    v1 = tmp_path / "v1"
    subprocess.run([sys.executable, "-c", V1_SYNTHETIC_BUILD, str(raw), str(SPLIT_FILE), str(v1), "42"], cwd=ROOT, check=True,
                   env={"PYTHONPATH": f"{ROOT / 'src'}:{ROOT}", "PATH": ""}, capture_output=True)
    targets = tmp_path / "targets.csv"
    with targets.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["vid", "source_key", "target_status", "triplet_ids", "png_member"])
        writer.writerows([v, k, "ASSIGNED", "[7, 12]", f"CholecT50/videos/{v}/{k:06d}.png"] for v in ("VID01", "VID02") for k in (0, 3))
    black.write_text("vid,source_key\nVID01,1\n")
    v0 = tmp_path / "v0.csv"
    v0.write_text("video_id,timestamp_sec,split,source_type\n")
    args = argparse.Namespace(v1_1_dir=v1, raw_root=raw, t50_targets=targets, t50_black_keys=black, v1_0_manifest=v0,
                              out=tmp_path / "out", acceptance=None)
    git = tmp_path / "git"
    for name in ("v1.1-rc1", "v2.1-rc1"):
        (git / name).mkdir(parents=True)
    build_v1_weak_candidate.build(v1, SPLIT_FILE, tmp_path / "weak")
    shutil.copyfile(tmp_path / "weak/weak_summary.json", git / "v1.1-rc1/weak_summary.json")
    step.call(build_v2_release, "--raw-root", raw, "--v1-1-dir", v1, "--splits-v1", SPLIT_FILE, "--t50-targets", targets,
              "--t50-black-keys", black, "--v1-0-manifest", v0, "--out-dir", tmp_path / "v2")
    step.call(build_task_views, "--v2-1-dir", tmp_path / "v2", "--t50-targets", targets, "--action-lists",
              raw / "Cross-CholeAct/metadata/cross_CholeAct", "--out-dir", tmp_path / "views")
    shutil.copyfile(tmp_path / "views/views_summary.json", git / "v2.1-rc1/views_summary.json")
    return args, git


def accept(args, git, tmp_path, **change):
    record = step.run(args, git)["record_for_the_project_lead"] | {"accepted_by": "made-up lead", "accepted_on": "2026-01-01"} | change
    path = tmp_path / "acceptance.json"
    path.write_text(json.dumps(record))
    return argparse.Namespace(**{**vars(args), "acceptance": path, "out": tmp_path / "active"})


def test_without_a_record_nothing_is_activated(made_up, tmp_path):
    args, git = made_up
    result = step.run(args, git)
    assert result["active"] is False and result["record_for_the_project_lead"]["accepted_by"] == ""
    assert not (args.out / "v1.1-active").exists() and not (args.out / "tables").exists()
    # The printed form has no name or date yet, so it cannot be used as it is.
    with pytest.raises(ValueError, match="name a person"):
        step.run(accept(argparse.Namespace(**{**vars(args), "out": tmp_path / "again"}), git, tmp_path, accepted_by=""), git)


def test_a_record_opens_only_the_accepted_seconds(made_up, tmp_path):
    args, git = made_up
    before = digests(args.v1_1_dir), digests(args.raw_root)
    active = accept(args, git, tmp_path)
    result = step.run(active, git)
    assert result["active"] and result["cvs_samples"]["train"] > 0 and result["cvs_samples"]["val"] > 0
    assert (digests(args.v1_1_dir), digests(args.raw_root)) == before
    with (active.out / "tables/view_cvs.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    assert {r["video_id"] for r in rows} == {"video01", "video02"}  # video03 overlaps and stays out.
    with pytest.raises(ValueError, match="empty"):
        step.run(active, git)


def test_a_wrong_candidate_or_a_changed_task_stops_the_step(made_up, tmp_path):
    args, git = made_up
    active = accept(args, git, tmp_path)
    path = git / "v2.1-rc1/views_summary.json"
    views = json.loads(path.read_text())
    views["views"]["phase"]["sha256"] = "0" * 64
    path.write_text(json.dumps(views))
    with pytest.raises(ValueError, match="Other tasks changed"):
        step.run(active, git)
    path = git / "v1.1-rc1/weak_summary.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "candidate_sha256": "0" * 64}))
    with pytest.raises(ValueError, match="not the released one"):
        step.run(argparse.Namespace(**{**vars(active), "out": tmp_path / "third"}), git)


def test_the_next_package_can_carry_the_task(made_up, tmp_path, monkeypatch):
    """After acceptance a new package version adds one task. The four others open as before."""
    args, git = made_up
    active = accept(args, git, tmp_path)
    step.run(active, git)
    tables, root = active.out / "tables", tmp_path / "private"
    monkeypatch.setattr(md, "archives", lambda: {"cholec80": tuple(f"video{n:02d}" for n in used), "cholect50": ("VID01", "VID02")})
    with (tables / "view_phase.csv").open() as handle:
        used = sorted({int(r["video_id"][5:]) for r in csv.DictReader(handle)})
    for n in used:
        make_tar(root / f"cache_1fps_v1_tars/video{n:02d}.tar", f"video{n:02d}", images=7)
    for n in ("01", "02"):
        make_tar(root / f"cache_t50_256_tars/VID{n}.tar", f"VID{n}", images=4)
    shutil.copytree(tables, root / "tables_s53")
    (root / "release_manifest.json").write_text(json.dumps({"files": {
        f"{p.parent.name}/{p.name}": {"sha256": sha256_file(p)} for p in root.rglob("*.tar")}}))
    monkeypatch.setattr(md, "TASKS", ("phase", "tools", "action", "triplets", "cvs"))
    monkeypatch.setitem(builder.SOURCE, "tables", "tables_s53")
    monkeypatch.setattr(builder, "SUMMARY", git / "v2.1-rc1/views_summary.json")
    digest = sha256_file(root / "release_manifest.json")
    with pytest.raises(PermissionError, match="no acceptance"):  # The summary in Git is still the inactive one.
        builder.build(root, tmp_path / "early", digest)
    monkeypatch.setattr(builder, "SUMMARY", tables / "views_summary.json")
    builder.build(root, tmp_path / "package", digest)
    monkeypatch.setattr(md, "TRUSTED_LIST", tmp_path / "committed.json")
    shutil.copyfile(tmp_path / "package" / md.LIST_NAME, md.TRUSTED_LIST)
    md.prepare(tmp_path / "package", tmp_path / "local", md.TASKS, full=True)
    sample = md.open_task(tmp_path / "local", "cvs", "train", window=2)[0]
    assert int(sample["target"]) == 1 and sample["image"].shape == (2, 3, 256, 256)
    assert len(md.open_task(tmp_path / "local", "phase", "train"))
