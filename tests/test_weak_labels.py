import copy
import hashlib
import json

import pytest

from scripts.build_v1_weak_candidate import LEDGER, MANIFEST, SURGERIES, build, read_csv, to_csv
from surgcoach.data.io_safety import sha256_file
from surgcoach.data.two_structures import V1_1_REQUIRED_COLUMNS
from surgcoach.data.weak_labels import (
    candidate_text,
    POLICY, activate, anchors, candidate_rows, check_acceptance, policy_sha256, select_segments, summarize,
)

SPLIT = {"video01": "train", "video02": "val", "video03": "test"}


def seg(name="s1", video="video01", start=10, end=20, grade=1, disposition=None, clip="", issue=0):
    return {"segment_id": name, "video_id": video, "project_split": SPLIT[video], "start_sec": start, "end_sec": end,
            "two_structures": grade, "disposition": disposition or ("explicit_cvs" if grade else "explicit_zero"),
            "clip_start_frame": clip, "other_clock_issue_in_video": issue}


def status(**kw):
    row = select_segments([seg(**kw)], SPLIT)[0]
    return row["status"], row["reason"]


@pytest.mark.parametrize("clip, last, removed", [
    ("", 20, 0), (501, 20, 0), (500, 19, 1), (476, 19, 1), (475, 18, 2), (250, 9, 11), (100, 9, 11)])
def test_the_last_anchor_is_before_the_first_clipping_frame(clip, last, removed):
    seconds, cut = anchors(seg(clip=clip))
    assert (seconds.stop - 1, cut) == (last, removed)
    assert clip == "" or all(s * 25 < clip for s in seconds)


def test_each_segment_gets_one_status():
    assert status() == ("candidate", "")
    assert status(grade=0) == ("candidate", "")
    assert status(issue=1) == ("review", "other_clock_issue_in_recording")
    assert status(end=12) == ("review", "shorter_than_min_seconds")
    assert status(end=13) == ("candidate", "")
    assert status(clip=300) == ("review", "shorter_than_min_seconds")
    assert status(disposition="excluded_overlap") == ("review", "overlapping_segment")
    for name in ("surgery_hold", "invalid_clock", "all_zero_skipped"):
        assert status(disposition=name) == ("excluded", name)
    assert status(video="video03") == ("sealed", "test_split")


def test_test_grades_never_leave_the_ledger():
    rows = select_segments([seg(video="video03", grade=2), seg("s2")], SPLIT)
    assert rows[0]["grade"] == "" and "2" not in json.dumps(summarize(rows)["support"]["val/2"]["segments"])
    assert {r["split"] for r in candidate_rows(rows)} == {"train"}


@pytest.mark.parametrize("change", [
    {"project_split": "val"}, {"two_structures": 3}, {"disposition": "explicit_zero"}])
def test_inconsistent_ledger_rows_are_refused(change):
    with pytest.raises(ValueError):
        select_segments([{**seg(), **change}], SPLIT)


def test_shared_seconds_and_repeated_ids_are_refused():
    with pytest.raises(ValueError, match="share"):
        candidate_rows(select_segments([seg(), seg("s2", start=20, end=30)], SPLIT))
    with pytest.raises(ValueError, match="unique"):
        select_segments([seg(), seg(start=30, end=40)], SPLIT)


def acceptance(sha="c", **change):
    return {"policy_id": POLICY["policy_id"], "policy_sha256": policy_sha256(), "candidate_sha256": sha,
            "uses": ["training"], "accepted_by": "synthetic owner", "accepted_on": "2026-01-01", **change}


@pytest.mark.parametrize("change", [
    {"policy_sha256": "x"}, {"policy_id": "x"}, {"candidate_sha256": "other"}, {"uses": []}, {"uses": ["test"]},
    {"uses": "training"}, {"uses": ["training", "training"]}, {"accepted_by": " "}, {"accepted_on": "soon"}, {"extra": 1}])
def test_an_acceptance_for_something_else_is_refused(change):
    assert check_acceptance(acceptance(), "c") == {"training"}
    with pytest.raises(ValueError):
        check_acceptance(acceptance(**change), "c")
    with pytest.raises(ValueError):
        check_acceptance({k: v for k, v in acceptance().items() if k != "accepted_by"}, "c")


