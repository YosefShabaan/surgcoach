"""Fail-closed contract for segment review decisions (R11).

This module decides whether a file of human review decisions may activate
supervision. It never creates a decision. One invalid entry rejects the whole
file, so a caller cannot use the valid remainder by accident.

A decision file states what a reviewer decided. It cannot prove who the reviewer
is or what use is allowed. Those facts come from a separate ``ReviewPolicy`` that
the project lead controls. Python code cannot authenticate a person, so access to
the policy and decision files must be restricted outside this module.

The split bytes and the ledger rows are hashed here and compared with the policy, so
relabelled inputs are rejected. Pin those digests from a reviewed build. Computing
them from the inputs at hand would prove nothing.

Frames are zero based. Intervals include ``start_frame`` and exclude ``stop_frame``.
The module is not connected to any release builder.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
import datetime
import hashlib
import json
from pathlib import Path
import re
from typing import Any

SCHEMA_VERSION = "segment-review/1"
FRAME_UNIT = "zero_based_half_open"
SPLITS = ("train", "val", "test")
# The sealed test split has no use on purpose. It can never be activated here.
USE_BY_SPLIT = {"train": "training", "val": "validation"}
VISIBILITY = ("assessable", "not_assessable", "unknown")
DISPOSITIONS = ("accept", "reject", "defer")
EXCLUSIONS = ("held", "skipped", "overlap", "provisional", "invalid_clock")

FILE_FIELDS = frozenset({
    "schema_version", "source_sha256", "split_sha256", "ledger_sha256", "frame_unit", "fps", "decisions",
})
DECISION_FIELDS = frozenset({
    "segment_id", "parent_id", "split", "start_frame", "stop_frame", "boundary_rule",
    "visibility", "disposition", "reviewer", "decided_on", "protocol_version", "intended_use",
})
_TEXT_FIELDS = DECISION_FIELDS - {"start_frame", "stop_frame"}
_DIGEST = re.compile(r"[0-9a-f]{64}")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class ReviewContractError(ValueError):
    """Rejected input. The message holds reason codes and counts, never identifiers."""

    def __init__(self, reasons: Iterable[str]) -> None:
        self.reasons = Counter(reasons)
        text = ", ".join(f"{code}={count}" for code, count in sorted(self.reasons.items()))
        super().__init__(f"Review input rejected: {text}")

    def __reduce__(self) -> tuple[type, tuple[list[str]]]:
        return type(self), (list(self.reasons.elements()),)


@dataclass(frozen=True)
class Segment:
    """One source segment from the observation ledger."""

    segment_id: str
    parent_id: str
    split: str
    # The three frame values may be None only for an ``invalid_clock`` row.
    start_frame: int | None
    stop_frame: int | None
    recording_frames: int | None
    grade: int | None
    exclusions: tuple[str, ...] = ()


@dataclass(frozen=True)
class Protocol:
    """Dates on which decisions under one protocol version count. ``last`` is inclusive."""

    first: datetime.date
    last: datetime.date | None = None


@dataclass(frozen=True)
class ReviewPolicy:
    """Trusted settings, kept apart from the decision file.

    Give a superseded protocol a ``last`` date. Earlier decisions under it stay valid.
    Remove it from ``protocols`` if those decisions must stop counting too.
    ``as_of`` is explicit so that the same inputs always give the same result.
    ``held_parents`` lists every operation on hold and has no default. Pass an empty set
    only when no operation is held. A hold covers the whole operation, so every ledger
    row of a held operation must carry ``held`` and no other row may.
    """

    source_sha256: str
    split_sha256: str
    ledger_sha256: str
    fps: int
    reviewers: frozenset[str]
    protocols: Mapping[str, Protocol]
    boundary_rules: frozenset[str]
    authorized_uses: frozenset[str]
    held_parents: frozenset[str]
    as_of: datetime.date


@dataclass(frozen=True)
class EligibleSegment:
    """A segment that one valid decision activated for one use."""

    segment_id: str
    parent_id: str
    split: str
    start_frame: int
    stop_frame: int
    grade: int
    intended_use: str
    protocol_version: str
    boundary_rule: str


@dataclass(frozen=True)
class ReviewResult:
    eligible: tuple[EligibleSegment, ...] = ()
    counts: Mapping[str, int] = field(default_factory=dict)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value) and value == value.strip()


def _reject_repeated_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ReviewContractError(["repeated_json_key"])
    return result


def _parse_object(data: bytes) -> dict[str, Any]:
    document = None
    try:
        document = json.loads(data.decode("utf-8"), object_pairs_hook=_reject_repeated_keys)
    except ReviewContractError:
        raise
    except (ValueError, RecursionError):
        pass
    # Raised outside the handler, so the original error and its content are not attached.
    if not isinstance(document, dict):
        raise ReviewContractError(["unreadable_file"])
    return document


def load_decision_file(path: Path) -> dict[str, Any]:
    """Read a decision file. A missing or malformed file is an error, not an empty review."""
    data = b""
    try:
        data = Path(path).read_bytes()
    except (OSError, ValueError):
        pass
    return _parse_object(data)


def parse_split(data: bytes) -> dict[str, str]:
    """Flatten the frozen ``{split: [parent_id, ...]}`` file and reject any repeated parent."""
    document = _parse_object(data)
    if set(document) != set(SPLITS) or not all(isinstance(v, list) for v in document.values()):
        raise ReviewContractError(["split_file"])
    pairs = [(parent, split) for split in SPLITS for parent in document[split]]
    if not all(_is_text(parent) for parent, _ in pairs) or len({p for p, _ in pairs}) != len(pairs):
        raise ReviewContractError(["split_file"])
    return dict(pairs)


def ledger_digest(ledger: Iterable[Segment]) -> str:
    """Hash every field of every row. Row order does not matter."""
    rows = sorted(json.dumps(asdict(row), sort_keys=True) for row in ledger)
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()


def _check_policy(policy: ReviewPolicy) -> list[str]:
    reasons = []
    for digest in (policy.source_sha256, policy.split_sha256, policy.ledger_sha256):
        if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
            reasons.append("policy_digest")
    for group in (policy.reviewers, policy.boundary_rules, policy.authorized_uses, policy.held_parents):
        # A plain string would make membership a substring test.
        if not isinstance(group, (set, frozenset)) or not all(_is_text(item) for item in group):
            reasons.append("policy_values")
    if not isinstance(policy.protocols, Mapping) or not all(
        _is_text(name) and isinstance(item, Protocol) and type(item.first) is datetime.date
        and (item.last is None or (type(item.last) is datetime.date and item.first <= item.last))
        for name, item in policy.protocols.items()
    ):
        reasons.append("policy_values")
    if type(policy.as_of) is not datetime.date or not _is_int(policy.fps) or policy.fps <= 0:
        reasons.append("policy_values")
    if not reasons and not policy.authorized_uses <= set(USE_BY_SPLIT.values()):
        reasons.append("policy_use")
    return reasons


def _check_ledger(ledger: Iterable[Segment], parent_split: Mapping[str, str]) -> tuple[dict[str, Segment], list[str]]:
    segments: dict[str, Segment] = {}
    reasons = []
    for item in ledger:
        if not all(_is_text(v) for v in (item.segment_id, item.parent_id, item.split)):
            reasons.append("ledger_identity")
            continue
        if item.segment_id in segments:
            reasons.append("ledger_duplicate")
        segments[item.segment_id] = item
        if item.split not in SPLITS or parent_split.get(item.parent_id) != item.split:
            reasons.append("ledger_split")
        if not isinstance(item.exclusions, tuple) or not all(code in EXCLUSIONS for code in item.exclusions):
            reasons.append("ledger_exclusion")
        frames = (item.start_frame, item.stop_frame, item.recording_frames)
        if "invalid_clock" in item.exclusions:
            # The times are unusable, but every value must still hash the same way each run.
            if not all(value is None or _is_int(value) for value in frames):
                reasons.append("ledger_bounds")
        else:
            if not all(map(_is_int, frames)) or not 0 <= frames[0] < frames[1] <= frames[2]:
                reasons.append("ledger_bounds")
        if item.grade is not None and (not _is_int(item.grade) or item.grade not in (0, 1, 2)):
            reasons.append("ledger_grade")
    return segments, reasons


def _unflagged_overlaps(segments: Iterable[Segment]) -> list[str]:
    """Find rows that share frames with another row of the parent but carry no exclusion."""
    by_parent: dict[str, list[Segment]] = {}
    for item in segments:
        if "invalid_clock" not in item.exclusions:
            by_parent.setdefault(item.parent_id, []).append(item)
    reasons = []
    for rows in by_parent.values():
        for item in rows:
            if not item.exclusions and any(
                other is not item and other.start_frame < item.stop_frame
                and item.start_frame < other.stop_frame for other in rows
            ):
                reasons.append("ledger_overlap")
    return reasons


def _check_holds(segments: Iterable[Segment], held: frozenset[str], parents: Iterable[str]) -> list[str]:
    """Compare the ledger with the trusted list of held operations, in both directions."""
    # A misspelled hold must not silently release an operation.
    reasons = ["policy_hold"] * len(held - set(parents))
    return reasons + ["ledger_hold" for item in segments
                      if ("held" in item.exclusions) != (item.parent_id in held)]


def _parse_date(value: str) -> datetime.date | None:
    if not _DATE.fullmatch(value):
        return None
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        return None


def _check_decision(entry: Any, segments: Mapping[str, Segment], policy: ReviewPolicy) -> list[str]:
    if not isinstance(entry, dict) or set(entry) != DECISION_FIELDS:
        return ["decision_fields"]
    if not all(_is_text(entry[name]) for name in _TEXT_FIELDS):
        return ["decision_types"]
    if not (_is_int(entry["start_frame"]) and _is_int(entry["stop_frame"])):
        return ["decision_types"]
    segment = segments.get(entry["segment_id"])
    if segment is None:
        return ["unknown_segment"]

    reasons = []
    if entry["parent_id"] != segment.parent_id:
        reasons.append("parent_mismatch")
    if entry["split"] != segment.split:
        reasons.append("split_mismatch")
    if entry["reviewer"] not in policy.reviewers:
        reasons.append("untrusted_reviewer")
    if entry["boundary_rule"] not in policy.boundary_rules:
        reasons.append("boundary_rule")
    if entry["visibility"] not in VISIBILITY:
        reasons.append("visibility_value")
    if entry["disposition"] not in DISPOSITIONS:
        reasons.append("disposition_value")

    decided = _parse_date(entry["decided_on"])
    protocol = policy.protocols.get(entry["protocol_version"])
    if decided is None or decided > policy.as_of:
        reasons.append("decision_date")
    if protocol is None:
        reasons.append("protocol_version")
    elif decided is not None and (
        decided < protocol.first or (protocol.last is not None and decided > protocol.last)
    ):
        reasons.append("protocol_not_in_force")

    if entry["intended_use"] != USE_BY_SPLIT.get(segment.split):
        reasons.append("use_split_mismatch")

    start, stop = entry["start_frame"], entry["stop_frame"]
    if "invalid_clock" in segment.exclusions:
        in_bounds = 0 <= start < stop
    else:
        # A review can shorten a segment. Extending it would need a new source segment.
        in_bounds = segment.start_frame <= start < stop <= segment.stop_frame
    if not in_bounds:
        reasons.append("reviewed_bounds")

    if entry["disposition"] != "accept":
        return reasons
    if entry["intended_use"] not in policy.authorized_uses:
        reasons.append("use_not_authorized")
    if entry["visibility"] != "assessable":
        reasons.append("visibility_not_confirmed")
    if segment.exclusions:
        reasons.append("hard_exclusion")
    if segment.grade is None:
        reasons.append("missing_grade")
    return reasons


def evaluate_review(
    ledger: Iterable[Segment],
    split_file: bytes,
    policy: ReviewPolicy,
    document: Mapping[str, Any] | None = None,
) -> ReviewResult:
    """Return the segments that valid decisions activate, or raise ReviewContractError.

    ``split_file`` holds the raw bytes of the frozen split. With no document the ledger,
    split and policy are still checked and nothing is eligible.
    """
    reasons = _check_policy(policy)
    if reasons:
        raise ReviewContractError(reasons)
    rows = list(ledger)
    if not all(isinstance(row, Segment) for row in rows):
        raise ReviewContractError(["ledger_shape"])
    if not isinstance(split_file, bytes) or hashlib.sha256(split_file).hexdigest() != policy.split_sha256:
        raise ReviewContractError(["split_digest"])
    parents = parse_split(split_file)
    segments, reasons = _check_ledger(rows, parents)
    if not reasons:
        reasons = _check_holds(rows, policy.held_parents, parents) + _unflagged_overlaps(rows)
    if not reasons and ledger_digest(rows) != policy.ledger_sha256:
        reasons = ["ledger_digest"]
    if reasons:
        raise ReviewContractError(reasons)
    if document is None:
        return ReviewResult((), {"segments": len(segments), "decisions": 0, "eligible": 0})

    if not isinstance(document, Mapping) or set(document) != FILE_FIELDS:
        raise ReviewContractError(["file_fields"])
    if document["schema_version"] != SCHEMA_VERSION:
        reasons.append("schema_version")
    if document["source_sha256"] != policy.source_sha256:
        reasons.append("stale_source")
    if document["split_sha256"] != policy.split_sha256:
        reasons.append("stale_split")
    if document["ledger_sha256"] != policy.ledger_sha256:
        reasons.append("stale_ledger")
    if document["frame_unit"] != FRAME_UNIT or not _is_int(document["fps"]) or document["fps"] != policy.fps:
        reasons.append("frame_unit")
    decisions = document["decisions"]
    if not isinstance(decisions, list):
        raise ReviewContractError(reasons + ["file_shape"])

    for entry in decisions:
        reasons += _check_decision(entry, segments, policy)
    # Two entries for one segment are rejected even when they agree. Disagreement
    # belongs in adjudication, and file order must never pick a winner.
    seen = Counter(e["segment_id"] for e in decisions
                   if isinstance(e, dict) and isinstance(e.get("segment_id"), str))
    reasons += ["repeated_segment" for count in seen.values() if count > 1]
    if reasons:
        raise ReviewContractError(reasons)

    eligible = []
    for entry in sorted(decisions, key=lambda item: item["segment_id"]):
        if entry["disposition"] != "accept":
            continue
        segment = segments[entry["segment_id"]]
        assert segment.grade is not None
        eligible.append(EligibleSegment(
            segment_id=segment.segment_id, parent_id=segment.parent_id, split=segment.split,
            start_frame=entry["start_frame"], stop_frame=entry["stop_frame"], grade=segment.grade,
            intended_use=entry["intended_use"], protocol_version=entry["protocol_version"],
            boundary_rule=entry["boundary_rule"],
        ))
    dispositions = Counter(entry["disposition"] for entry in decisions)
    counts = {"segments": len(segments), "decisions": len(decisions), "eligible": len(eligible)}
    counts.update({name: dispositions[name] for name in DISPOSITIONS})
    return ReviewResult(tuple(eligible), counts)
