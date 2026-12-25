"""Artificial images and polygons only."""
import numpy as np
import pytest
from PIL import Image

from surgcoach.research.instance_masks import group_instances, instance_sample

SIZE = (80, 40)
FULL = (0, 0, 80, 40)
CLASSES = {"grasper": 1, "hook": 2}


def rect(x0, y0, x1, y1, label="grasper", group=1):
    return {"label": label, "group_id": group, "shape_type": "polygon",
            "points": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}


def sample(shapes, crop=FULL, output=SIZE, **change):
    pixels = np.zeros((40, 80, 3), dtype=np.uint8)
    pixels[5:16, 10:31] = 255
    args = dict(declared_size=SIZE, class_ids=CLASSES, crop=crop, output=output)
    return instance_sample(Image.fromarray(pixels), shapes, **{**args, **change})


def test_two_polygons_of_one_group_make_one_mask():
    out = sample([rect(2, 2, 8, 8), rect(40, 20, 60, 30), rect(10, 30, 20, 35, group=2), rect(10, 5, 30, 15, "hook")])
    assert out["class_id"].tolist() == [1, 1, 2] and out["status"] == "complete"
    assert out["masks"][0, 5, 5] and out["masks"][0, 25, 50] and not out["masks"][0, 25, 20]
    assert not (out["masks"][0] & out["masks"][1]).any()


def test_overlapping_polygons_of_one_instance_are_joined_not_subtracted():
    out = sample([rect(10, 10, 40, 30), rect(20, 15, 30, 25)])
    assert out["masks"].shape[0] == 1 and out["masks"][0, 20, 25]


@pytest.mark.parametrize("crop, output", [(FULL, (80, 40)), (FULL, (40, 40)), ((5, 0, 45, 20), (80, 40)),
                                          (FULL, (160, 80))])
def test_mask_and_image_stay_aligned(crop, output):
    out = sample([rect(10, 5, 30, 15)], crop=crop, output=output)
    bright = out["image"][..., 0] > 127
    mask = out["masks"][0]
    # Nearest and bilinear may round one edge pixel differently. A shift would exceed that.
    for a, b in zip(np.nonzero(mask), np.nonzero(bright)):
        assert abs(a.min() - b.min()) <= 1 and abs(a.max() - b.max()) <= 1


def test_one_bad_polygon_rejects_its_instance_and_marks_the_record():
    crossed = {**rect(0, 0, 1, 1), "points": [[10, 10], [30, 20], [30, 10], [10, 20]]}
    out = sample([rect(2, 2, 8, 8), crossed, rect(10, 5, 30, 15, "hook")])
    assert out["class_id"].tolist() == [2]
    assert (out["status"], out["rejected"]) == ("incomplete", ["self_crossing"])


def test_empty_cropped_and_tiny_targets_are_told_apart():
    empty = sample([])
    assert empty["status"] == "no_polygons" and empty["masks"].shape == (0, 40, 80)
    gone = sample([rect(60, 30, 70, 38)], crop=(0, 0, 40, 20))
    assert (gone["status"], gone["outside_crop"], len(gone["masks"])) == ("complete", 1, 0)
    half = sample([rect(30, 5, 50, 15)], crop=(0, 0, 40, 40), output=(40, 40))
    assert 0.4 < half["visible"][0] < 0.6
    tiny = sample([rect(1, 1, 2, 2)], output=(4, 2))
    assert (tiny["status"], tiny["rejected"]) == ("incomplete", ["lost_in_resize"])


@pytest.mark.parametrize("shapes, change", [
    ([rect(2, 2, 8, 8, "clamp")], {}), ([rect(2, 2, 8, 8)], {"declared_size": (40, 80)}),
    ([rect(2, 2, 8, 8)], {"crop": (0, 0, 81, 40)}), ([rect(2, 2, 8, 8)], {"output": (0, 40)}),
    ([rect(2, 2, 8, 8, group=None), rect(20, 2, 28, 8, group=None)], {}),
    ([rect(2, 2, 8, 8, group="1")], {}), ([{**rect(2, 2, 8, 8), "shape_type": "circle"}], {})])
def test_unclear_input_is_refused(shapes, change):
    with pytest.raises(ValueError):
        sample(shapes, **change)


def test_a_single_polygon_may_miss_its_group():
    assert list(group_instances([rect(2, 2, 8, 8, group=None)])) == [("grasper", None)]
