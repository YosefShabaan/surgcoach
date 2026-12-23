"""Audit question variants before any of them is used (X01).

Rows are grouped into families by verified parent, shared frame and normalized
question. The caller must put frames from different sources on one verified clock
and supply the parent map. Nothing is matched by line position.
"""
from __future__ import annotations

import unicodedata
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

REASONS = ("unverified_parent", "split_mismatch", "blank_question", "blank_answer", "conflicting_answers")


def normalize_text(text: str) -> str:
    """Fold case, width, spacing and closing punctuation. Word order and numbers are kept."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split()).rstrip(" .?!")


@dataclass(frozen=True)
class QuestionRow:
    source: str
    variant: str
    form: str
    frame: int
    split: str
    recording: str = field(repr=False)
    question: str = field(repr=False)
    answer: str = field(repr=False)

    def __post_init__(self) -> None:
        if type(self.frame) is not int or self.frame < 0:
            raise ValueError("Frame must be a non-negative integer")


def family_keys(
    rows: Sequence[QuestionRow], parents: Mapping[tuple[str, str], str]
) -> list[tuple[str, int, str] | None]:
    """Return one family key per row, or None where the parent is not verified."""
    return [(parents[(r.source, r.recording)], r.frame, normalize_text(r.question))
            if (r.source, r.recording) in parents else None for r in rows]


def review_rows(
    rows: Sequence[QuestionRow],
    *,
    parents: Mapping[tuple[str, str], str],
    splits: Mapping[str, str],
) -> list[str | None]:
    """Return the first reason to exclude each row, in ``REASONS`` order, or None.

    A conflict is two different answers to one family in the same source and form.
    Every row of a conflict is excluded, so no variant wins silently. Class and
    sentence answers are different targets and are never compared.

    Rows with another exclusion reason are set aside before answers are compared. The
    answer of a row under the wrong split therefore cannot change a valid row.
    """
    missing = set(parents.values()) - set(splits)
    if missing:
        raise ValueError(f"{len(missing)} mapped parents have no frozen split")
    families = family_keys(rows, parents)
    result: list[str | None] = []
    answers = defaultdict(set)
    for row, family in zip(rows, families):
        if family is None:
            result.append("unverified_parent")
        elif row.split != splits[family[0]]:
            result.append("split_mismatch")
        elif not family[2]:
            result.append("blank_question")
        elif not normalize_text(row.answer):
            result.append("blank_answer")
        else:
            answers[(row.source, row.form, family)].add(normalize_text(row.answer))
            result.append(None)
    return ["conflicting_answers" if reason is None and len(answers[(row.source, row.form, family)]) > 1 else reason
            for row, family, reason in zip(rows, families, result)]


def pair_forms(
    rows: Sequence[QuestionRow], first: str, second: str, *, parents: Mapping[tuple[str, str], str]
) -> dict[str, int]:
    """Count families shared by two forms of one source. Repeated families stay ambiguous."""
    if first == second:
        raise ValueError("Compare two different forms")
    counts: dict[str, Counter] = {first: Counter(), second: Counter()}
    for row, family in zip(rows, family_keys(rows, parents)):
        if row.form in counts and family is not None:
            counts[row.form][(row.source, family)] += 1
    a, b = counts[first], counts[second]
    shared = a.keys() & b.keys()
    single = sum(a[key] == b[key] == 1 for key in shared)
    return {"one_to_one": single, "ambiguous": len(shared) - single,
            f"only_{first}": len(a.keys() - shared), f"only_{second}": len(b.keys() - shared)}


def audit_summary(
    rows: Sequence[QuestionRow],
    *,
    parents: Mapping[tuple[str, str], str],
    splits: Mapping[str, str],
) -> dict[str, object]:
    """Return aggregate counts only. No question, answer or recording appears in the result."""
    reasons = review_rows(rows, parents=parents, splits=splits)
    families = family_keys(rows, parents)
    known = [(row, family) for row, family in zip(rows, families) if family is not None]
    sources, variants, native_splits = defaultdict(set), defaultdict(set), defaultdict(set)
    repeats: Counter = Counter()
    for row, family in known:
        sources[family].add(row.source)
        variants[(row.source, row.form, family)].add(row.variant)
        native_splits[family].add(row.split)
        repeats[(row.source, row.variant, row.form, family)] += 1
    accepted = [row for row, reason in zip(rows, reasons) if reason is None]
    return {
        "rows": len(rows),
        "accepted_rows": len(accepted),
        "accepted_by_split": dict(sorted(Counter(row.split for row in accepted).items())),
        "excluded": {reason: reasons.count(reason) for reason in REASONS},
        "families": len(sources),
        "families_in_several_sources": sum(len(s) > 1 for s in sources.values()),
        "families_in_several_variants": sum(len(s) > 1 for s in variants.values()),
        "families_in_several_native_splits": sum(len(s) > 1 for s in native_splits.values()),
        "repeated_rows_within_a_variant": sum(n - 1 for n in repeats.values()),
    }