def release(tmp_path):
    ledger = [seg(end=13), seg("s2", "video02", 5, 8, 2), seg("s3", "video01", 40, 44, 0), seg("s4", "video03", 1, 9, 2),
              seg("s5", "video01", 60, 70, disposition="excluded_overlap")]
    rows = []
    for s in ledger:
        if s["disposition"] == "excluded_overlap":
            continue
        for t in range(s["start_sec"], s["end_sec"] + 1):
            rows.append({"video_id": s["video_id"], "frame_idx": t * 25, "timestamp_sec": t, "split": s["project_split"],
                         "label": -1, "observed_grade": s["two_structures"], "source_type": s["disposition"],
                         "grade_origin": s["disposition"], "segment_id": s["segment_id"], "segment_start_sec": s["start_sec"],
                         "segment_end_sec": s["end_sec"], "review_state": "PENDING", "visibility_assessability": "unknown",
                         "exclusion_reason": "PENDING", "target_valid": 0, "training_eligible": 0, "evaluation_eligible": 0,
                         "img_relpath": f"{s['video_id']}/{t:06d}.jpg"})
    folder = tmp_path / "v11"
    folder.mkdir()
    (folder / MANIFEST).write_text(to_csv(V1_1_REQUIRED_COLUMNS, rows))
    (folder / LEDGER).write_text(to_csv(list(seg()), ledger))
    (folder / SURGERIES).write_text("video_id,held_surgery\nvideo01,0\nvideo02,0\nvideo03,0\n")
    names = (MANIFEST, LEDGER, SURGERIES)
    (folder / "summary.json").write_text(json.dumps({"sha256": {n: sha256_file(folder / n) for n in names}}))
    split = tmp_path / "splits.json"
    split.write_text(json.dumps({"train": ["video01"], "val": ["video02"], "test": ["video03"]}))
    return folder, split, {"split_sha256": sha256_file(split)}


def test_the_candidate_is_inactive_and_repeatable(tmp_path):
    folder, split, kw = release(tmp_path)
    first = build(folder, split, tmp_path / "a", **kw)
    second = build(folder, split, tmp_path / "b", **kw)
    assert first == second and not first["active"] and not (tmp_path / "a" / MANIFEST).exists()
    assert first["candidate_rows"] == 4 + 4 + 5
    assert {r["active"] for r in read_csv(tmp_path / "a" / "weak_candidate_rows.csv")} == {"0"}
    worklist = read_csv(tmp_path / "a" / "review_worklist.csv")
    assert [r["segment_id"] for r in worklist] == ["s5"] and "grade" not in worklist[0]


def test_only_the_accepted_use_becomes_eligible(tmp_path):
    folder, split, kw = release(tmp_path)
    sha = build(folder, split, tmp_path / "a", **kw)["candidate_sha256"]
    record = tmp_path / "ok.json"
    record.write_text(json.dumps(acceptance(sha)))
    assert build(folder, split, tmp_path / "c", record, **kw)["eligible_rows"] == {"training": 9, "validation": 0}
    rows = read_csv(tmp_path / "c" / MANIFEST)
    assert {(r["split"], r["label"]) for r in rows if r["target_valid"] == "1"} == {("train", "1"), ("train", "0")}
    assert all(r["label"] == "-1" for r in rows if r["target_valid"] == "0")
    with pytest.raises(ValueError, match="empty folder"):
        build(folder, split, tmp_path / "a", record, **kw)
    assert not (tmp_path / "a" / MANIFEST).exists()
    record.write_text(json.dumps(acceptance("0" * 64)))
    with pytest.raises(ValueError, match="another candidate"):
        build(folder, split, tmp_path / "d", record, **kw)
    assert not (tmp_path / "d").exists()


def test_a_changed_release_or_split_is_refused(tmp_path):
    folder, split, kw = release(tmp_path)
    with pytest.raises(ValueError, match="frozen split"):
        build(folder, split, tmp_path / "a")
    (folder / LEDGER).write_text((folder / LEDGER).read_text() + "\n")
    with pytest.raises(ValueError, match="does not match"):
        build(folder, split, tmp_path / "a", **kw)


