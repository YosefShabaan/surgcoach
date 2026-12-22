"""Classify polygons and map them with their image (X04).

Nothing is clipped, repaired or guessed. A polygon without verified image
dimensions is rejected. Points use pixel-edge coordinates, so a canvas of width W
spans 0 to W inclusive.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Sequence

Point = tuple[float, float]
Polygon = Sequence[Point]
REASONS = ("missing_dimensions", "malformed", "outside_canvas", "too_few_points", "zero_area", "self_crossing")


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def area(polygon: Polygon) -> float:
    """Unsigned shoelace area."""
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(polygon, [*polygon[1:], polygon[0]]))) / 2


def _side(a: Point, b: Point, c: Point) -> int:
    value = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return (value > 0) - (value < 0)


def _self_crossing(polygon: Polygon) -> bool:
    edges = list(zip(polygon, [*polygon[1:], polygon[0]]))
    for i, (a, b) in enumerate(edges):
        for c, d in edges[i + 2:len(edges) - (i == 0)]:
            if _side(a, b, c) * _side(a, b, d) < 0 and _side(c, d, a) * _side(c, d, b) < 0:
                return True
    return False


def review_polygon(polygon: Polygon, size: tuple[int, int] | None) -> str | None:
    """Return the first reason to reject a polygon, in ``REASONS`` order, or None.

    ``size`` is (width, height) from the verified native image. Only proper edge
    crossings are detected. Edges that touch are left for the overlay check.
    """
    if size is None:
        return "missing_dimensions"
    if any(type(v) is not int or v < 1 for v in size) or len(size) != 2:
        raise ValueError("Image size must be two positive integers")
    if any(len(p) != 2 or not all(_number(v) for v in p) for p in polygon):
        return "malformed"
    if any(not (0 <= x <= size[0] and 0 <= y <= size[1]) for x, y in polygon):
        return "outside_canvas"
    if len(set(map(tuple, polygon))) < 3:
        return "too_few_points"
    if _self_crossing(polygon):
        return "self_crossing"
    return "zero_area" if area(polygon) == 0 else None


def geometry_summary(records: Iterable[tuple[Sequence[Polygon], tuple[int, int] | None]]) -> dict[str, object]:
    """Count records and polygons separately. A record is clean only if every polygon passes."""
    polygons, records_by_state = Counter(), Counter()
    for shapes, size in records:
        reasons = [review_polygon(shape, size) for shape in shapes]
        polygons.update(reason or "valid" for reason in reasons)
        state = "no_polygons" if not reasons else "clean" if not any(reasons) else "has_rejected_polygon"
        records_by_state[state] += 1
    return {"records": dict(sorted(records_by_state.items())), "polygons": dict(sorted(polygons.items()))}


def map_polygon(
    polygon: Polygon, *, crop: tuple[int, int, int, int], output: tuple[int, int]
) -> tuple[list[Point], bool]:
    """Apply an image crop (left, top, right, bottom) and resize to a polygon.

    The second value is False when any point leaves the crop. The caller must then cut
    the rasterized mask together with the image. The polygon itself is not clipped.
    """
    left, top, right, bottom = crop
    if any(type(v) is not int for v in (*crop, *output)) or not (0 <= left < right and 0 <= top < bottom) \
            or min(output) < 1:
        raise ValueError("Crop and output must be valid integer sizes")
    sx, sy = output[0] / (right - left), output[1] / (bottom - top)
    inside = all(left <= x <= right and top <= y <= bottom for x, y in polygon)
    return [((x - left) * sx, (y - top) * sy) for x, y in polygon], inside
