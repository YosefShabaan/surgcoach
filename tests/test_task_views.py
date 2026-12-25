"""Single-task views: right media, sealed test, causal windows, and the V1.1 to V2.1 link."""
import argparse
import copy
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
    VIEW_SCHEMA, TaskViewDataset, action_clips, build_view, check_identity, encode_target, read_view, t50_members, verify_view, view_counts,
)
from tests.test_v2_release import _build_synthetic_v2_1
from tests.test_weak_labels import acceptance, release

SPLIT_OF = {"video01": "train", "video15": "train", "video02": "val", "video56": "test"}

ACTIONS = ["/path/to/cross_CholeAct/Cholec80_Action/videos/video01/00_00_Dissecting.mp4 0",
           "/path/to/cross_CholeAct/Cholec80_Action/videos/video01/00_03_Coagulating.mp4 4",
           "/path/to/cross_CholeAct/CholeCANE_Action/videos/CholeCANE_01/00_10_Idle.mp4 6"]
T50 = [{"vid": v, "source_key": str(k), "png_member": f"CholecT50/videos/{v}/{k:06d}.png"}
       for v, k in (("VID01", 0), ("VID01", 1), ("VID92", 0), ("VID15", 0))]


def manifest():
    (records, _, _), _ = _build_synthetic_v2_1()
    return [{k: str(v) for k, v in r.items()} for r in records]


def view(task, **kw):
    return build_view(manifest(), task, members=t50_members(T50), clips=action_clips(ACTIONS), split_of=SPLIT_OF, **kw)


def test_each_label_points_to_its_own_media():
    assert [(r["video_id"], r["timestamp_sec"], r["media_ref"]) for r in view("triplets")] == [
        ("video01", 0, "CholecT50/videos/VID01/000000.png")]  # Black, held and extra recordings are out.
    action = {(r["video_id"], r["timestamp_sec"]): r for r in view("action")}
    assert action["video01", 3]["media_ref"] == "video01/000003.jpg" and action["video01", 3]["past_only_until_sec"] == 3
    # The published clip of second 10 runs until second 12.
    cane = action["CholeCANE_01", 10]
    assert cane["media_ref"] == "CholeCANE_Action/videos/CholeCANE_01/00_10_Idle.mp4" and cane["past_only_until_sec"] == 12
    assert cane["split"] == "ood_test"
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


def write_view(folder, rows, **extra):
    """Write a view with the summary that belongs to it."""
    folder.mkdir(exist_ok=True)
    path, summary_path = folder / f"view_{rows[0]['task']}.csv", folder / "views_summary.json"
    path.write_text(rows_text(rows))
    summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {
        "schema": VIEW_SCHEMA, "manifest_sha256": "m", "views": {}}
    counts = {s: {"samples": sum(r["split"] == s for r in rows)} for s in ("train", "val")}
    summary["views"][rows[0]["task"]] = {"sha256": sha256_file(path), **counts}
    summary_path.write_text(json.dumps({**summary, **extra}))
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


def phase_row(second=4, **change):
    return {**triplet_row(second), "task": "phase", "target": "2", "media": "cholec80_1fps_cache",
            "media_ref": f"video01/{second:06d}.jpg", **change}


@pytest.mark.parametrize("change", [
    {"media_ref": "video02/000004.jpg"}, {"media_ref": "video01/000005.jpg"}, {"media_ref": "x/../video01/000004.jpg"},
    {"media_ref": "CholecT50/videos/VID01/000004.png"}, {"media": "cholect50_png"}, {"split": "val"}, {"split": "test"},
    {"video_id": "video15", "media_ref": "video15/000004.jpg"}, {"video_id": "video99", "media_ref": "video99/000004.jpg"},
    {"domain": "cholect50_extra"}, {"domain": "cholecane_tw"}, {"timestamp_sec": -1}, {"past_only_until_sec": 0}])
def test_media_of_another_recording_second_or_split_is_refused(tmp_path, change):
    check_identity(phase_row(), SPLIT_OF)
    with pytest.raises(ValueError):
        check_identity(phase_row(**change), SPLIT_OF)
    with pytest.raises((ValueError, PermissionError)):  # Correct digests do not excuse a wrong row.
        read_view(write_view(tmp_path / "v", [phase_row(2), phase_row(**change)]), "train", SPLIT_OF)


@pytest.mark.parametrize("ref", ["CholecT50/videos/VID15/000002.png", "CholecT50/videos/VID56/000002.png",
                                 "CholecT50/videos/VID92/000002.png", "video01/000002.jpg"])
