"""Single-task views: right media, sealed test, causal windows, and the V1.1 to V2.1 link."""
from fractions import Fraction
import io
import json
import zipfile

import pytest

np = pytest.importorskip("numpy")
torch = pytest.importorskip("torch")
Image = pytest.importorskip("PIL.Image")

from scripts import build_task_views, run_real_task_check
from scripts.build_v1_weak_candidate import build
from scripts.build_v2_release import MANIFEST_V2_COLUMNS, build_v2_manifest, load_v1_1_cvs_and_holds
from surgcoach.data.io_safety import sha256_file
from surgcoach.data.task_views import (
    TaskViewDataset, action_clips, build_view, encode_target, read_view, t50_members, view_counts,
)
from tests.test_v2_release import _build_synthetic_v2_1
from tests.test_weak_labels import acceptance, release

ACTIONS = ["/path/to/cross_CholeAct/Cholec80_Action/videos/video01/00_00_Dissecting.mp4 0",
           "/path/to/cross_CholeAct/Cholec80_Action/videos/video01/00_03_Coagulating.mp4 4",
           "/path/to/cross_CholeAct/CholeCANE_Action/videos/CholeCANE_01/00_10_Idle.mp4 6"]
T50 = [{"vid": v, "source_key": str(k), "png_member": f"CholecT50/videos/{v}/{k:06d}.png"}
       for v, k in (("VID01", 0), ("VID01", 1), ("VID92", 0), ("VID15", 0))]


def manifest():
    (records, _, _), _ = _build_synthetic_v2_1()
    return [{k: str(v) for k, v in r.items()} for r in records]


def view(task, **kw):
    return build_view(manifest(), task, members=t50_members(T50), clips=action_clips(ACTIONS), **kw)


def test_each_label_points_to_its_own_media():
    assert [(r["video_id"], r["timestamp_sec"], r["media_ref"]) for r in view("triplets")] == [
        ("video01", 0, "CholecT50/videos/VID01/000000.png")]  # Black, held and extra recordings are out.
    action = {(r["video_id"], r["timestamp_sec"]): r for r in view("action")}
    assert action["video01", 3]["media_ref"] == "Cholec80_Action/videos/video01/00_03_Coagulating.mp4"
    assert action["video01", 3]["past_only_until_sec"] == 4 and action["CholeCANE_01", 10]["split"] == "ood_test"
    phase = view("phase")
    assert {r["video_id"] for r in phase} == {"video01", "video02", "video56"}
    assert all(r["media_ref"] == f"{r['video_id']}/{r['timestamp_sec']:06d}.jpg" for r in phase)


def test_extra_recordings_need_an_explicit_choice():
    assert {r["video_id"] for r in view("triplets", extra_recordings=True)} == {"video01", "VID92"}


def test_counts_never_show_sealed_classes():
    counts = view_counts(view("phase"))
    assert "classes" in counts["train"] and "classes" in counts["val"] and set(counts["test"]) == {"samples", "recordings"}


@pytest.mark.parametrize("lines", [[ACTIONS[0]] * 2, ["x.mp4 0"], [ACTIONS[0].replace("00_00", "00_60")]])
def test_wrong_action_lines_are_refused(lines):
    with pytest.raises(ValueError):
        action_clips(lines)


@pytest.mark.parametrize("task, raw", [("phase", "7"), ("cvs", "-1"), ("action", "-1"), ("triplets", "100"),
                                       ("triplets", "-1"), ("tools", "1;0"), ("tools", "2;0;0;0;0;0;0")])
def test_wrong_targets_are_refused(task, raw):
    with pytest.raises(ValueError):
        encode_target(task, raw)


def png(value):
    out = io.BytesIO()
    Image.new("RGB", (20, 10), (value,) * 3).save(out, "PNG")
    return out.getvalue()


def write_view(path, rows):
    path.write_text(rows_text(rows))
    return path


def rows_text(rows):
    import csv
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def triplet_row(second=2):
    return {"task": "triplets", "split": "train", "domain": "cholec80", "video_id": "video01", "timestamp_sec": second,
            "target": "3;7", "media": "cholect50_png", "media_ref": f"CholecT50/videos/VID01/{second:06d}.png",
            "past_only_until_sec": second}