def test_activation_checks_the_manifest(tmp_path):
    folder, split, kw = release(tmp_path)
    manifest = read_csv(folder / MANIFEST)
    rows = candidate_rows(select_segments(read_csv(folder / LEDGER), SPLIT))
    accept = acceptance(hashlib.sha256(candidate_text(rows).encode()).hexdigest(), uses=["training", "validation"])
    assert sum(int(r["evaluation_eligible"]) for r in activate(manifest, rows, accept)) == 4
    with pytest.raises(ValueError, match="needs exactly"):
        activate(manifest, rows, frozenset({"training"}))
    with pytest.raises(ValueError, match="another candidate"):
        activate(manifest, rows[1:], accept)
    with pytest.raises(ValueError, match="missing"):
        activate(manifest[1:], rows, accept)
    for field, value, message in (("observed_grade", "2", "disagrees"), ("target_valid", "1", "already")):
        changed = copy.deepcopy(manifest)
        changed[0][field] = value
        with pytest.raises(ValueError, match=message):
            activate(changed, rows, accept)


@pytest.mark.parametrize("change, message", [
    (lambda d: d.iloc[[0, *range(len(d))]], "Duplicate"),
    (lambda d: d.assign(frame_idx=d.frame_idx + 1), "frame_idx"),
    (lambda d: d.assign(training_eligible=1), "marked eligible"),
    (lambda d: d.assign(evaluation_eligible=d.training_eligible), "does not match the split"),
    (lambda d: d.assign(video_id=d.video_id.where(d.split != "train", "video15")).drop_duplicates(
        ["video_id", "timestamp_sec"]), "held surgery"),
])
def test_the_dataset_validator_refuses_wrong_rows(tmp_path, change, message):
    pd = pytest.importorskip("pandas")
    from surgcoach.data.two_structures import validate_manifest_df
    v11, split, kw = release(tmp_path)
    digest = build(v11, split, tmp_path / "off", **kw)["candidate_sha256"]
    path = tmp_path / "accept.json"
    path.write_text(json.dumps(acceptance(digest)))
    build(v11, split, tmp_path / "on", path, **kw)
    frame = pd.read_csv(tmp_path / "on" / "manifest_two_structures_v1.csv", dtype={"exclusion_reason": str})
    validate_manifest_df(frame)
    with pytest.raises(ValueError, match=message):
        validate_manifest_df(change(frame))


def test_id_only_approvals_are_refused(tmp_path):
    from scripts.build_v1_release import build_v1_1_release
    with pytest.raises(ValueError, match="ID-only"):
        build_v1_1_release(raw_root=tmp_path, splits_v1_path=tmp_path / "s.json", out_dir=tmp_path / "o",
                           approved_segments_csv=tmp_path / "a.csv")


def test_a_test_dataset_needs_an_explicit_unseal(tmp_path):
    from surgcoach.data.two_structures import TwoStructuresDataset
    folder, split, _ = release(tmp_path)
    with pytest.raises(PermissionError, match="sealed"):
        TwoStructuresDataset(folder / MANIFEST, tmp_path, "test", require_eligible=False)
    assert len(TwoStructuresDataset(folder / MANIFEST, tmp_path, "test", require_eligible=False, unseal_test=True, splits_v1_json=split)) == 9