def test_a_triplet_needs_the_image_of_its_own_recording(ref):
    check_identity(triplet_row(), SPLIT_OF)
    with pytest.raises(ValueError):
        check_identity({**triplet_row(), "media_ref": ref}, SPLIT_OF)
    wrong = [{**r, "png_member": "CholecT50/videos/VID15/000000.png"} if r["vid"] == "VID01" else r for r in T50]
    with pytest.raises(ValueError, match="belongs"):
        build_view(manifest(), "triplets", members=t50_members(wrong), split_of=SPLIT_OF)


def test_quarantine_and_extra_recordings_keep_their_rules():
    with pytest.raises(ValueError, match="quarantined"):
        check_identity({**triplet_row(), "video_id": "video56", "split": "test",
                        "media_ref": "CholecT50/videos/VID56/000002.png"}, SPLIT_OF)
    extra = {**triplet_row(), "domain": "cholect50_extra", "video_id": "VID92", "media_ref": "CholecT50/videos/VID92/000002.png"}
    check_identity(extra, SPLIT_OF)
    with pytest.raises(ValueError):
        check_identity({**extra, "video_id": "VID56", "media_ref": "CholecT50/videos/VID56/000002.png"}, SPLIT_OF)


def test_an_edited_view_or_summary_is_refused(tmp_path):
    path = write_view(tmp_path / "v", [phase_row()])
    assert len(read_view(path, "train", SPLIT_OF)) == 1
    good, summary = path.read_text(), json.loads((tmp_path / "v/views_summary.json").read_text())
    path.write_text(good.replace(",2,", ",3,"))
    with pytest.raises(ValueError, match="digest"):
        TaskViewDataset(path, tmp_path, "train", split_of=SPLIT_OF)
    path.write_text(good)
    moved = copy.deepcopy(summary)  # The right digest in the field of another task.
    moved["views"] = {"tools": summary["views"]["phase"], "phase": {"sha256": "0" * 64}}
    for bad in (moved, {**summary, "schema": "old"}):
        (tmp_path / "v/views_summary.json").write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            verify_view(path)


def test_the_task_check_needs_the_committed_digests(tmp_path):
    views = tmp_path / "views"
    write_view(views, [phase_row()])
    trusted = tmp_path / "trusted.json"
    trusted.write_text((views / "views_summary.json").read_text())
    write_view(views, [phase_row(target="3")])  # View and local summary were changed together.
    args = argparse.Namespace(views_dir=views, out_dir=tmp_path / "out", cache_root=None, cache_tars=None, t50_media=None, t50_tars=None,
                              tasks=["phase"], window=3, batches=1, workers=0, timeout=60, trusted_summary=trusted, split_of=SPLIT_OF)
    with pytest.raises(ValueError, match="committed"):
        run_real_task_check.run(args)


def test_cvs_views_need_an_authorization(tmp_path):
    import hashlib
    from surgcoach.data.weak_labels import CVS_CANDIDATE, candidate_rows, candidate_text, select_segments
    from tests.test_weak_labels import SPLIT, seg
    candidates = candidate_rows(select_segments([seg(end=13)], SPLIT))
    text = candidate_text(candidates)
    rows = [phase_row(r["timestamp_sec"], task="cvs", target="1") for r in candidates]
    for authorization in (None, True, "PENDING", {"synthetic": True}):
        with pytest.raises(PermissionError):
            verify_view(write_view(tmp_path / "v", rows, cvs_authorization=authorization))
    record = {"acceptance": acceptance(hashlib.sha256(text.encode()).hexdigest())}
    path = write_view(tmp_path / "v", rows, cvs_authorization=record)
    (tmp_path / "v" / CVS_CANDIDATE).write_text(text)
    verify_view(path)
    summary = json.loads((tmp_path / "v/views_summary.json").read_text())
    del summary["views"]["cvs"]["train"]  # A missing count must not switch the check off.
    (tmp_path / "v/views_summary.json").write_text(json.dumps(summary))
    with pytest.raises(ValueError, match="number of rows"):
        verify_view(path)


def test_extra_recordings_need_the_switch_when_served(tmp_path):
    row = {**triplet_row(), "domain": "cholect50_extra", "video_id": "VID92", "media_ref": "CholecT50/videos/VID92/000002.png"}
    with pytest.raises(PermissionError, match="owner"):
        verify_view(write_view(tmp_path / "v", [row], extra_recordings=False))
    verify_view(write_view(tmp_path / "v", [row], extra_recordings=True))


