"""Independent task masks for V2 batches (M04).

A mask answers one question: may this target contribute to this loss? Targets,
history and holds are separate facts. A missing target is never a negative, and a
missing history never removes a valid single-frame target.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

import numpy as np

TASKS = ("phase", "tools", "cvs", "triplets", "action")
MASK_KEYS = tuple(f"has_{task}" for task in TASKS)


def apply_exclusions(
    masks: Mapping[str, Sequence[bool]],
    *,
    held: Sequence[bool],
    unusable_image: Sequence[bool],
) -> dict[str, np.ndarray]:
    """Turn all five masks off for held operations and unusable images, such as black frames."""
    if set(masks) != set(MASK_KEYS):
        raise ValueError("Expected exactly the five task masks")
    arrays = {**{k: np.asarray(v) for k, v in masks.items()},
              "held": np.asarray(held), "unusable_image": np.asarray(unusable_image)}
    if any(a.dtype != np.bool_ or a.ndim != 1 or a.shape != arrays["held"].shape for a in arrays.values()):
        raise ValueError("Masks must be boolean vectors of one length")
    allowed = ~(arrays["held"] | arrays["unusable_image"])
    return {key: arrays[key] & allowed for key in MASK_KEYS}


def supervised_rows(masks: Mapping[str, Sequence[bool]]) -> np.ndarray:
    """Mark rows with at least one active task.

    The V2.0 validator refuses a row with no active task. A candidate manifest should
    therefore list only these rows. Write the others to a separate exclusion ledger with
    their reason, so that the totals still reconcile. Frames of an excluded row stay in
    the cache, but a held operation has no supervised row that could use them.
    """
    if set(masks) != set(MASK_KEYS):
        raise ValueError("Expected exactly the five task masks")
    arrays = [np.asarray(masks[key]) for key in MASK_KEYS]
    if any(a.dtype != np.bool_ or a.ndim != 1 or a.shape != arrays[0].shape for a in arrays):
        raise ValueError("Masks must be boolean vectors of one length")
    return np.logical_or.reduce(arrays)


def action_history(listed: Iterable[int], second: int, steps: int) -> np.ndarray:
    """Mark which of ``[second - steps + 1 .. second]`` are explicitly listed.

    Seconds are compared by value, never by position in the list, so a gap cannot be
    bridged by an earlier neighbour. Later seconds cannot affect the result.
    """
    return action_histories(listed, [second], steps)[0]


def action_histories(listed: Iterable[int], seconds: Sequence[int], steps: int) -> np.ndarray:
    """Return one ``action_history`` row per entry of ``seconds``. The list is checked once."""
    if type(steps) is not int or steps < 1 or any(type(s) is not int for s in seconds):
        raise ValueError("Second and steps must be integers and steps must be positive")
    known = set(listed)
    if any(type(value) is not int or value < 0 for value in known):
        raise ValueError("Listed seconds must be non-negative integers")
    return np.array([[value in known for value in range(s - steps + 1, s + 1)] for s in seconds],
                    dtype=bool).reshape(len(seconds), steps)


def gap_reasons(
    listed: Iterable[int], segments: Iterable[tuple[str, int, int]], unlisted_classes: Iterable[str]
) -> dict[int, str]:
    """Explain each second missing between the first and last listed action second.

    ``segments`` are (action, start, end) with ``end`` excluded, in the clock of the list.
    ``excluded_class:<name>`` means that the source annotated an action it leaves out of its
    benchmark list. ``conflict`` means that a listed class, or two classes, cover the second.
    ``unexplained`` means that no segment covers it. A reason never supplies a target.
    """
    known, excluded = set(listed), set(unlisted_classes)
    segments = list(segments)
    if any(type(v) is not int or v < 0 for v in known) or any(
            type(a) is not int or type(b) is not int or not 0 <= a < b for _, a, b in segments):
        raise ValueError("Seconds must be non-negative integers and segments must not be empty")
    reasons = {}
    for second in range(min(known, default=0), max(known, default=-1) + 1):
        if second in known:
            continue
        names = {name for name, start, end in segments if start <= second < end}
        if not names:
            reasons[second] = "unexplained"
        elif len(names) == 1 and names <= excluded:
            reasons[second] = f"excluded_class:{names.pop()}"
        else:
            reasons[second] = "conflict"
    return reasons