@pytest.mark.parametrize("zipped", [True, False])
def test_triplet_windows_use_only_past_visible_images(tmp_path, zipped):
    # Second 1 is blank and second 3 is in the future.
    images = {0: 50, 1: 0, 2: 120, 3: 250}
    if zipped:
        root = tmp_path / "t50.zip"
        with zipfile.ZipFile(root, "w") as archive:
            for k, v in images.items():
                archive.writestr(f"CholecT50/videos/VID01/{k:06d}.png", png(v))
    else:
        root = tmp_path
        (root / "CholecT50/videos/VID01").mkdir(parents=True)
        for k, v in images.items():
            (root / f"CholecT50/videos/VID01/{k:06d}.png").write_bytes(png(v))
    data = TaskViewDataset(write_view(tmp_path / "v.csv", [triplet_row()]), root, "train", window=4, size=16)
    sample = data[0]
    assert sample["image"].shape == (4, 3, 16, 16) and sample["history_mask"].tolist() == [False, True, False, True]
    assert [round(float(f.max()) * 255) for f in sample["image"]] == [0, 50, 0, 120]
    assert sample["target"].nonzero().flatten().tolist() == [3, 7] and sample["window_timestamps_sec"].tolist() == [-1, 0, 1, 2]
    with pytest.raises(FileNotFoundError):
        TaskViewDataset(write_view(tmp_path / "w.csv", [triplet_row(5)]), root, "train")[0]
    with pytest.raises(ValueError, match="blank"):
        TaskViewDataset(write_view(tmp_path / "b.csv", [triplet_row(1)]), root, "train")[0]


def test_action_clips_and_the_real_task_report(tmp_path):
    av = pytest.importorskip("av")
    views = tmp_path / "views"
    views.mkdir()
    rows = [{**triplet_row(s), "task": "action", "target": "4", "media_ref": f"Cholec80_Action/videos/video01/00_0{s}_X.mp4",
             "past_only_until_sec": s + 1} for s in (1, 2)]
    write_view(views / "view_action.csv", rows)
    for r in rows:
        path = tmp_path / "act" / r["media_ref"]
        path.parent.mkdir(parents=True, exist_ok=True)
        with av.open(str(path), "w") as box:
            stream = box.add_stream("mpeg4", rate=25)
            stream.width, stream.height, stream.pix_fmt = 32, 32, "yuv420p"
            for i in range(25):
                frame = av.VideoFrame.from_image(Image.new("RGB", (32, 32), (10 * i,) * 3))
                frame.pts, frame.time_base = i, Fraction(1, 25)
                box.mux(stream.encode(frame))
            box.mux(stream.encode())
    sample = TaskViewDataset(views / "view_action.csv", tmp_path / "act", "train", window=5, size=16)[0]
    levels = sample["image"].mean(dim=(1, 2, 3))
    assert (levels.diff() > 0).all() and sample["past_only_until_sec"] == 2 and int(sample["target"]) == 4
    write_view(views / "view_triplets.csv", [triplet_row()])

    def report(**kw):
        import argparse
        return run_real_task_check.run(argparse.Namespace(**{
            "views_dir": views, "out_dir": tmp_path / "out", "cache_root": None, "cache_tars": None, "t50_media": None,
            "action_media": tmp_path / "act", "tasks": ["action", "triplets"], "window": 3, "batches": 1, **kw}))
    result = report()
    assert result["action/train"]["status"] == "REAL_DATA_VERIFIED" and result["action/train"]["samples"] == 2
    assert result["triplets/train"]["status"] == "NOT_RUN" and result["action/val"]["status"] == "BLOCKED"
    assert report(t50_media=tmp_path)["triplets/train"] == {"status": "FAILED", "labels": 1, "missing_media": 1}


def test_the_task_check_unpacks_only_current_archives(tmp_path):
    from tests.test_run_real_data_check import movie
    from scripts.extract_1fps_cache_v1 import extract_video_to_tar
    import argparse
    movie(tmp_path / "video01.mp4", 250, 0)
    tars = tmp_path / "tars"
    extract_video_to_tar(tmp_path / "video01.mp4", tars / "video01.tar", size=256)
    views = tmp_path / "views"
    views.mkdir()
    write_view(views / "view_phase.csv", [{**triplet_row(4), "task": "phase", "target": "2", "media_ref": "video01/000004.jpg"}])
    args = argparse.Namespace(views_dir=views, out_dir=tmp_path / "out", cache_root=tmp_path / "local", cache_tars=tars,
                              t50_media=None, action_media=None, tasks=["phase"], window=3, batches=1)
    assert run_real_task_check.run(args)["phase/train"]["status"] == "REAL_DATA_VERIFIED"
    (tars / "video01.tar").rename(tars / "video01.tar.stale")
    assert run_real_task_check.run(args)["phase/train"]["status"] == "FAILED"


