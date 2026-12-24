"""Weak supervision candidate for Two Structures (policy A with C).

Option A keeps the published segment grades as weak labels after conservative filters.
Option C sends doubtful segments to a person. Nothing here is a clinical decision, and the
grade never becomes frame-level truth: each second inherits the grade of its segment.

The candidate is inactive. ``activate`` needs an acceptance record that names this exact
policy and this exact candidate file. Python cannot prove who wrote the record, so the
project lead must control where it is kept.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
import csv
import datetime
import hashlib
import io
import json
from pathlib import Path

from surgcoach.data.io_safety import sha256_file
from surgcoach.data.splits import frozen_split_of
from surgcoach.data.two_structures import ACCEPTED_REVIEW_STATE, HELD_SURGERIES, active_row_problem, check_header

FPS = 25
MIN_SECONDS = 3
GRADES = (0, 1, 2)
USE_BY_SPLIT = {"train": "training", "val": "validation"}  # Test is sealed and has no use.
MANIFEST, LEDGER, SURGERIES = "manifest_two_structures_v1.csv", "segment_ledger_v1_1.csv", "surgery_decisions_v1_1.csv"
POLICY = {
    "policy_id": "two-structures-source-weak/1",
    "label": "published segment grade, inherited by each second",
    "label_source": "source_team_weak",
    "pending_dispositions": ["explicit_cvs", "explicit_zero"],
    "sampling": f"one anchor per second at frame second*{FPS}",
    "stop": "earlier of the source end second and the last anchor before the first ClippingCutting frame",
    "min_seconds": MIN_SECONDS,
    "min_seconds_applies_to": "source interval length, and anchors left after the clipping rule",
    "review_if": ["other_clock_issue_in_recording", "shorter_than_min_seconds", "overlapping_segment"],
    "never_used": ["background", "all_zero_skipped", "held_operation", "invalid_clock", "test_split"],
    "visibility": "unknown",
}
ACCEPTANCE_FIELDS = frozenset({"policy_id", "policy_sha256", "candidate_sha256", "uses", "accepted_by", "accepted_on"})
SEGMENT_COLUMNS = (
    "segment_id", "video_id", "split", "status", "reason", "grade", "start_sec", "stop_sec_exclusive",
    "seconds", "seconds_removed_at_clipping",
)
CANDIDATE_COLUMNS = (
    "video_id", "frame_idx", "timestamp_sec", "split", "weak_label", "label_source", "segment_id",
    "segment_seconds", "visibility_assessability", "policy_id", "active", "img_relpath",
)


def policy_sha256() -> str:
    return hashlib.sha256(json.dumps(POLICY, sort_keys=True).encode()).hexdigest()


def anchors(segment: Mapping[str, object]) -> tuple[range, int]:
    """Return the seconds used and how many the clipping rule removed."""
    start, end = int(segment["start_sec"]), int(segment["end_sec"])
    stop = end + 1
    clip = segment["clip_start_frame"]
    if clip not in ("", None):
        # The first anchor at or after the clip frame is ceil(clip / FPS).
        stop = min(stop, -(-int(float(clip)) // FPS))
    stop = max(stop, start)
    return range(start, stop), end + 1 - stop


def select_segments(ledger: Iterable[Mapping[str, object]], split_of: Mapping[str, str]) -> list[dict[str, object]]:
    """Give every ledger segment one status: candidate, review, excluded or sealed."""
    rows = []
    for seg in ledger:
        video, split = str(seg["video_id"]), str(seg["project_split"])
        if split_of.get(video) != split:
            raise ValueError("A ledger row disagrees with the frozen split")
        disposition = str(seg["disposition"])
        row = {name: "" for name in SEGMENT_COLUMNS}
        row.update(segment_id=str(seg["segment_id"]), video_id=video, split=split)
        if split not in USE_BY_SPLIT:
            row.update(status="sealed", reason="test_split")
        elif disposition == "excluded_overlap":
            row.update(status="review", reason="overlapping_segment")
        elif disposition not in POLICY["pending_dispositions"]:
            row.update(status="excluded", reason=disposition)
        else:
            grade = int(seg["two_structures"])
            if grade not in GRADES or (disposition == "explicit_zero") != (grade == 0):
                raise ValueError("A pending segment has an unexpected grade")
            seconds, removed = anchors(seg)
            row.update(status="candidate", grade=grade, start_sec=seconds.start, stop_sec_exclusive=seconds.stop,
                       seconds=len(seconds), seconds_removed_at_clipping=removed)
            if int(seg["other_clock_issue_in_video"]):
                row.update(status="review", reason="other_clock_issue_in_recording")
            elif int(seg["end_sec"]) - int(seg["start_sec"]) < MIN_SECONDS or len(seconds) < MIN_SECONDS:
                row.update(status="review", reason="shorter_than_min_seconds")
        rows.append(row)
    if len({r["segment_id"] for r in rows}) != len(rows):
        raise ValueError("Segment identifiers must be unique")
    return rows


def candidate_rows(segments: Iterable[Mapping[str, object]]) -> list[dict[str, object]]:
    """Expand candidate segments to one inactive row per second."""
    rows, seen = [], set()
    for seg in segments:
        if seg["status"] != "candidate":
            continue
        for second in range(int(seg["start_sec"]), int(seg["stop_sec_exclusive"])):
            key = (seg["video_id"], second)
            if key in seen:
                raise ValueError("Two candidate segments share a second")
            seen.add(key)
            rows.append({
                "video_id": seg["video_id"], "frame_idx": second * FPS, "timestamp_sec": second, "split": seg["split"],
                "weak_label": seg["grade"], "label_source": POLICY["label_source"], "segment_id": seg["segment_id"],
                "segment_seconds": seg["seconds"], "visibility_assessability": "unknown",
                "policy_id": POLICY["policy_id"], "active": 0, "img_relpath": f"{seg['video_id']}/{second:06d}.jpg",
            })
    return sorted(rows, key=lambda r: (r["split"], r["video_id"], r["timestamp_sec"]))


def candidate_text(rows: Iterable[Mapping[str, object]]) -> str:
    """The exact content of the candidate file. Its SHA-256 is what an acceptance names."""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=CANDIDATE_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def summarize(segments: Iterable[Mapping[str, object]]) -> dict[str, object]:
    """Aggregate support. Test rows are counted without any grade.

    Exclusion reasons are left out: with the published totals they would reveal test counts.
    """
    segments = list(segments)
    support = {}
    for split in USE_BY_SPLIT:
        for grade in GRADES:
            chosen = [s for s in segments if s["status"] == "candidate" and s["split"] == split and s["grade"] == grade]
            support[f"{split}/{grade}"] = {
                "segments": len(chosen), "operations": len({s["video_id"] for s in chosen}),
                "seconds": sum(int(s["seconds"]) for s in chosen),
            }
    return {
        "policy": POLICY, "policy_sha256": policy_sha256(), "active": False,
        "segments": dict(sorted(Counter(f"{s['split']}/{s['status']}" + (f"/{s['reason']}" if s["status"] == "review" else "")
                                        for s in segments).items())),
        "support": support,
    }


def check_acceptance(record: Mapping[str, object], candidate_sha256: str) -> frozenset[str]:
    """Return the accepted uses, or raise when the record is not for this policy and file."""
    if not isinstance(record, Mapping) or set(record) != ACCEPTANCE_FIELDS:
        raise ValueError(f"An acceptance record needs exactly these fields: {sorted(ACCEPTANCE_FIELDS)}")
    if (record["policy_id"], record["policy_sha256"]) != (POLICY["policy_id"], policy_sha256()):
        raise ValueError("The acceptance names another policy")
    if record["candidate_sha256"] != candidate_sha256:
        raise ValueError("The acceptance names another candidate file")
    uses = record["uses"]
    if not isinstance(uses, list) or not uses or len(set(uses)) != len(uses) or not set(uses) <= set(USE_BY_SPLIT.values()):
        raise ValueError("Uses must be a list of training, validation or both")
    if not isinstance(record["accepted_by"], str) or not record["accepted_by"].strip():
        raise ValueError("The acceptance must name a person")
    try:
        datetime.date.fromisoformat(str(record["accepted_on"]))
    except ValueError:
        raise ValueError("accepted_on must be a date such as 2026-12-31") from None
    return frozenset(uses)


def activate(manifest: Iterable[Mapping[str, str]], candidates: Iterable[Mapping[str, object]],
             record: Mapping[str, object]) -> list[dict[str, object]]:
    """Return the V1.1 manifest with only the accepted candidate seconds made eligible."""
    candidates = list(candidates)
    uses = check_acceptance(record, hashlib.sha256(candidate_text(candidates).encode()).hexdigest())
    chosen = {(str(r["video_id"]), int(r["timestamp_sec"])): r for r in candidates if USE_BY_SPLIT[str(r["split"])] in uses}
    rows, used = [], set()
    for source in manifest:
        row = dict(source)
        if int(row["target_valid"]) or int(row["training_eligible"]) or int(row["evaluation_eligible"]):
            raise ValueError("The input manifest already holds eligible rows")
        key = (row["video_id"], int(row["timestamp_sec"]))
        if key in chosen:
            pick = chosen[key]
            if (row["segment_id"], int(row["observed_grade"]), row["split"]) != (
                    pick["segment_id"], int(pick["weak_label"]), pick["split"]):
                raise ValueError("A candidate row disagrees with the manifest")
            row.update(label=pick["weak_label"], target_valid=1, training_eligible=int(row["split"] == "train"),
                       evaluation_eligible=int(row["split"] == "val"), review_state=ACCEPTED_REVIEW_STATE,
                       exclusion_reason="")
            used.add(key)
        rows.append(row)
    if used != set(chosen):
        raise ValueError("A candidate second is missing from the manifest")
    return rows


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def verify_activation(manifest: Path, split_of: Mapping[str, str] | None = None) -> dict[str, object] | None:
    """Check the whole chain behind a V1.1 folder. Return its authorization, or None when it is inactive.

    An active folder needs the summary that ``build(..., acceptance)`` wrote. The candidate is derived
    again from the ledger, so an edited flag, label, ledger, candidate or summary is refused.
    An inactive folder must match the digests in its own build summary.
    """
    folder, split_of = manifest.parent, split_of or frozen_split_of()
    check_header(manifest)
    rows = _rows(manifest)
    active = [r for r in rows if r["target_valid"] != "0" or r["training_eligible"] != "0" or r["evaluation_eligible"] != "0"
              or r["label"] != "-1"]
    weak = folder / "weak_summary.json"
    if not active and not weak.is_file():
        recorded = json.loads((folder / "summary.json").read_text(encoding="utf-8"))["sha256"]
        for name in (MANIFEST, LEDGER, SURGERIES):
            if sha256_file(folder / name) != recorded[name]:
                raise ValueError(f"{name} does not match its V1.1 summary")
        return None
    if not weak.is_file():
        raise ValueError("Labels are active but the folder has no acceptance record")
    summary = json.loads(weak.read_text(encoding="utf-8"))
    if summary.get("active") is not True or not isinstance(summary.get("acceptance"), dict):
        raise ValueError("Labels are active but the summary is inactive")
    for name in (MANIFEST, LEDGER, SURGERIES, "weak_candidate_rows.csv"):
        if sha256_file(folder / name) != summary["output_sha256"][name]:
            raise ValueError(f"{name} does not match the activation summary")
    held = {r["video_id"] for r in _rows(folder / SURGERIES) if r["held_surgery"] == "1"} | set(HELD_SURGERIES)
    candidates = candidate_rows(select_segments(_rows(folder / LEDGER), split_of))
    digest = hashlib.sha256(candidate_text(candidates).encode()).hexdigest()
    if digest != summary["candidate_sha256"] or digest != summary["output_sha256"]["weak_candidate_rows.csv"]:
        raise ValueError("The candidate does not follow from the ledger")
    uses = check_acceptance(summary["acceptance"], digest)
    wanted = {(r["video_id"], int(r["timestamp_sec"])): r for r in candidates if USE_BY_SPLIT[str(r["split"])] in uses}
    if {(r["video_id"], int(r["timestamp_sec"])) for r in active} != set(wanted) or len(active) != len(wanted):
        raise ValueError("The active seconds are not the accepted seconds")
    for row in active:
        pick = wanted[row["video_id"], int(row["timestamp_sec"])]
        problem = active_row_problem(row) if row["target_valid"] == "1" else "target is not valid"
        if problem or row["video_id"] in held or (row["segment_id"], int(row["label"]), row["split"]) != (
                pick["segment_id"], int(pick["weak_label"]), pick["split"]):
            raise ValueError(f"An active row differs from the accepted candidate: {problem or 'segment, grade, split or hold'}")
    return {"acceptance": summary["acceptance"], "policy_sha256": policy_sha256(), "candidate_sha256": digest,
            "v1_1_manifest_sha256": summary["output_sha256"][MANIFEST]}


CVS_CANDIDATE = "cvs_candidate_rows.csv"  # The accepted candidate, kept beside every later file with CVS targets.


def verify_cvs_rows(rows: Iterable[tuple[str, int, int, str]], folder: Path, authorization: object) -> None:
    """Check CVS targets of a later file (recording, second, grade, split) against the accepted candidate.

    The acceptance must fit the candidate file beside them, and the rows must be exactly its accepted part.
    """
    rows = set(rows)
    if not rows:
        return
    if not isinstance(authorization, Mapping) or not isinstance(authorization.get("acceptance"), Mapping):
        raise PermissionError("CVS targets are active without a recorded authorization")
    path = folder / CVS_CANDIDATE
    if not path.is_file():
        raise PermissionError("CVS targets are active but the accepted candidate is not beside them")
    uses = check_acceptance(authorization["acceptance"], sha256_file(path))
    wanted = {(r["video_id"], int(r["timestamp_sec"]), int(r["weak_label"]), r["split"]) for r in _rows(path)
              if USE_BY_SPLIT.get(r["split"]) in uses}
    if rows != wanted:
        raise ValueError("The CVS targets are not the accepted seconds and grades")