def test_an_active_release_is_checked_to_its_source(tmp_path):
    from surgcoach.data.weak_labels import verify_activation
    rows_text = lambda rows: to_csv(list(rows[0]), rows)
    v11, split_path, kw = release(tmp_path)
    split_of = {v: s for s, videos in json.loads(split_path.read_text()).items() for v in videos}
    digest = build(v11, split_path, tmp_path / "off", **kw)["candidate_sha256"]
    (tmp_path / "a.json").write_text(json.dumps(acceptance(digest)))
    on = tmp_path / "on"
    build(v11, split_path, on, tmp_path / "a.json", **kw)
    manifest = on / "manifest_two_structures_v1.csv"
    assert verify_activation(manifest, split_of)["candidate_sha256"] == digest
    keep = {p.name: p.read_text() for p in on.iterdir()}

    def refresh():
        summary = json.loads((on / "weak_summary.json").read_text())
        summary["output_sha256"] = {n: sha256_file(on / n) for n in summary["output_sha256"]}
        (on / "weak_summary.json").write_text(json.dumps(summary))

    def rows_edit(name, change):
        rows = read_csv(on / name)
        change(rows)
        (on / name).write_text(rows_text(rows))

    def regrade(rows):  # Change one accepted second to another grade, in every field.
        row = next(r for r in rows if r["label"] == "1")
        row.update(label="2", observed_grade="2")

    def open_validation(rows):  # Only training was accepted.
        row = next(r for r in rows if r["split"] == "val")
        row.update(target_valid="1", label=row["observed_grade"], evaluation_eligible="1", exclusion_reason="",
                   review_state="SOURCE_WEAK_POLICY_ACCEPTED")

    def drop(rows):
        next(r for r in rows if r["target_valid"] == "1").update(target_valid="0", label="-1", training_eligible="0")

    cases = [("manifest_two_structures_v1.csv", regrade), ("manifest_two_structures_v1.csv", open_validation),
             ("manifest_two_structures_v1.csv", drop),
             ("segment_ledger_v1_1.csv", lambda rows: rows[0].update(end_sec="12")),
             ("surgery_decisions_v1_1.csv", lambda rows: rows[0].update(held_surgery="1"))]
    for name, change in cases:
        rows_edit(name, change)
        with pytest.raises(ValueError):
            verify_activation(manifest, split_of)
        refresh()  # The editor also refreshes the digests.
        with pytest.raises(ValueError):
            verify_activation(manifest, split_of)
        for file, text in keep.items():
            (on / file).write_text(text)
    weak = json.loads(keep["weak_summary.json"])
    for bad in ({**weak, "active": False}, {**weak, "acceptance": acceptance("0" * 64)}):
        (on / "weak_summary.json").write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            verify_activation(manifest, split_of)


def test_a_manifest_without_eligibility_or_with_repeated_columns_is_refused(tmp_path):
    pytest.importorskip("pandas")
    from surgcoach.data.two_structures import V1_0_REQUIRED_COLUMNS, TwoStructuresDataset
    folder, split, _ = release(tmp_path)
    rows = [r for r in read_csv(folder / MANIFEST)]
    old = folder / "old.csv"
    old.write_text(to_csv(V1_0_REQUIRED_COLUMNS, [{**{c: r[c] for c in V1_0_REQUIRED_COLUMNS}, "label": r["observed_grade"]} for r in rows]))
    for legacy in (False, True):  # The flag alone does not open another file than the frozen V1.0 one.
        with pytest.raises(PermissionError, match="eligibility"):
            TwoStructuresDataset(old, tmp_path, "train", splits_v1_json=split, allow_legacy_v1_0=legacy)
    lines = (folder / MANIFEST).read_text().splitlines()
    (folder / MANIFEST).write_text("\n".join([lines[0] + ",target_valid", *(line + ",0" for line in lines[1:])]) + "\n")
    with pytest.raises(ValueError, match="repeated"):
        TwoStructuresDataset(folder / MANIFEST, tmp_path, "train", splits_v1_json=split)


@pytest.mark.parametrize("change", ["none", "truthy", "other_file", "no_file", "grade", "extra", "validation", "missing"])
def test_later_files_carry_only_the_accepted_rows(tmp_path, change):
    from surgcoach.data.weak_labels import CVS_CANDIDATE, verify_cvs_rows
    candidates = candidate_rows(select_segments([seg(end=13), seg("s2", "video02", 5, 9, 2)], SPLIT))
    text = candidate_text(candidates)
    (tmp_path / CVS_CANDIDATE).write_text(text)
    record = {"acceptance": acceptance(hashlib.sha256(text.encode()).hexdigest())}
    rows = {(r["video_id"], r["timestamp_sec"], r["weak_label"], r["split"]) for r in candidates if r["split"] == "train"}
    verify_cvs_rows(rows, tmp_path, record)
    verify_cvs_rows([], tmp_path, None)  # No target needs no record.
    first = min(rows)
    if change in ("none", "truthy"):
        record = None if change == "none" else "PENDING, not accepted"
    elif change == "other_file":
        (tmp_path / CVS_CANDIDATE).write_text(text.replace(",1,source", ",2,source"))
    elif change == "no_file":
        (tmp_path / CVS_CANDIDATE).unlink()
    elif change == "grade":
        rows = rows - {first} | {(first[0], first[1], 2, first[3])}
    elif change == "extra":
        rows.add(("video01", 50, 1, "train"))
    elif change == "validation":
        rows.add(("video02", 5, 2, "val"))
    else:
        rows.remove(first)
    with pytest.raises((ValueError, PermissionError)):
        verify_cvs_rows(rows, tmp_path, record)
