"""Keep question annotations out of the retrieval evidence (X02).

Rows are checked before indexing. ``eligible`` and ``retrieve`` repeat the check, so an
index built by hand has no way around it. The query has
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

from surgcoach.research.question_audit import normalize_text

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


def _refusal(values: Mapping[str, object]) -> str | None:
    """Say why one item may not be used as evidence, or None when it may."""
    if not isinstance(values["origin"], str) or values["origin"] not in EVIDENCE_ORIGINS:
        return "origin"
    frames = (values["source_frame"], values["available_frame"])
    if any(type(f) is not int or f < 0 for f in frames) or frames[1] < frames[0]:
        return "invalid_time"
    if any(not isinstance(values[n], str) or not values[n].strip() for n in ("evidence_id", "parent", "text")):
        return "empty_value"
    return None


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
        if reason := _refusal(row):
            refused[reason] += 1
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

    A caller can construct ``Evidence`` without ``build_index``. Every item is therefore
    checked again here, and one invalid item stops the query before anything is ranked.
    """
    if any(not isinstance(item, Evidence) or _refusal(vars(item)) for item in index):
        raise ValueError("The index holds an item that build_index would refuse")
    if len({item.evidence_id for item in index}) != len(index):
        raise ValueError("Evidence identifiers must be unique")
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