class Slow:
    """A dataset whose reader process never answers, but which works in this process."""

    def __len__(self):
        return 4

    def __getitem__(self, index):
        import time
        from torch.utils.data import get_worker_info
        if get_worker_info() is not None:
            time.sleep(600)
        return {"image": torch.rand(2, 3, 4, 4), "history_mask": torch.ones(2, dtype=torch.bool), "target": 1,
                "window_timestamps_sec": torch.tensor([index, index + 1]), "timestamp_sec": index + 1}


def test_a_stuck_worker_is_stopped_and_reported():
    from scripts.run_real_data_check import check_loader
    assert check_loader(Slow(), label_key="target", batches=1, workers=0)["workers"] == 0
    result = check_loader(Slow(), label_key="target", batches=1, workers=1, timeout=5)
    assert (result["workers"], result["worker_failure"], result["samples"]) == (0, "RuntimeError", 4)
    import multiprocessing
    assert not multiprocessing.active_children()


class Stuck(Slow):
    def __getitem__(self, index):
        import time
        time.sleep(600)


@pytest.mark.skipif(not hasattr(__import__("signal"), "SIGALRM"), reason="No timer on this system")
def test_a_stuck_read_in_this_process_ends_too():
    from scripts.run_real_data_check import check_loader
    with pytest.raises(TimeoutError):
        check_loader(Stuck(), label_key="target", batches=1, workers=0, timeout=1)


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
    data = TaskViewDataset(write_view(tmp_path / "v", [triplet_row()]), root, "train", window=4, size=16, split_of=SPLIT_OF)
    sample = data[0]
    assert sample["image"].shape == (4, 3, 16, 16) and sample["history_mask"].tolist() == [False, True, False, True]
    assert [round(float(f.max()) * 255) for f in sample["image"]] == [0, 50, 0, 120]
    assert sample["target"].nonzero().flatten().tolist() == [3, 7] and sample["window_timestamps_sec"].tolist() == [-1, 0, 1, 2]
    with pytest.raises(FileNotFoundError):
        TaskViewDataset(write_view(tmp_path / "w", [triplet_row(5)]), root, "train", split_of=SPLIT_OF)[0]
    with pytest.raises(ValueError, match="blank"):
        TaskViewDataset(write_view(tmp_path / "b", [triplet_row(1)]), root, "train", split_of=SPLIT_OF)[0]


def test_the_task_check_unpacks_only_current_archives(tmp_path):
    from tests.test_run_real_data_check import movie
    from scripts.extract_1fps_cache_v1 import extract_video_to_tar
    movie(tmp_path / "video01.mp4", 250, 0)
    tars = tmp_path / "tars"
    extract_video_to_tar(tmp_path / "video01.mp4", tars / "video01.tar", size=256)
    views = tmp_path / "views"
    write_view(views, [phase_row(4)])
    args = argparse.Namespace(views_dir=views, out_dir=tmp_path / "out", cache_root=tmp_path / "local", cache_tars=tars,
                              t50_media=None, t50_tars=None, tasks=["phase", "triplets"], window=3, batches=1, workers=0, timeout=60,
                              trusted_summary=views / "views_summary.json", split_of=SPLIT_OF)
    write_view(views, [triplet_row()])
    result = run_real_task_check.run(args)
    assert result["phase/train"]["status"] == "REAL_DATA_VERIFIED" and result["phase/val"]["status"] == "BLOCKED"
    assert result["triplets/train"]["status"] == "NOT_RUN"
    args.t50_media = tmp_path
    assert run_real_task_check.run(args)["triplets/train"] == {
        "status": "FAILED", "labels": 1, "identities_checked": 1, "missing_media": 1}
    (tars / "video01.tar").rename(tars / "video01.tar.stale")
    assert run_real_task_check.run(args)["phase/train"]["status"] == "FAILED"


