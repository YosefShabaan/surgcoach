"""The release audit must fail for a lost label, a wrong wide label, a changed image, and must not pass when parts are skipped."""
import json
import sys
import zipfile

import pytest

openpyxl = pytest.importorskip("openpyxl")
pytest.importorskip("torch")
Image = pytest.importorskip("PIL.Image")

from scripts import audit_release
from scripts.build_v1_weak_candidate import LEDGER, MANIFEST, SURGERIES, build, to_csv
from scripts.build_v2_release import MANIFEST_V2_COLUMNS
from surgcoach.data.io_safety import sha256_file
from surgcoach.data.splits import SPLIT_FILE, frozen_split_of
from surgcoach.data.task_views import COLUMNS, TASKS, VIEW_SCHEMA
from surgcoach.data.two_structures import V1_1_REQUIRED_COLUMNS

TARGET = {"phase": "0", "tools": "1;0;0;0;0;0;0", "action": "0", "triplets": "7"}


def audit(tmp_path, monkeypatch, defect):
    split_of, raw = frozen_split_of(), tmp_path / "raw"
    videos = ["video02", "video03", "video01"]
    for folder in ("Cholec80/phase_annotations", "Cholec80/tool_annotations", "Cross-CholeAct/Cholec80_Action/csvs", "Cholec80-CVS"):
        (raw / folder).mkdir(parents=True)
    for video in split_of:
        frames = 100 if video in videos else 0
        (raw / f"Cholec80/phase_annotations/{video}-phase.txt").write_text(
            "Frame\tPhase\n" + "".join(f"{i}\tPreparation\n" for i in range(frames)))
        (raw / f"Cholec80/tool_annotations/{video}-tool.txt").write_text(
            "Frame\ta\n" + "".join(f"{i}\t1\t0\t0\t0\t0\t0\t0\n" for i in range(0, frames, 25)))
    (raw / "Cross-CholeAct/Cholec80_Action/csvs/train.csv").write_text("".join(f"x/{v}/00_01_Dissecting.mp4 0\n" for v in videos))
    (raw / "Cross-CholeAct/Cholec80_Action/csvs/._train.csv").write_bytes(b"\x00\xc7\x05Mac OS X")  # Not a list.
    with zipfile.ZipFile(tmp_path / "t50.zip", "w") as archive:
        for video in videos:
            archive.writestr(f"CholecT50/labels/VID{video[5:]}.json", json.dumps({"annotations": {"1": [[7]]}}))
    book = openpyxl.Workbook()
    book.active.title = "Sheet1"
    book.active.append(["video", "two_structures"])
    book.active.append([2, 1])
    book.save(raw / "Cholec80-CVS/cholec80-CVS.xlsx")

    v11 = tmp_path / "v11"
    v11.mkdir()
    segment = {"segment_id": "s1", "video_id": "video02", "project_split": "train", "start_sec": 0, "end_sec": 3, "two_structures": 1,
               "disposition": "explicit_cvs", "clip_start_frame": "", "other_clock_issue_in_video": 0, "sheet": "Sheet1", "excel_row": 2}
    rows = [{**dict.fromkeys(V1_1_REQUIRED_COLUMNS, 0), "video_id": "video02", "frame_idx": t * 25, "timestamp_sec": t, "split": "train",
             "label": -1, "observed_grade": 1, "source_type": "explicit_cvs", "grade_origin": "explicit_cvs", "segment_id": "s1",
             "segment_end_sec": 3, "review_state": "PENDING", "visibility_assessability": "unknown", "exclusion_reason": "PENDING",
             "img_relpath": f"video02/{t:06d}.jpg"} for t in range(4)]
    (v11 / MANIFEST).write_text(to_csv(V1_1_REQUIRED_COLUMNS, rows))
    (v11 / LEDGER).write_text(to_csv(list(segment), [segment]))
    (v11 / SURGERIES).write_text("video_id,held_surgery\nvideo02,0\n")
    (v11 / "summary.json").write_text(json.dumps({"sha256": {n: sha256_file(v11 / n) for n in (MANIFEST, LEDGER, SURGERIES)}}))
    build(v11, SPLIT_FILE, tmp_path / "weak")

    views, v21, committed = tmp_path / "views", tmp_path / "v21", tmp_path / "committed"
    for folder in (views, v21, committed / "v1.1-rc1", committed / "v2.1-rc1"):
        folder.mkdir(parents=True)
    entries = {}
    for task in TASKS:
        chosen = []
        for video in videos if defect != "lost" else videos[::2]:
            for t in range(4) if task in ("phase", "tools") else [1] if task != "cvs" else []:
                native = f"CholecT50/videos/VID{video[5:]}/{t:06d}.png"
                chosen.append({"task": task, "split": split_of[video], "domain": "cholec80", "video_id": video, "timestamp_sec": t,
                               "target": TARGET[task], "media": "cholect50_png" if task == "triplets" else "cholec80_1fps_cache",
                               "media_ref": native if task == "triplets" else f"{video}/{t:06d}.jpg", "past_only_until_sec": t})
        path = views / f"view_{task}.csv"
        path.write_text(to_csv(COLUMNS, chosen))
        counts = {s: {"samples": sum(r["split"] == s for r in chosen)} for s in ("train", "val") if chosen}
        entries[task] = {"sha256": sha256_file(path), **counts}
    wide = []
    for video in videos:
        for t in range(4):
            one = int(t == 1)
            wide.append({**dict.fromkeys(MANIFEST_V2_COLUMNS, "0"), "video_id": video, "timestamp_sec": t, "frame_idx": 25 * t,
                         "split": split_of[video], "domain": "cholec80", "img_relpath": f"{video}/{t:06d}.jpg", "has_phase": 1,
                         "phase_id": 6 if defect == "wide" else 0, "has_tools": 1, "tool_vec": TARGET["tools"], "has_triplets": one,
                         "triplet_ids": "7" if one else "-1", "has_action": one, "action_id": 0 if one else -1})
    (v21 / "manifest_multitask_v2.csv").write_text(to_csv(MANIFEST_V2_COLUMNS, wide))
    for folder in (views, committed / "v2.1-rc1"):
        (folder / "views_summary.json").write_text(json.dumps({"schema": VIEW_SCHEMA, "manifest_sha256": "x", "views": entries}))
    (committed / "v2.1-rc1/summary_v2.json").write_text(json.dumps(
        {"sha256": {"manifest_multitask_v2.csv": sha256_file(v21 / "manifest_multitask_v2.csv")}}))
    (committed / "v1.1-rc1/weak_summary.json").write_text((tmp_path / "weak/weak_summary.json").read_text())

    for video in videos:
        for folder in (tmp_path / "cache" / video, tmp_path / f"media/CholecT50/videos/VID{video[5:]}"):
            folder.mkdir(parents=True)
            for t in range(4):
                Image.new("RGB", (256, 256), (200, 40 * t, 9)).save(folder / f"{t:06d}.jpg")
            digests = {p.name: sha256_file(p) for p in folder.glob("*.jpg")}
            (folder / "_cache_meta.json").write_text(json.dumps({"video_id": folder.name, "frame_sha256": digests, "blank_images": []}))
    if defect == "image":
        Image.new("RGB", (256, 256), (0, 0, 250)).save(tmp_path / "cache/video03/000002.jpg")
    monkeypatch.setattr(audit_release, "COMMITTED", committed)
    monkeypatch.setattr(sys, "argv", ["x", "--raw-root", str(raw), "--t50-zip", str(tmp_path / "t50.zip"), "--v1-1-dir", str(v11),
                                      "--weak-dir", str(tmp_path / "weak"), "--v2-1-dir", str(v21), "--views-dir", str(views),
                                      "--cache-root", str(tmp_path / "cache"), "--t50-media", str(tmp_path / "media"),
                                      "--out", str(tmp_path / "out/audit.json"), "--decode", "--workers", "1"])
    with pytest.raises(SystemExit) as stop:
        audit_release.main()
    report = json.loads((tmp_path / "out/audit.json").read_text())
    assert bool(stop.value.code) == (report["status"] == "FAILED")
    return report


def test_a_good_release_without_all_parts_is_only_partial(tmp_path, monkeypatch):
    report = audit(tmp_path, monkeypatch, None)
    assert not any(report["problems"].values())
    assert report["status"] == "PARTIAL" and report["skipped"] == ["archives", "cholect50_keys"]


@pytest.mark.parametrize("defect, problem", [("lost", "label_not_released"), ("wide", "wide_label"), ("image", "image")])
def test_each_defect_fails_the_audit(tmp_path, monkeypatch, defect, problem):
    report = audit(tmp_path, monkeypatch, defect)
    assert report["status"] == "FAILED" and report["problems"][problem] > 0
