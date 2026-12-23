"""Numbered synthetic frames only."""
import numpy as np
import pytest

from surgcoach.data.causal_history import history_seconds, load_history, silent_fills
from surgcoach.data.multitask_v2 import MultiTaskSurgicalDataset


def reader(log=None, bad=None):
    def read(second):
        if log is not None:
            log.append(second)
        return np.full((3, 2, 2), second + 100 if second != bad else 0, dtype=np.uint8 if second != bad else np.float32)
    return read


def test_start_and_gap_stay_empty():
    cached = {0, 1, 2, 5, 6, 7}
    assert history_seconds(cached, 1, 4) == [None, None, 0, 1]
    frames, mask = load_history(reader(), cached, 6, 4)
    assert mask.tolist() == [False, False, True, True]
    assert frames[:, 0, 0, 0].tolist() == [0, 0, 105, 106]


def test_later_frames_never_matter_and_are_never_read():
    log = []
    before = load_history(reader(log), {3, 4, 5}, 5, 3)
    assert max(log) == 5 and min(log) == 3
    after = load_history(reader(), {3, 4, 5, 6, 7, 99}, 5, 3)
    assert all(np.array_equal(a, b) for a, b in zip(before, after))


def test_the_fills_of_the_released_loader_are_counted(tmp_path):
    assert silent_fills({0, 1, 2, 3}, [0, 1, 2, 3], 3) == {"windows": 2, "slots": 3}
    assert silent_fills({0, 1, 2, 3}, [3], 1) == {"windows": 0, "slots": 0}
    # The behaviour that is counted: a time before zero becomes 0 and a gap becomes the current frame.
    for second in (0, 5):
        (tmp_path / f"{second:06d}.jpg").touch()
    current = tmp_path / "000005.jpg"
    resolve = MultiTaskSurgicalDataset._resolve_frame_path
    assert resolve(None, tmp_path, -2, ".jpg", current).name == "000000.jpg"
    assert resolve(None, tmp_path, 4, ".jpg", current) == current


@pytest.mark.parametrize("second, steps", [(4, 3), (-1, 3), (True, 3), (5, 0), (5, 2.0)])
def test_invalid_requests_are_refused(second, steps):
    with pytest.raises(ValueError):
        history_seconds({1, 5}, second, steps)


def test_mixed_frames_are_refused():
    with pytest.raises(ValueError):
        load_history(reader(bad=1), {1, 2}, 2, 2)


def test_a_negative_cache_entry_is_never_read():
    source, calls = np.arange(4).reshape(4, 1), []
    frames, mask = load_history(lambda i: calls.append(i) or source[i], {-2, -1, 0, 1}, 1, 4)
    assert calls == [1, 0] and mask.tolist() == [False, False, True, True]
    assert frames[:, 0].tolist() == [0, 0, 0, 1]
    assert silent_fills({-1, 0}, [0], 2) == {"windows": 1, "slots": 1}