def test_views_do_not_serve_or_store_test_rows(tmp_path):
    v21, lists = tmp_path / "v21", tmp_path / "lists"
    without_cvs = [{**r, "has_cvs": "0", "two_structures": "-1"} for r in manifest()]
    v21.mkdir()
    import csv
    with (v21 / "manifest_multitask_v2.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_V2_COLUMNS)
        writer.writeheader()
        writer.writerows(without_cvs)
    split_file = tmp_path / "splits.json"
    split_file.write_text(json.dumps({"train": ["video01", "video15"], "val": ["video02"], "test": ["video56"]}))
    digest = sha256_file(v21 / "manifest_multitask_v2.csv")
    good = {"release": "x", "v1_splits_sha256": sha256_file(split_file), "sha256": {"manifest_multitask_v2.csv": digest},
            "cvs_authorization": None}
    (v21 / "summary_v2.json").write_text(json.dumps(good))
    for line in ACTIONS:
        folder = lists / line.split("/")[4] / "csvs"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "train.csv").open("a") as handle:
            handle.write(line + "\n")
    (tmp_path / "t50.csv").write_text(rows_text(T50))
    args = argparse.Namespace(v2_1_dir=v21, t50_targets=tmp_path / "t50.csv", action_lists=lists, out_dir=tmp_path / "out",
                              extra_recordings=False, split_file=split_file, split_sha256=sha256_file(split_file))
    build_task_views.run(args)
    for path in (tmp_path / "out").glob("view_*.csv"):
        assert "test" not in path.read_text()
    assert json.loads((tmp_path / "out" / "views_summary.json").read_text())["views"]["phase"]["test"]["samples"] == 2
    with pytest.raises(ValueError, match="sealed"):
        read_view(tmp_path / "out" / "view_phase.csv", "test")
    # The digest must be in its own field. Somewhere else in the summary does not count.
    for bad in ({**good, "sha256": {"manifest_multitask_v2.csv": "0" * 64, "other": digest}},
                {**good, "v1_splits_sha256": "0" * 64}):
        (v21 / "summary_v2.json").write_text(json.dumps(bad))
        with pytest.raises(SystemExit):
            build_task_views.run(args)


def test_uncalibrated_labels_do_not_supervise_cholec80_frames(tmp_path):
    pd = pytest.importorskip("pandas")
    from surgcoach.data.multitask_v2 import MultiTaskSurgicalDataset
    path = tmp_path / "m.csv"
    pd.DataFrame(manifest(), columns=MANIFEST_V2_COLUMNS).to_csv(path, index=False)
    splits = tmp_path / "splits.json"
    splits.write_text(json.dumps({"train": ["video01", "video15"], "val": ["video02"], "test": ["video56"]}))
    with pytest.raises(ValueError, match="drift"):  # Without another split file, the frozen one is used.
        MultiTaskSurgicalDataset(path, tmp_path, "train", verify_release=False)
    closed = MultiTaskSurgicalDataset(path, tmp_path, "train", verify_release=False, splits_v1_json=splits).get_task_counts()
    opened = MultiTaskSurgicalDataset(path, tmp_path, "train", allow_uncalibrated_timing=True, verify_release=False, splits_v1_json=splits).get_task_counts()
    assert (closed["has_triplets"], closed["has_action"]) == (0, 2) and (opened["has_triplets"], opened["has_action"]) == (1, 2)
    assert closed["has_phase"] == opened["has_phase"] == 3
    # Labels of the CholeCANE recordings sit on their own media, so they stay.
    with pytest.raises(PermissionError, match="sealed"):
        MultiTaskSurgicalDataset(path, tmp_path, "ood_test")
    assert MultiTaskSurgicalDataset(path, tmp_path, "ood_test", unseal_test=True, verify_release=False, splits_v1_json=splits).get_task_counts()["has_action"] == 1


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
        return build_view(records, "cvs", split_of=split_of)
    assert cvs(v11) == []
    rows = cvs(tmp_path / "on")
    assert len(rows) == accepted > 0 and {r["split"] for r in rows} == {"train"}


@pytest.mark.parametrize("edit", [
    {"target_valid": "1", "label": "1"},  # The case the independent review found: still PENDING, not eligible.
    {"target_valid": "1", "label": "1", "training_eligible": "1", "review_state": "SOURCE_WEAK_POLICY_ACCEPTED",
     "exclusion_reason": ""},  # Every field agrees, but nobody accepted it.
    {"label": "1"}, {"training_eligible": "1"}])
def test_an_edited_inactive_row_never_reaches_v2(tmp_path, edit):
    import csv
    v11, split_path, _ = release(tmp_path)
    split_of = {v: s for s, videos in json.loads(split_path.read_text()).items() for v in videos}
    load_v1_1_cvs_and_holds(v11, split_of)
    path = v11 / "manifest_two_structures_v1.csv"
    rows = list(csv.DictReader(path.open()))
    rows[0].update(edit)
    path.write_text(rows_text(rows))
    with pytest.raises(ValueError):
        load_v1_1_cvs_and_holds(v11, split_of)
    summary = json.loads((v11 / "summary.json").read_text())  # A refreshed digest does not help.
    summary["sha256"]["manifest_two_structures_v1.csv"] = sha256_file(path)
    (v11 / "summary.json").write_text(json.dumps(summary))
    with pytest.raises(ValueError, match="no acceptance record"):
        load_v1_1_cvs_and_holds(v11, split_of)
