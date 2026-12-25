"""Build instance masks from polygon records (X04 and X08).

One instrument can be drawn as several polygons that share a label and a group
number. They form one mask. If any of them is rejected, the whole instance is
rejected, because a partial mask would teach that the rest is background.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
from PIL import Image, ImageDraw

from surgcoach.research.polygon_geometry import review_polygon


def group_instances(shapes: Sequence[Mapping[str, object]]) -> dict[tuple[str, int | None], list]:
    """Group polygons by (label, group_id), in order of first appearance.

    A missing group number is accepted for a class with one polygon only. Otherwise it is
    unknown whether the polygons show one instrument or several.
    """
    groups: dict[tuple[str, int | None], list] = {}
    for shape in shapes:
        label, number = shape.get("label"), shape.get("group_id")
        if not isinstance(label, str) or not label.strip() or not (number is None or type(number) is int):
            raise ValueError("Each shape needs a label and an integer or empty group_id")
        if shape.get("shape_type", "polygon") != "polygon":
            raise ValueError("Only polygon shapes are supported")
        groups.setdefault((label, number), []).append([tuple(p) for p in shape["points"]])
    for (label, number), polygons in groups.items():
        same = sum(len(v) for (other, _), v in groups.items() if other == label)
        if number is None and same > 1:
            raise ValueError("Several polygons of one class have no group_id")
    return groups


def _raster(polygons: Sequence, size: tuple[int, int]) -> np.ndarray:
    mask = np.zeros((size[1], size[0]), dtype=bool)
    for polygon in polygons:
        # One canvas each: polygons of one instance are joined, never subtracted.
        canvas = Image.new("1", size)
        ImageDraw.Draw(canvas).polygon(polygon, fill=1, outline=1)
        mask |= np.asarray(canvas)
    return mask


def instance_sample(
    image: Image.Image,
    shapes: Sequence[Mapping[str, object]],
    *,
    declared_size: tuple[int, int],
    class_ids: Mapping[str, int],
    crop: tuple[int, int, int, int],
    output: tuple[int, int],
) -> dict[str, object]:
    """Cut one image and its instance masks with the same crop and output size.

    ``status`` tells the caller what the target can support:

    - ``complete``: every annotated instance is present.
    - ``incomplete``: an instance was rejected. ``rejected`` gives the reasons. Do not use the
      record as a full target, because the missing instrument would count as background.
    - ``no_polygons``: nothing was drawn. This does not prove that no instrument is visible.

    ``outside_crop`` counts instances that left the crop. ``visible`` is the share of each
    kept mask that lies inside the crop.
    """
    if image.size != declared_size:
        raise ValueError("The image header does not match the annotation size")
    left, top, right, bottom = crop
    if any(type(v) is not int for v in (*crop, *output)) or min(output) < 1 or not (
            0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
        raise ValueError("Crop must lie inside the image and output must be positive")
    groups = group_instances(shapes)
    unknown = {label for label, _ in groups} - set(class_ids)
    if unknown:
        raise ValueError(f"{len(unknown)} labels are not in the class map")
    masks, labels, visible, rejected, outside = [], [], [], [], 0
    for (label, _), polygons in groups.items():
        reasons = [r for r in (review_polygon(p, image.size) for p in polygons) if r]
        if reasons:
            rejected.append(reasons[0])
            continue
        native = _raster(polygons, image.size)
        cut = native[top:bottom, left:right]
        small = np.asarray(Image.fromarray(cut).resize(output, Image.Resampling.NEAREST))
        if not small.any():
            outside += not cut.any()
            if cut.any():
                rejected.append("lost_in_resize")
            continue
        masks.append(small)
        labels.append(class_ids[label])
        visible.append(float(cut.sum() / native.sum()))
    rgb = image.convert("RGB").crop(crop).resize(output, Image.Resampling.BILINEAR)
    return {
        "image": np.asarray(rgb),
        "masks": np.stack(masks) if masks else np.zeros((0, output[1], output[0]), dtype=bool),
        "class_id": np.array(labels, dtype=np.int64),
        "visible": np.array(visible, dtype=np.float32),
        "status": "no_polygons" if not groups else "incomplete" if rejected else "complete",
        "rejected": sorted(rejected),
        "outside_crop": outside,
    }