def test_views_do_not_serve_or_store_test_rows(tmp_path, monkeypatch):
    v21, lists = tmp_path / "v21", tmp_path / "lists"
    v21.mkdir()
    import csv
    with (v21 / "manifest_multitask_v2.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_V2_COLUMNS)
        writer.writeheader()
        writer.writerows(manifest())
    (v21 / "summary_v2.json").write_text(json.dumps({"sha256": sha256_file(v21 / "manifest_multitask_v2.csv")}))
    for line in ACTIONS:
        folder = lists / line.split("/")[4] / "csvs"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "train.csv").open("a") as handle:
            handle.write(line + "\n")
    (tmp_path / "t50.csv").write_text(rows_text(T50))
    command = ["x", "--v2-1-dir", str(v21), "--t50-targets", str(tmp_path / "t50.csv"), "--action-lists", str(lists),
               "--out-dir", str(tmp_path / "out")]
    monkeypatch.setattr("sys.argv", command)
    build_task_views.main()
    for path in (tmp_path / "out").glob("view_*.csv"):
        assert "test" not in path.read_text()
    assert json.loads((tmp_path / "out" / "views_summary.json").read_text())["views"]["phase"]["test"]["samples"] == 2
    with pytest.raises(ValueError, match="sealed"):
        read_view(tmp_path / "out" / "view_phase.csv", "test")
    (v21 / "summary_v2.json").write_text("{}")
    with pytest.raises(SystemExit):
        build_task_views.main()


def test_uncalibrated_labels_do_not_supervise_cholec80_frames(tmp_path):
    pd = pytest.importorskip("pandas")
    from surgcoach.data.multitask_v2 import MultiTaskSurgicalDataset
    path = tmp_path / "m.csv"
    pd.DataFrame(manifest(), columns=MANIFEST_V2_COLUMNS).to_csv(path, index=False)
    closed = MultiTaskSurgicalDataset(path, tmp_path, "train").get_task_counts()
    opened = MultiTaskSurgicalDataset(path, tmp_path, "train", allow_uncalibrated_timing=True).get_task_counts()
    assert (closed["has_triplets"], closed["has_action"]) == (0, 0) and (opened["has_triplets"], opened["has_action"]) == (1, 2)
    assert closed["has_phase"] == opened["has_phase"] == 3
    # Labels of the CholeCANE recordings sit on their own media, so they stay.
    with pytest.raises(PermissionError, match="sealed"):
        MultiTaskSurgicalDataset(path, tmp_path, "ood_test")
    assert MultiTaskSurgicalDataset(path, tmp_path, "ood_test", unseal_test=True).get_task_counts()["has_action"] == 1


def test_only_accepted_v1_labels_reach_v2(tmp_path):
    v11, split_path, kw = release(tmp_path)
    digest = build(v11, split_path, tmp_path / "off", **kw)["candidate_sha256"]
    (tmp_path / "a.json").write_text(json.dumps(acceptance(digest)))
    accepted = build(v11, split_path, tmp_path / "on", tmp_path / "a.json", **kw)["eligible_rows"]["training"]
    splits = json.loads(split_path.read_text())
    split_of = {v: s for s, videos in splits.items() for v in videos}

    def cvs(folder):
        info, held, overlap = load_v1_1_cvs_and_holds(folder, split_of)
        records, _, _ = build_v2_manifest(
            splits_v1=splits, vid_to_split_v1=split_of, phases_by_vid={v: {} for v in split_of},
            tools_by_vid={v: {} for v in split_of}, durations_sec={v: 60 for v in split_of}, trimmed_phase_rows={},
            cvs_info=info, held_surgeries=held, excluded_overlap_keys=overlap, t50_targets=[], t50_black_keys=set(),
            c80_actions={}, cholecane_actions={}, gap_audit={"total_gap_seconds": 0, "by_action": {}, "affected_videos": []})
        return build_view(records, "cvs")
    assert cvs(v11) == []
    rows = cvs(tmp_path / "on")
    assert len(rows) == accepted > 0 and {r["split"] for r in rows} == {"train"}
