"""Read past frames from a one-second cache without filling gaps (M07 candidate).

The released V1.0 and V2.0 loaders clamp times before zero to frame 0 and replace a
missing frame with the current one. The model then sees a still image as if it were
history. Those loaders stay unchanged so that old results can be reproduced. This
module leaves the slot empty and says so in a mask.

Frame availability and label availability are different facts. A past image may be used
when its frame exists, even if no action was listed for that second.
"""
from __future__ import annotations

from collections.abc import Callable, Collection

import numpy as np


def history_seconds(cached: Collection[int], second: int, steps: int) -> list[int | None]:
    """Return ``[second - steps + 1 .. second]``, with None where no frame is cached.

    A time before zero is always empty, even when the cache wrongly lists it. Otherwise a
    reader backed by an array would return its last frame, which is the future.
    """
    if type(second) is not int or second < 0 or type(steps) is not int or steps < 1:
        raise ValueError("Expected second >= 0 and steps >= 1 as integers")
    if second not in cached:
        raise ValueError("The frame of the labelled second itself is not cached")
    return [s if s >= 0 and s in cached else None for s in range(second - steps + 1, second + 1)]


def load_history(
    read: Callable[[int], np.ndarray], cached: Collection[int], second: int, steps: int
) -> tuple[np.ndarray, np.ndarray]:
    """Stack the slots from oldest to newest and return a mask of real frames.

    Empty slots hold zeros. ``read`` is called only for a cached second in the window.
    A model must use the mask, because zero is also a possible pixel value after
    normalization.
    """
    slots = history_seconds(cached, second, steps)
    current = np.asarray(read(second))
    frames = np.zeros((steps, *current.shape), dtype=current.dtype)
    frames[-1] = current
    for i, slot in enumerate(slots[:-1]):
        if slot is not None:
            frame = np.asarray(read(slot))
            if frame.shape != current.shape or frame.dtype != current.dtype:
                raise ValueError("Frames of one window must share shape and type")
            frames[i] = frame
    return frames, np.array([slot is not None for slot in slots])


def silent_fills(cached: Collection[int], seconds: Collection[int], steps: int) -> dict[str, int]:
    """Count the windows and slots that the released loaders would fill without a warning.

    ``cached`` must contain every second in ``seconds``.
    """
    windows = slots = 0
    for second in seconds:
        empty = history_seconds(cached, second, steps).count(None)
        windows += empty > 0
        slots += empty
    return {"windows": windows, "slots": slots}
