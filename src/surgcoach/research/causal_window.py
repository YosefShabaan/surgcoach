"""Causal window selection shared by the offline cache and the 1x replay (K03).

All times are integer presentation ticks from one time base. Nothing is rounded to
a second. A slot holds the newest frame shown at or before its target time and no
older than ``max_age``. Otherwise the slot is missing. A missing slot is reported as
missing. It is never filled with the current, first or nearest frame.
"""
from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class WindowSpec:
    """``steps`` slots, ``stride`` ticks apart, ending at the cutoff."""

    steps: int
    stride: int
    max_age: int

    def __post_init__(self) -> None:
        if any(type(v) is not int for v in (self.steps, self.stride, self.max_age)):
            raise ValueError("Window settings must be integers")
        if self.steps < 1 or self.stride < 1 or not 0 <= self.max_age < self.stride:
            # max_age below the stride keeps one frame from filling two slots.
            raise ValueError("Expected steps >= 1 and 0 <= max_age < stride")


@dataclass(frozen=True)
class Window:
    """Slots from oldest to newest. ``None`` marks a missing slot."""

    cutoff: int
    pts: tuple[int | None, ...]

    @property
    def mask(self) -> tuple[bool, ...]:
        return tuple(value is not None for value in self.pts)

    @property
    def ready(self) -> bool:
        """True when the frame for the cutoff itself is present."""
        return self.pts[-1] is not None


def select_window(pts: Sequence[int], cutoff: int, spec: WindowSpec) -> Window:
    """Select slots from strictly increasing presentation times."""
    if type(cutoff) is not int or any(type(v) is not int for v in pts):
        raise ValueError("Times must be integer ticks")
    if any(a >= b for a, b in zip(pts, pts[1:])):
        raise ValueError("Presentation times must be strictly increasing")
    return _select(pts, cutoff, spec)


def _select(pts: Sequence[int], cutoff: int, spec: WindowSpec) -> Window:
    slots: list[int | None] = []
    for back in range(spec.steps - 1, -1, -1):
        target = cutoff - back * spec.stride
        index = bisect_right(pts, target) - 1
        found = index >= 0 and target - pts[index] <= spec.max_age
        slots.append(pts[index] if found else None)
    return Window(cutoff, tuple(slots))


class ReplayWindow:
    """Window over the frames that this playback run has actually displayed.

    ``generation`` changes on every seek and case switch. Pass it with each frame, so
    that a frame still in flight from before the jump is refused. A consumer must also
    drop any result that was requested under an older generation.

    The window equals ``select_window`` over the displayed frames. If the player drops
    frames, compare with the displayed list and not with every frame in the file.
    """

    def __init__(self, spec: WindowSpec, case: str) -> None:
        self.spec = spec
        self.case = case
        self.generation = 0
        self._pts: list[int] = []

    def show(self, case: str, pts: int, generation: int) -> None:
        """Record a displayed frame. Repeating the current frame, as in a pause, is allowed."""
        if case != self.case:
            raise ValueError("Frame belongs to another case")
        if generation != self.generation:
            raise ValueError("Frame was requested before the last seek or case switch")
        if type(pts) is not int:
            raise ValueError("Times must be integer ticks")
        if self._pts and pts < self._pts[-1]:
            raise ValueError("Playback moved backwards without a seek")
        if not self._pts or pts > self._pts[-1]:
            self._pts.append(pts)
            keep = pts - (self.spec.steps - 1) * self.spec.stride - self.spec.max_age
            del self._pts[:max(0, bisect_right(self._pts, keep - 1))]

    def seek(self) -> None:
        """Forget the history. Frames shown before a jump are not evidence after it."""
        self._pts.clear()
        self.generation += 1

    def switch(self, case: str) -> None:
        self.case = case
        self.seek()

    def window(self) -> Window | None:
        """Select at the displayed frame. None means that nothing has been shown yet."""
        if not self._pts:
            return None
        return _select(self._pts, self._pts[-1], self.spec)
