"""Compare the cache with the source videos on several training recordings, and measure what resizing loses.

Recordings are chosen by rule from the cache metadata: every source size, then short, middle and long
recordings. Only training recordings that are not on hold are opened. The report has no image.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

import numpy as np

from scripts.run_real_data_check import _as_cached, compare_with_source
from surgcoach.data.cache_audit import CACHE_META_NAME
from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_file
from surgcoach.data.splits import SPLIT_SHA256, frozen_split_of
from surgcoach.data.two_structures import HELD_SURGERIES

# Width and height that an image of the given source shape gets under each option.
OPTIONS = {
    "squash_256": lambda w, h: (256, 256),
    "fit_256": lambda w, h: (256, round(256 * h / w)),
    "short_side_256": lambda w, h: (round(256 * w / h), 256),
    "squash_384": lambda w, h: (384, 384),
    "short_side_384": lambda w, h: (round(384 * w / h), 384),
}


def choose(meta: dict[str, dict], number: int) -> list[str]:
    split_of = frozen_split_of()
    pool = sorted((m["saved_frames"], v) for v, m in meta.items() if split_of[v] == "train" and v not in HELD_SURGERIES)
    chosen = []
    for size in sorted({(meta[v]["source_width"], meta[v]["source_height"]) for _, v in pool}):
        fits = [v for _, v in pool if (meta[v]["source_width"], meta[v]["source_height"]) == size]
        chosen.append(fits[len(fits) // 2])
    rest = [v for _, v in pool if v not in chosen]
    chosen += [rest[i] for i in np.linspace(0, len(rest) - 1, max(0, number - len(chosen)), dtype=int)]
    return chosen


def detail_kept(source, size: tuple[int, int]) -> dict[str, float]:
    """Resize, store as JPEG, scale back and compare with the source. 1.0 means nothing is lost."""
    from PIL import Image

    small = Image.fromarray(_as_cached(source.resize(size, Image.Resampling.BILINEAR)).astype(np.uint8))
    back = np.asarray(small.resize(source.size, Image.Resampling.BICUBIC).convert("L"), dtype=np.float32)
    full = np.asarray(source.convert("L"), dtype=np.float32)
    result = {"mean_error": float(np.abs(back - full).mean())}
    for name, axis in (("horizontal", 1), ("vertical", 0)):
        a, b = np.diff(full, axis=axis), np.diff(back, axis=axis)
        result[f"{name}_edge_energy_kept"] = float((b ** 2).sum() / max(1e-6, (a ** 2).sum()))
    return result


def main() -> None:
    import av

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--videos-dir", type=Path, required=True)
    parser.add_argument("--cache-root", type=Path, required=True, help="Unpacked cache")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--number", type=int, default=10)
    parser.add_argument("--seconds", type=int, default=48)
    args = parser.parse_args()
    ensure_safe_output_dir(args.out.parent, raw_root=args.videos_dir).mkdir(parents=True, exist_ok=True)
    meta = {}
    for path in sorted(args.cache_root.glob("video*/_cache_meta.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        meta[path.parent.name] = {k: v for k, v in record.items() if k != "frame_sha256"}
    base = {"split_sha256": SPLIT_SHA256, "seconds_asked": args.seconds}
    report = json.loads(args.out.read_text(encoding="utf-8")) if args.out.is_file() else {**base, "recordings": {}}
    chosen = choose(meta, args.number)
    if {k: report.get(k) for k in base} != base or not set(report["recordings"]) <= set(chosen):
        raise SystemExit("The report belongs to another run. Write a new file")
    sizes: dict[str, int] = {}
    for m in meta.values():
        name = f"{m['source_width']}x{m['source_height']} at {m['source_fps']}"
        sizes[name] = sizes.get(name, 0) + 1
    report["source_sizes_all_80"] = sizes
    for video in chosen:
        cache = sha256_file(args.cache_root / video / CACHE_META_NAME)  # Holds the digest of every image.
        if report["recordings"].get(video, {}).get("cache_meta_sha256") == cache:
            continue
        images = meta[video]["saved_frames"]
        seconds = np.unique(np.linspace(1, images - 3, args.seconds, dtype=int)).tolist()
        with tempfile.TemporaryDirectory() as temp:
            local = Path(shutil.copyfile(args.videos_dir / f"{video}.mp4", Path(temp) / f"{video}.mp4"))
            parity = compare_with_source(local, args.cache_root / video, seconds)
            kept: dict[str, list[dict[str, float]]] = {name: [] for name in OPTIONS}
            with av.open(str(local)) as box:
                stream = box.streams.video[0]
                for second in seconds[::4]:
                    box.seek(int(second / stream.time_base), stream=stream, backward=False, any_frame=False)
                    frame = next(box.decode(stream), None)
                    if frame is not None:
                        source = frame.to_image().convert("RGB")
                        for name, shape in OPTIONS.items():
                            kept[name].append(detail_kept(source, shape(*source.size)))
        m = meta[video]
        report["recordings"][video] = {
            "cache_meta_sha256": cache, "source": [m["source_width"], m["source_height"], m["source_fps"]], "images": images, "parity": parity,
            "resize": {name: {k: float(np.mean([r[k] for r in rows])) for k in rows[0]} for name, rows in kept.items() if rows}}
        args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
        print(video, json.dumps(report["recordings"][video]), flush=True)
    wrong = sorted(v for v, r in report["recordings"].items() if r["parity"]["status"] != "OK")
    if wrong:
        raise SystemExit(f"Not shown to match the source: {wrong}")


if __name__ == "__main__":
    main()
