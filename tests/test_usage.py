from types import SimpleNamespace

import numpy as np
import pytest

from surgcoach.data import usage


def data(split="train"):
    seconds = [("a", 0, "1"), ("a", 1, "1"), ("a", 2, "1"), ("a", 3, "2"), ("a", 9, "1"), ("b", 4, "1")]
    return SimpleNamespace(rows=[{"video_id": v, "timestamp_sec": str(t), "target": y, "split": split} for v, t, y in seconds])


def test_weights_help_rare_classes_and_short_runs():
    assert usage.sampling_weights(data(), "sqrt_class") == pytest.approx([5 ** -0.5] * 3 + [1.0] + [5 ** -0.5] * 2)
    # Seconds 0 to 2 are one run. The gap before second 9 and the other recording start new ones.
    assert usage.sampling_weights(data(), "run") == pytest.approx([1 / 3] * 3 + [1, 1, 1])


def test_runs_do_not_depend_on_the_row_order():
    d = data()
    straight = usage.sampling_weights(d, "run")
    d.rows.reverse()
    assert usage.sampling_weights(d, "run") == pytest.approx(straight[::-1])


def test_only_training_is_resampled():
    with pytest.raises(ValueError, match="Only training"):
        usage.sampling_weights(data("val"), "run")
    with pytest.raises(ValueError, match="Choose"):
        usage.sampling_weights(data(), "equal")


def test_views_without_tissue_are_found():
    noise = np.random.default_rng(0).uniform(0, 0.2, (3, 32, 32))
    tissue = noise + np.array([0.6, 0.2, 0.2])[:, None, None]
    assert not usage.no_view(tissue, "phase")
    assert usage.no_view(np.zeros((3, 32, 32)), "phase")  # Black.
    assert usage.no_view(np.full((3, 32, 32), 0.5), "triplets")  # Flat.
    assert usage.no_view(noise + np.array([0.2, 0.4, 0.6])[:, None, None], "phase")  # Blue cloth.


def test_each_recording_counts_once():
    assert usage.recording_mean([1, 1, 1, 0], ["a", "a", "a", "b"]) == 0.5
    with pytest.raises(ValueError):
        usage.recording_mean([1], ["a", "b"])


def test_statistics_are_committed_for_both_sources():
    for task, images in (("phase", 115189), ("triplets", 51813)):
        mean, std = usage.normalization(task)
        assert len(mean) == len(std) == 3 and all(0 < v < 1 for v in mean + std)
        assert mean[0] > mean[1]  # The inside of the body is red.
    listed = usage.json.loads(usage.STATISTICS.read_text())
    assert (listed["cholec80"]["images"], listed["cholect50"]["images"]) == (115189, 51813)
