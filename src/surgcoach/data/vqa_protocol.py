"""Check what a question set can measure and score it with abstention (X06 and X07).

Results are aggregates by question type. A caller passes verified operation names. They
are used for counting and never returned.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from numbers import Integral

import numpy as np


@dataclass(frozen=True)
class ScoredQuestion:
    """One external question after the model has run.

    ``correct`` is None exactly when the model abstained. ``answerable`` is None unless an
    independent review decided it. A question from another kind of surgery is not
    unanswerable for that reason alone.
    """

    kind: str
    operation: str = field(repr=False)
    correct: bool | None
    answerable: bool | None = None

    def __post_init__(self) -> None:
        if not all(isinstance(v, str) and v.strip() for v in (self.kind, self.operation)):
            raise ValueError("Question type and operation are required")
        if any(v is not None and type(v) is not bool for v in (self.correct, self.answerable)):
            raise ValueError("Use True, False or None")
        if self.answerable is False and self.correct:
            raise ValueError("A question judged unanswerable cannot have a correct answer")


def answer_support(rows: Sequence[tuple[str, str, str]]) -> dict[str, dict[str, object]]:
    """Describe each question type from (type, operation, normalized answer) rows.

    ``majority_share`` is the score of a model that always gives the commonest answer. A type
    with one distinct answer cannot show that a model looked at the image.
    """
    answers, operations = defaultdict(Counter), defaultdict(set)
    for kind, operation, answer in rows:
        if not all(isinstance(v, str) and v.strip() for v in (kind, operation, answer)):
            raise ValueError("Type, operation and answer must not be blank")
        answers[kind][answer] += 1
        operations[kind].add(operation)
    return {kind: {"rows": sum(c.values()), "operations": len(operations[kind]), "distinct_answers": len(c),
                   "majority_share": max(c.values()) / sum(c.values())} for kind, c in sorted(answers.items())}


def _share(values: Sequence[bool]) -> float | None:
    return sum(values) / len(values) if values else None


def _scores(rows: Sequence[ScoredQuestion]) -> dict[str, object]:
    answered = [r.correct for r in rows if r.correct is not None]
    refusable = [r.correct is None for r in rows if r.answerable is False]
    return {
        "rows": len(rows),
        "operations": len({r.operation for r in rows}),
        "answered_share": len(answered) / len(rows),
        "score_when_answered": _share(answered),
        "score_all_rows": sum(answered) / len(rows),
        # Unavailable, not zero, when nobody reviewed answerability.
        "justified_abstention": _share(refusable),
    }


def selective_report(rows: Sequence[ScoredQuestion], informative: Sequence[str]) -> dict[str, object]:
    """Report every type and one mean over the types named as informative before the run.

    ``score_all_rows`` counts an abstention as wrong, so refusing hard questions cannot
    raise it. A mean is given only for scores that exist for every informative type.
    """
    by_kind = defaultdict(list)
    for row in rows:
        by_kind[row.kind].append(row)
    if not informative or len(set(informative)) != len(informative) or set(informative) - set(by_kind):
        raise ValueError("Name the informative types once each. Every one needs rows")
    kinds = {kind: _scores(items) for kind, items in sorted(by_kind.items())}
    mean = {}
    for name in ("answered_share", "score_when_answered", "score_all_rows"):
        values = [kinds[kind][name] for kind in informative]
        mean[name] = None if None in values else sum(values) / len(values)
    return {"types": kinds, "informative_types": len(informative), "mean_over_informative_types": mean}


def encode_questions(
    encode: Callable[[str], Sequence[int]], questions: Sequence[str], *, max_tokens: int, pad_id: int
) -> tuple[np.ndarray, np.ndarray]:
    """Turn questions into padded token ids and an attention mask.

    Any tokenizer fits: ``encode`` maps one string to ids. A question that is too long is an
    error, because cutting it can change what is asked. There is no parameter for an answer.
    """
    if type(max_tokens) is not int or max_tokens < 1 or type(pad_id) is not int or pad_id < 0:
        raise ValueError("max_tokens must be positive and pad_id non-negative")
    if not questions or any(not isinstance(q, str) or not q.strip() for q in questions):
        raise ValueError("Questions must not be blank")
    encoded = [list(encode(q)) for q in questions]
    if any(not ids for ids in encoded):
        raise ValueError("The tokenizer returned no tokens")
    # The array would silently truncate 3.75 to 3 and turn True into 1.
    if any(isinstance(t, (bool, np.bool_)) or not isinstance(t, Integral) or t < 0 for ids in encoded for t in ids):
        raise ValueError("Token ids must be non-negative integers")
    too_long = sum(len(ids) > max_tokens for ids in encoded)
    if too_long:
        raise ValueError(f"{too_long} questions are longer than max_tokens")
    tokens = np.full((len(encoded), max_tokens), pad_id, dtype=np.int64)
    mask = np.zeros_like(tokens, dtype=bool)
    for i, ids in enumerate(encoded):
        tokens[i, :len(ids)], mask[i, :len(ids)] = ids, True
    return tokens, mask
