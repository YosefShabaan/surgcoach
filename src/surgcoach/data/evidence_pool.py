"""Keep question annotations out of the retrieval evidence (X02).

Rows are checked before indexing and filtered again before ranking. The query has
no answer field, so a reference answer cannot influence what is returned. An empty
result means abstain.

``EVIDENCE_ORIGINS`` is a closed list. An origin outside it, in any spelling, is refused
even when a caller tries to permit it. Add a name only after its source is approved
under decision D06.

The origin is a declaration. This module cannot detect an annotation that was
relabelled with a permitted origin. Run ``annotation_overlap`` offline to look for one.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from surgcoach.data.question_audit import normalize_text

FIELDS = ("evidence_id", "origin", "parent", "source_frame", "available_frame", "text")
# Proposed names for synthetic tests. No real evidence source is approved yet.
EVIDENCE_ORIGINS = frozenset({"phase_record", "tool_record"})


@dataclass(frozen=True)
class Evidence:
    evidence_id: str = field(repr=False)
    origin: str
    parent: str = field(repr=False)
    source_frame: int
    available_frame: int
    text: str = field(repr=False)


@dataclass(frozen=True)
class Query:
    parent: str = field(repr=False)
    frame: int
    question: str = field(repr=False)

    def __post_init__(self) -> None:
        if type(self.frame) is not int or self.frame < 0:
            raise ValueError("Query frame must be a non-negative integer")


def build_index(
    rows: Iterable[Mapping[str, object]], *, allowed_origins: Collection[str]
) -> tuple[tuple[Evidence, ...], dict[str, int]]:
    """Copy the six permitted fields of allowed rows and count what was refused."""
    allowed = set() if isinstance(allowed_origins, str) else set(allowed_origins)
    if not allowed or not allowed <= EVIDENCE_ORIGINS:
        raise ValueError("Permit only registered evidence origins")
    index, refused, seen = [], Counter(), set()
    for row in rows:
        if not isinstance(row.get("origin"), str) or row["origin"] not in allowed:
            refused["origin"] += 1
            continue
        if any(name not in row for name in FIELDS):
            refused["missing_field"] += 1
            continue
        frames = (row["source_frame"], row["available_frame"])
        if any(type(f) is not int or f < 0 for f in frames) or frames[1] < frames[0]:
            refused["invalid_time"] += 1
            continue
        if any(not isinstance(row[n], str) or not row[n].strip() for n in ("evidence_id", "parent", "text")):
            refused["empty_value"] += 1
            continue
        if row["evidence_id"] in seen:
            raise ValueError("Evidence identifiers must be unique")
        seen.add(row["evidence_id"])
        index.append(Evidence(**{name: row[name] for name in FIELDS}))
    return tuple(index), dict(refused)


def eligible(index: Sequence[Evidence], query: Query) -> list[Evidence]:
    """Keep earlier evidence from the same operation, once per normalized text.

    The described frame must be before the query frame, so a sibling of the query frame
    is refused. The text must also have been available by then. Text equal to the
    question is refused as a self hit.
    """
    question, kept = normalize_text(query.question), {}
    for item in sorted(index, key=lambda e: (e.available_frame, e.source_frame, e.evidence_id)):
        text = normalize_text(item.text)
        if (item.parent == query.parent and item.source_frame < query.frame
                and item.available_frame <= query.frame and text != question):
            kept.setdefault(text, item)
    return list(kept.values())


def retrieve(
    index: Sequence[Evidence], query: Query, *, score: Callable[[str, str], float], limit: int = 5
) -> list[Evidence]:
    """Rank only eligible evidence. The scorer never sees a refused item."""
    if type(limit) is not int or limit < 1:
        raise ValueError("Limit must be a positive integer")
    items = eligible(index, query)
    return sorted(items, key=lambda e: (-score(query.question, e.text), e.available_frame, e.evidence_id))[:limit]


def annotation_overlap(index: Sequence[Evidence], annotations: Iterable[str]) -> int:
    """Offline audit: count evidence whose text contains a question or sentence answer.

    Pass full questions and sentence answers. One-word class answers match by chance.
    Never use this result to change what an evaluation query retrieves.
    """
    needles = {f" {normalize_text(text)} " for text in annotations if normalize_text(text)}
    return sum(any(needle in f" {normalize_text(item.text)} " for needle in needles) for item in index)
