"""Artificial polygons with known corners only."""
import math

import pytest

from surgcoach.research.polygon_geometry import area, geometry_summary, map_polygon, review_polygon

BOX = [(10, 10), (30, 10), (30, 20), (10, 20)]
SIZE = (100, 50)


@pytest.mark.parametrize("polygon,size,reason", [
    (BOX, SIZE, None), (BOX, None, "missing_dimensions"), ([(0, 0), (100, 0), (100, 50), (0, 50)], SIZE, None),
    ([(10, 10), (101, 10), (30, 20)], SIZE, "outside_canvas"), ([(-1, 0), (5, 0), (5, 5)], SIZE, "outside_canvas"),
    ([(10, 10), (30, 10), (10, 10)], SIZE, "too_few_points"), ([], SIZE, "too_few_points"),
    ([(0, 0), (10, 10), (20, 20)], SIZE, "zero_area"), ([(10, 10), (30, 20), (30, 10), (10, 20)], SIZE, "self_crossing"),
    ([(10, 10), (math.nan, 10), (30, 20)], SIZE, "malformed"), ([(10, 10, 1), (30, 10), (30, 20)], SIZE, "malformed"),
    ([(1, 1), (True, 5), (9, 9)], SIZE, "malformed"),
    ([(0, 0), (40, 0), (40, 40), (20, 10), (0, 40)], SIZE, None)])
def test_reasons(polygon, size, reason):
    assert review_polygon(polygon, size) == reason


@pytest.mark.parametrize("polygon, reason", [
    ([(0, 0), (10, 10), (20, 0), (20, 20), (10, 10), (0, 20)], "self_touching"),
    ([(0, 0), (20, 0), (20, 20), (10, 0), (0, 20)], "self_touching"),
    ([(0, 10), (20, 10), (20, 20), (10, 10), (10, 0), (0, 0)], "self_touching"),
    ([(0, 0), (30, 0), (10, 0), (10, 10)], "self_touching"),
    ([(0, 0), (10, 0), (10, 10), (5, 10), (5, 20), (5, 10), (0, 10)], "self_touching"),
    ([*BOX, BOX[0]], None), ([BOX[0], *BOX, BOX[0], BOX[0]], None),
    ([(0, 0), (5, 0), (10, 0), (10, 10), (0, 10)], None), ([1, 2, 3], "malformed"), ([None] * 3, "malformed")])
def test_contacts_and_repeated_points(polygon, reason):
    assert review_polygon(polygon, SIZE) == reason
    if reason != "malformed":
        for k in range(len(polygon) - (polygon[0] == polygon[-1])):
            ring = polygon[:-1] if polygon[0] == polygon[-1] else polygon
            assert review_polygon(ring[k:] + ring[:k], SIZE) == reason
            assert review_polygon((ring[k:] + ring[:k])[::-1], SIZE) == reason


def test_numpy_coordinates_are_numbers():
    np = pytest.importorskip("numpy")
    for kind in (np.int64, np.float32):
        assert review_polygon(np.array(BOX, dtype=kind), SIZE) is None


def test_dimensions_are_never_swapped_or_guessed():
    tall = [(10, 60), (20, 60), (20, 80)]
    assert review_polygon(tall, (100, 50)) == "outside_canvas"
    assert review_polygon(tall, (50, 100)) is None
    for size in ((0, 50), (100.0, 50), (100, 50, 3)):
        with pytest.raises(ValueError):
            review_polygon(BOX, size)


def test_records_and_polygons_are_counted_apart():
    report = geometry_summary([([BOX, BOX], SIZE), ([BOX, [(0, 0)]], SIZE), ([BOX], None), ([], SIZE)])
    assert report["records"] == {"clean": 1, "has_rejected_polygon": 2, "no_polygons": 1}
    assert report["polygons"] == {"missing_dimensions": 1, "too_few_points": 1, "valid": 3}


def test_mapping_matches_known_corners_and_area():
    mapped, inside = map_polygon(BOX, crop=(10, 0, 50, 50), output=(80, 25))
    assert inside and mapped == [(0, 5), (40, 5), (40, 10), (0, 10)]
    assert area(mapped) == area(BOX) * (80 / 40) * (25 / 50)


def test_mapping_matches_a_resized_image():
    np, image = pytest.importorskip("numpy"), pytest.importorskip("PIL.Image")
    draw = pytest.importorskip("PIL.ImageDraw")
    native = image.new("L", (100, 50))
    draw.Draw(native).rectangle((10, 10, 29, 19), fill=1)
    crop = (4, 2, 84, 42)
    moved = np.asarray(native.crop(crop).resize((160, 80), image.Resampling.NEAREST))
    (x0, y0), _, (x1, y1), _ = map_polygon(BOX, crop=crop, output=(160, 80))[0]
    ys, xs = np.nonzero(moved)
    assert (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1) == (x0, y0, x1, y1)
    assert set(np.unique(moved)) == {0, 1}


def test_a_point_outside_the_crop_is_reported():
    mapped, inside = map_polygon(BOX, crop=(20, 0, 60, 50), output=(40, 50))
    assert not inside and min(x for x, _ in mapped) == -10
    with pytest.raises(ValueError, match="finite"):
        map_polygon([(math.nan, 0), (1, 1), (2, 0)], crop=(0, 0, 9, 9), output=(9, 9))
    for bad in ({"crop": (5, 0, 5, 9), "output": (1, 1)}, {"crop": (0, 0, 9, 9), "output": (0, 1)}):
        with pytest.raises(ValueError):
            map_polygon(BOX, **bad)
