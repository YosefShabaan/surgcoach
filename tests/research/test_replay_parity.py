"""Numbered synthetic frames only. No source recording is read."""
import random

import numpy as np
import pytest

from surgcoach.research.causal_window import ReplayWindow, WindowSpec, select_window
from surgcoach.research.preprocess import PreprocessSpec, compare_rgb, jpeg_round_trip, resize_rgb, to_tensor_array

# 25 FPS in a 90 kHz time base: 3,600 ticks a frame, 90,000 a second.
FRAME, SECOND = 3600, 90_000
SPEC = WindowSpec(steps=3, stride=SECOND, max_age=FRAME)
FRAMES = [i * FRAME for i in range(0, 25 * 7)]


def play(frames, spec=SPEC, case="case_a"):
    replay = ReplayWindow(spec, case)
    for pts in frames:
        replay.show(case, pts, replay.generation)
        yield pts, replay


def test_replay_matches_offline_at_every_frame_with_gaps():
    rng = random.Random(7)
    for spec in (SPEC, WindowSpec(1, SECOND, FRAME), WindowSpec(8, SECOND, 5 * FRAME), WindowSpec(3, SECOND, 0)):
        frames = [f for f in FRAMES if rng.random() > 0.3]
        for pts, replay in play(frames, spec):
            assert replay.window() == select_window(frames, pts, spec)


def test_later_frames_cannot_change_an_earlier_window():
    anchor = 5 * SECOND + 3 * FRAME
    before = select_window(FRAMES, anchor, SPEC)
    changed = [f for f in FRAMES if f <= anchor] + [f + 1 for f in FRAMES if f > anchor]
    assert select_window(changed, anchor, SPEC) == before
    assert max(p for p in before.pts if p is not None) <= anchor


def test_future_frame_in_the_same_second_is_not_used():
    # The cutoff falls between two frames of second 4. Rounding to a second would leak.
    cutoff = 4 * SECOND + FRAME - 1
    assert select_window(FRAMES, cutoff, SPEC).pts[-1] == 4 * SECOND


def test_warm_up_and_gap_stay_missing():
    first = select_window(FRAMES, 0, SPEC)
    assert first.pts == (None, None, 0) and first.mask == (False, False, True) and first.ready
    gap = [f for f in FRAMES if not 3 * SECOND - FRAME <= f <= 3 * SECOND]
    assert select_window(gap, 4 * SECOND, SPEC).pts == (2 * SECOND, None, 4 * SECOND)
    assert not select_window(gap, 3 * SECOND, SPEC).ready


def test_single_step_and_three_steps_share_the_anchor_frame():
    one = WindowSpec(1, SECOND, FRAME)
    for cutoff in range(0, 6 * SECOND, 7 * FRAME // 2):
        assert select_window(FRAMES, cutoff, one).pts[-1] == select_window(FRAMES, cutoff, SPEC).pts[-1]


def test_seek_pause_and_case_switch():
    replay = list(play(FRAMES[:101]))[-1][1]
    full = replay.window()
    replay.show("case_a", 4 * SECOND, 0)
    assert replay.window() == full and all(full.mask) and replay.generation == 0

    replay.seek()
    assert replay.window() is None and replay.generation == 1
    with pytest.raises(ValueError, match="before the last seek"):
        replay.show("case_a", 4 * SECOND + FRAME, 0)
    replay.show("case_a", 2 * SECOND, 1)
    assert replay.window().pts == (None, None, 2 * SECOND)

    replay.switch("case_b")
    assert replay.generation == 2 and replay.window() is None
    with pytest.raises(ValueError, match="another case"):
        replay.show("case_a", 3 * SECOND, 2)


def test_dropped_frames_match_the_displayed_list():
    shown = [f for i, f in enumerate(FRAMES[:120]) if i % 4 != 1]
    for pts, replay in play(shown):
        assert replay.window() == select_window(shown, pts, SPEC)


def test_playback_errors():
    replay = ReplayWindow(SPEC, "case_a")
    replay.show("case_a", 2 * SECOND, 0)
    with pytest.raises(ValueError, match="backwards"):
        replay.show("case_a", SECOND, 0)
    for bad in (1.0, True):
        with pytest.raises(ValueError, match="integer"):
            ReplayWindow(SPEC, "case_a").show("case_a", bad, 0)
        with pytest.raises(ValueError, match="integer"):
            select_window([0], bad, SPEC)
        with pytest.raises(ValueError, match="integer"):
            select_window([bad], 5, SPEC)
    with pytest.raises(ValueError, match="increasing"):
        select_window([0, 0], 0, SPEC)
    for bad in ((0, 1, 0), (1, 0, 0), (1, 1, 1), (3, 10, -1), (3.0, 10, 1)):
        with pytest.raises(ValueError):
            WindowSpec(*bad)


def test_history_stays_bounded():
    replay = list(play(FRAMES))[-1][1]
    assert len(replay._pts) <= 2 * 25 + 2


def picture(height, width, seed=0):
    """Smooth colour fields with an edge and mild noise, closer to video than pure noise."""
    y, x = np.mgrid[0:height, 0:width] / max(height, width)
    base = np.stack([150 + 80 * np.sin(5 * x + 2 * y), 70 + 50 * np.cos(4 * y), 60 + 40 * np.sin(6 * x * y)], -1)
    base[height // 3: height // 3 + height // 20] = 210
    noise = np.random.default_rng(seed).normal(0, 3, base.shape)
    return np.clip(base + noise, 0, 255).astype(np.uint8)


@pytest.mark.parametrize("shape", [(480, 854), (1080, 1920)])
def test_cache_and_replay_use_the_same_resize(shape):
    frame = picture(*shape)
    small = resize_rgb(frame)
    assert small.shape == (256, 256, 3)
    # Without JPEG the two paths are identical bit for bit.
    assert np.array_equal(to_tensor_array(frame), to_tensor_array(small))
    # JPEG is the only difference. This bounds the synthetic picture and sets no real tolerance.
    delta = compare_rgb(small, jpeg_round_trip(small))
    assert 0 < delta["max"] <= 40 and delta["mean"] < 2.5


def test_transform_matches_the_training_loader():
    transforms = pytest.importorskip("torchvision.transforms")
    from PIL import Image
    from surgcoach.data.two_structures import get_default_transforms
    assert transforms
    for shape in ((480, 854), (256, 256)):
        frame = picture(*shape)
        expected = get_default_transforms("val", 256)(Image.fromarray(frame)).numpy()
        assert np.abs(expected - to_tensor_array(frame)).max() < 1e-5


def test_spec_digest_and_bad_input():
    assert PreprocessSpec().digest() == PreprocessSpec().digest() != PreprocessSpec(size=224).digest()
    for bad in (np.zeros((4, 4, 3)), np.zeros((4, 4), np.uint8), np.zeros((4, 4, 4), np.uint8)):
        with pytest.raises(ValueError):
            resize_rgb(bad)
    image = np.zeros((4, 4, 3), np.uint8)
    for change in ({"aspect": "crop"}, {"interpolation": "nearest"}, {"color": "BGR"}, {"layout": "HWC"}):
        with pytest.raises(ValueError):
            resize_rgb(image, PreprocessSpec(**change))
    for other in (image[:2], image.astype(np.float32)):
        with pytest.raises(ValueError):
            compare_rgb(image, other)
