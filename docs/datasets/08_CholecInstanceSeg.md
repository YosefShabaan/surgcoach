# 08 · CholecInstanceSeg

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../PROJECT_STATUS.md)

**Readiness** · P3 · Geometry inspected in memory. Image overlay and loader validation pending.

**Purpose** · Evaluate instrument localization and possible review overlays once image-space geometry is reliable.

## Inputs and evidence

Source records reference image canvases and one or more polygon instances. Preserve native coordinates, image ID, class and instance identity along with any transformation.

**Evidence trail** · Notebook 08, section 01 and its geometry audit. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Source inventory | 41,933 records. | A record may contain several polygons. |
| Geometry test | 44,069 polygons rasterized in memory. | No native-image overlay was validated in this check. |
| Open geometry issues | 17,930 records lacked canvas dimensions. Another 828 had out-of-canvas coordinates. | Record counts cannot be subtracted from polygon counts. |

## Cleaning decisions and open risks

- Do not borrow dimensions from an unrelated recording or silently clip a polygon. Use verified image dimensions and preserve the original geometry with any proposed repair.
- Reject unsupported geometry with a reason. Keep derivatives on the same parent split. A plausible mask alone cannot establish correct image identity.

## Remaining work and dependencies

- [ ] [X04 #27](https://github.com/YosefShabaan/surgcoach/issues/27) · Resolve dimensions from authorized originals, classify malformed geometry, produce an exclusion ledger and inspect aligned overlays before and after transforms.
- [ ] [X08 #35](https://github.com/YosefShabaan/surgcoach/issues/35) · Freeze an operation-grouped split and class map. Implement the paired image and instance-mask loader with deterministic validation settings and explicit handling for missing or invalid targets.

## Geometry check plan

`surgcoach.research.polygon_geometry` is tested on artificial polygons and on the small public sample below. It was not run on the full source records.

1. Read width and height from the original image header, matched by image identity. A record without that stays rejected as `missing_dimensions`. Swapped or borrowed sizes are never tried.
2. Run `geometry_summary`. Records and polygons are counted apart. Compare the result with the 17,930 and 828 records above and explain any difference.
3. Map accepted polygons with `map_polygon`, using the same crop and size as the image. A polygon that leaves the crop is flagged. Then cut its raster mask with the image, using nearest-neighbour resize.
4. An authorized person inspects native overlays from several operations, including records near the canvas edge. Agree on the sample before opening images. Correct geometry does not prove that the image is the right one.

The check separates `self_crossing` from `self_touching`. A touching shape can be a real mask with a bridge around a hole, so it waits for the overlay and is not counted as valid. A wrong instance also needs the overlay.

## Check on the authors' public sample, 23 December 2026

The source repository contains ten sample frames from recording 03, which is in frozen training. This is the first run on real annotations and images.

| Check | Result |
| --- | --- |
| Image header against annotation size | Equal in all ten frames |
| Polygons | 25, all accepted. One frame has none |
| Instruments | 23. In two frames, two polygons share a label and a group number and show one instrument |
| Our masks against the authors' sample maps | Overlap (IoU) 0.996 to 1.0 in seven frames, 0.908 and 0.864 in the two frames with a split instrument |
| Crop and resize | A polygon mapped with its image matched the resized mask with IoU 0.950 to 0.987 |

- **Join polygons by label and group number.** Counting each polygon as an instrument gives too many. In the two weaker frames, the authors' sample map leaves out one polygon of the split instrument. Their own conversion code joins such polygons, so the reason is unknown. We follow the annotation.
- **Reject the whole instrument if one of its polygons is bad.** A partial mask teaches that the rest is background.
- **A frame without polygons is not proof of an empty scene.** Keep it apart until the source defines it.

`surgcoach.research.instance_masks.instance_sample` applies these rules and returns the image, masks, classes and a status. It ran on all ten frames, whole and cropped, and gave 23 instruments each time. Ten frames from one recording do not test the 17,930 records without dimensions or the 828 outside the canvas.

## Validation and definition of done

- Check native dimensions, valid bounds and nonempty accepted masks. Use an artificial polygon with known corners to verify identical image and label geometry through crop and resize. Preserve categorical mask IDs through interpolation.
- Require zero parent overlap, an approved real batch and counts by accepted or rejected reason. Do not expose identifiable overlays in public reports.

**Release decision** · Overlay and training use remain on hold until the native-image check and grouped loader validation pass.

**Next action** · AI1 with SW1 — Trace missing dimensions to their original image index and test an authorized overlay.
