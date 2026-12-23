"""Deterministic split of clips by parent group (X05).

Every clip of one parent goes to one partition. The search looks at class counts
per parent only. It never sees images, model output or the frozen V1 split, and it
creates no link between these clips and V1 surgeries.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import random
import unicodedata

SPLITS = ("train", "val", "test")


@dataclass(frozen=True)
class Clip:
    clip: str
    parent: str
    label: str


def _group(clips: Iterable[Clip]) -> dict[str, Counter]:
    seen: set[str] = set()
    groups: dict[str, Counter] = defaultdict(Counter)
    for item in clips:
        if not all(isinstance(v, str) and v and v == v.strip() for v in (item.clip, item.parent, item.label)):
            raise ValueError("Clip without a path, parent or label. Quarantine it first")
        if item.clip in seen:
            raise ValueError("Repeated clip")
        seen.add(item.clip)
        groups[item.parent][item.label] += 1
    if not groups:
        raise ValueError("No clips")
    if len({" ".join(unicodedata.normalize("NFKC", p).casefold().split()) for p in groups}) != len(groups):
        # Two spellings of one parent could land in different partitions.
        raise ValueError("Two parents differ only in case, width or spacing. Resolve them first")
    return dict(groups)


def summarize_split(clips: Iterable[Clip], assignment: Mapping[str, str]) -> dict[str, dict]:
    """Clip, parent and per-class support for each partition. Holds no identifiers."""
    groups = _group(clips)
    if set(assignment) != set(groups) or not set(assignment.values()) <= set(SPLITS):
        raise ValueError("The assignment must cover exactly the listed parents")
    labels = sorted({label for counts in groups.values() for label in counts})
    report = {}
    for split in SPLITS:
        members = [groups[p] for p, s in assignment.items() if s == split]
        report[split] = {
            "parents": len(members), "clips": sum(sum(c.values()) for c in members),
            "clips_by_class": {label: sum(c[label] for c in members) for label in labels},
            "parents_by_class": {label: sum(c[label] > 0 for c in members) for label in labels},
        }
    return report


def propose_split(
    clips: Iterable[Clip],
    *,
    parents_per_split: Mapping[str, int],
    min_parents_per_class: int = 2,
    seed: int = 20261222,
    trials: int = 20_000,
) -> dict[str, str]:
    """Pick the best of ``trials`` seeded random assignments.

    Class support counts parents, because clips of one parent are not independent. The
    score is the squared error between each partition's share of a class and its share of
    parents. An unreachable support rule is an error and is not relaxed.
    """
    groups = _group(clips)
    if set(parents_per_split) != set(SPLITS) or any(type(n) is not int or n < 1 for n in parents_per_split.values()):
        raise ValueError("Give a positive number of parents for train, val and test")
    if type(min_parents_per_class) is not int or min_parents_per_class < 1 or type(trials) is not int or trials < 1:
        raise ValueError("Class support and trials must be positive integers")
    if sum(parents_per_split.values()) != len(groups):
        raise ValueError("Partition sizes must add up to the number of parents")
    parents = sorted(groups)
    labels = sorted({label for counts in groups.values() for label in counts})
    totals = {label: sum(groups[p][label] for p in parents) for label in labels}
    rng = random.Random(seed)
    best: tuple[float, list[str]] | None = None
    for _ in range(trials):
        order = parents[:]
        rng.shuffle(order)
        score, start, valid = 0.0, 0, True
        for split in SPLITS:
            members = order[start:start + parents_per_split[split]]
            start += parents_per_split[split]
            for label in labels:
                if sum(groups[p][label] > 0 for p in members) < min_parents_per_class:
                    valid = False
                    break
                share = sum(groups[p][label] for p in members) / totals[label]
                score += (share - parents_per_split[split] / len(parents)) ** 2
            if not valid:
                break
        if valid and (best is None or score < best[0]):
            best = (score, order)
    if best is None:
        raise ValueError("No assignment meets the class support rule")
    names = [split for split in SPLITS for _ in range(parents_per_split[split])]
    return dict(sorted(zip(best[1], names)))


def native_leakage(native: Iterable[tuple[str, str]]) -> dict[str, int]:
    """Count parents that the source partitions share. Input rows are ``(parent, partition)``."""
    found: dict[str, set[str]] = defaultdict(set)
    for parent, split in native:
        found[parent].add(split)
    return {"parents": len(found), "in_more_than_one": sum(len(s) > 1 for s in found.values()),
            "in_all_three": sum(set(SPLITS) <= s for s in found.values())}
