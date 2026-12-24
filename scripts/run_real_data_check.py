"""Run the V1.1 image pipeline on real recordings and write an aggregate report.

Steps: expected frame counts, a smoke test on one training recording, a storage estimate,
the resumable cache for all recordings, and a DataLoader pass on real images and labels.
Each step stops the run when it fails. The report has counts only: no image, path or grade.

``--stage smoke`` stops after one recording. Run it first. ``--stage all`` continues.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import gc
import io
import json
import math
from pathlib import Path
import shutil
import signal
import threading
import time

import numpy as np

from scripts.extract_1fps_cache_v1 import extract_video_to_tar, main as extract_main
from surgcoach.data.cache_audit import archive_matches_size, inspect_video_tar, remove_orphan_folders, safe_unpack_tar, verify_cache_completeness
from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_file
from surgcoach.data.splits import SPLIT_SHA256

FPS = 25
HELD = ("video15", "video37")


def frame_counts(phase_dir: Path) -> dict[str, int]:
    """Count source frames from the phase files. The two held recordings have one extra row."""
    counts = {}
    for path in sorted(phase_dir.glob("video*-phase.txt")):
        video = path.name.split("-")[0]
        with path.open(encoding="utf-8") as handle:
            counts[video] = sum(1 for line in handle if line.strip()) - 1 - (video in HELD)
    return counts


OFFSETS = (-25, -12, -5, -2, -1, 0, 1, 2, 5, 12, 25)


def _as_cached(image, quality: int = 95) -> np.ndarray:
    """Give a source frame the same JPEG loss as the cache, so only real differences count."""
    from PIL import Image

    data = io.BytesIO()
    image.save(data, format="JPEG", quality=quality)
    return np.asarray(Image.open(data).convert("RGB"), dtype=np.float32)


def compare_with_source(mp4: Path, folder: Path, seconds: list[int], size: int = 256) -> dict[str, object]:
    """Compare cached seconds with the source at the same frame and at frames around it.

    Frames are found by their own timestamp, not by decode order. A second can show a shift
    only if the picture moves there. Such seconds are "moving". ``status`` is OK when at least
    three seconds move and each matches its own frame best.
    """
    import av
    from PIL import Image

    wanted = {s * FPS + d for s in seconds for d in OFFSETS}
    found, first = {}, None
    with av.open(str(mp4)) as container:
        for frame in container.decode(video=0):
            time_sec = float(frame.pts * frame.time_base)
            first = time_sec if first is None else first
            index = round((time_sec - first) * FPS)
            if index in wanted:
                image = frame.to_image().convert("RGB").resize((size, size), Image.Resampling.BILINEAR)
                found[index] = _as_cached(image)
            if index >= max(wanted):
                break
    moving = matched = 0
    same = []
    for s in seconds:
        cached = np.asarray(Image.open(folder / f"{s:06d}.jpg").convert("RGB"), dtype=np.float32)
        error = {d: float(np.abs(cached - found[s * FPS + d]).mean()) for d in OFFSETS}
        same.append(error[0])
        if max(float(np.abs(found[s * FPS] - found[s * FPS + d]).mean()) for d in (-1, 1)) >= 0.5:
            moving += 1
            matched += error[0] == min(error.values())
    status = "INCONCLUSIVE" if moving < 3 else "OK" if matched == moving and max(same) <= 1 else "MISMATCH"
    return {"status": status, "seconds": len(seconds), "moving_seconds": moving, "moving_seconds_matched": matched,
            "mean_error_same_frame": float(np.mean(same)), "max_error_same_frame": max(same)}


def image_quality(folder: Path) -> dict[str, int]:
    """Decode every cached image and count unusual ones."""
    from PIL import Image

    black = flat = total = 0
    for path in sorted(folder.glob("*.jpg")):
        with Image.open(path) as image:
            pixels = np.asarray(image.convert("L"))
        total += 1
        black += bool(pixels.max() <= 16)
        flat += bool(pixels.std() < 2)
    return {"images": total, "black": black, "flat": flat}


def check_loader(dataset, *, label_key: str, batches: int, batch_size: int = 32, seed: int = 0,
                 clip: bool = False, workers: int = 2, timeout: float = 300) -> dict[str, object]:
    """Read shuffled batches of real images and check shape, time order and masks.

    ``clip`` is for samples that are one video clip. Their frames share one start second.
    ``workers=0`` reads in this process. With workers, a batch that takes longer than ``timeout``
    seconds stops them, and the check runs once more in this process, with a limit too. The report says so.
    """
    import torch
    from torch.utils.data import DataLoader

    kwargs = dict(label_key=label_key, batches=batches, batch_size=batch_size, seed=seed, clip=clip)
    # A forked worker can hang after the video decoder has started threads in this process.
    process = {"num_workers": workers, "multiprocessing_context": "spawn", "timeout": timeout} if workers else {}
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=True, generator=torch.Generator().manual_seed(seed), **process)
    options = {k: kwargs[k] for k in ("label_key", "batches", "clip")}
    if not workers:
        with time_limit(timeout * (batches + 1)):
            return {**_read_batches(loader, **options), "workers": 0}
    try:
        return {**_read_batches(loader, **options), "workers": workers}
    except (RuntimeError, OSError) as error:
        failure = type(error).__name__
    # Only a broken or slow worker is tried again. Wrong data raises the same error a second time.
    # The old workers are stopped first: nothing refers to them once the error is gone.
    del loader
    gc.collect()
    return {**check_loader(dataset, **kwargs, workers=0, timeout=timeout), "worker_failure": failure}


@contextlib.contextmanager
def time_limit(seconds: float):
    """Stop a read in this process after ``seconds``. Windows has no such timer, so there it has no limit."""
    if not hasattr(signal, "SIGALRM") or threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(*_: object) -> None:
        raise TimeoutError(f"Reading took longer than {seconds:.0f} seconds")

    before = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def _read_batches(loader, *, label_key: str, batches: int, clip: bool) -> dict[str, object]:
    import torch

    seen = empty = 0
    low, high = math.inf, -math.inf
    shape = None
    started = time.monotonic()
    for number, batch in enumerate(loader):
        if number >= batches:
            break
        images, mask, times = batch["image"], batch["history_mask"], batch["window_timestamps_sec"]
        if not torch.isfinite(images).all() or not mask[:, -1].all():
            raise ValueError("A batch has an invalid value or a missing current frame")
        if not (times[:, -1] == batch["timestamp_sec"]).all() or (times.diff(dim=1) != (0 if clip else 1)).any():
            raise ValueError("A window is not the past seconds up to the label")
        if images.dim() == 5 and (images[~mask] != 0).any():
            raise ValueError("An empty past slot is not zero")
        shape = shape or [list(images.shape), list(batch[label_key].shape)]
        seen, empty = seen + len(images), empty + int((~mask).sum())
        low, high = min(low, float(images.min())), max(high, float(images.max()))
    if not seen or low == high:
        raise ValueError("The loader returned no usable image")
    return {"samples": seen, "first_batch_shapes": shape, "empty_past_slots": empty, "min": low, "max": high,
            "samples_per_second": round(seen / (time.monotonic() - started), 1)}


def v1_loader(manifest: Path, candidates: Path, cache: Path, splits: Path, videos: set[str], work: Path, batches: int,
              workers: int = 2, timeout: float = 300):
    """Read the inactive V1 candidate. This checks images and labels and makes nothing eligible."""
    from surgcoach.data.two_structures import TwoStructuresDataset

    with candidates.open(encoding="utf-8", newline="") as handle:
        chosen = {(r["video_id"], r["timestamp_sec"]): r for r in csv.DictReader(handle) if r["video_id"] in videos}
    with manifest.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [r for r in reader if (r["video_id"], r["timestamp_sec"]) in chosen]
        columns = reader.fieldnames
    if len(rows) != len(chosen):
        raise ValueError("Candidate seconds are missing from the manifest")
    result = {}
    for split in ("train", "val"):
        part = [r for r in rows if r["split"] == split]
        if not part:
            continue
        subset = work / f"subset_{split}.csv"
        with subset.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(part)
        dataset = TwoStructuresDataset(subset, cache, split, window_sec=8, require_eligible=False, splits_v1_json=splits)
        missing = sum(not (cache / r["img_relpath"]).is_file() for r in part)
        if missing:
            raise ValueError(f"{missing} candidate images are missing")
        if (dataset.df["label"].astype(int) != -1).any():
            raise ValueError("An inactive candidate must serve the label -1")
        result[split] = {"rows": len(part), "rows_with_image": len(part),
                         **check_loader(dataset, label_key="label", batches=batches, workers=workers, timeout=timeout)}
    return result


def run(args: argparse.Namespace) -> dict[str, object]:
    videos_dir, phase_dir = args.raw_root / "Cholec80" / "videos", args.raw_root / "Cholec80" / "phase_annotations"
    out = ensure_safe_output_dir(args.out_dir, raw_root=args.raw_root)
    work = ensure_safe_output_dir(args.work_dir, raw_root=args.raw_root)
    tars, local = out / "cache_1fps_v1_tars", work / "cache_1fps_v1"
    for folder in (tars, local):
        folder.mkdir(parents=True, exist_ok=True)
    report_path = out / "real_data_report.json"
    report: dict[str, object] = {"stage": args.stage, "steps": {}}
    steps = report["steps"]

    def done(name: str, value: object) -> None:
        steps[name] = value
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(name, json.dumps(value), flush=True)

    if sha256_file(args.splits_v1) != args.split_sha256:
        raise ValueError("The split file is not the frozen split")
    splits = json.loads(args.splits_v1.read_text(encoding="utf-8"))
    counts = frame_counts(phase_dir)
    members = {v for videos in splits.values() for v in videos}
    present = {p.stem for p in videos_dir.glob("video*.mp4")}
    if set(counts) != members or present != members:
        raise ValueError("Phase files, videos and the split do not name the same recordings")
    done("inventory", {"recordings": len(counts), "source_frames": sum(counts.values()),
                       "expected_images": sum(math.ceil(n / FPS) for n in counts.values())})
    if args.v3_records is not None:
        done("v3_records_sha256", sha256_file(args.v3_records))
    counts_csv = work / "expected_counts.csv"
    with counts_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["video_id", "decoded_frames"])
        writer.writerows(sorted(counts.items()))

    with (args.weak_dir / "weak_candidate_rows.csv").open(encoding="utf-8", newline="") as handle:
        labelled = {r["video_id"] for r in csv.DictReader(handle) if r["split"] == "train"}
    pool = sorted(set(splits["train"]) & labelled - set(HELD), key=lambda v: ((videos_dir / f"{v}.mp4").stat().st_size, v))
    video = args.video or pool[0]
    if video not in pool:
        raise ValueError("The smoke test needs a labelled training recording that is not on hold")
    images = math.ceil(counts[video] / FPS)
    source, tar = videos_dir / f"{video}.mp4", tars / f"{video}.tar"
    started = time.monotonic()
    extract_video_to_tar(source, tar, expected_frames=images, expected_decoded_frames=counts[video])
    elapsed = time.monotonic() - started
    audit = inspect_video_tar(tar, video, expected_frames=images, decode_images=True)
    if audit["status"] != "OK":
        raise ValueError(f"The smoke cache failed: {audit['issues'][:5]}")
    safe_unpack_tar(tar, local, expected_frames=images, verify_all_images=True)
    seconds = np.unique(np.linspace(1, images - 3, 48, dtype=int)).tolist()
    parity = compare_with_source(source, local / video, seconds)
    if parity["status"] != "OK":
        raise ValueError(f"The cache is not shown to match the source. If INCONCLUSIVE, use another --video: {parity}")
    meta = audit["meta"]
    done("smoke", {"images": images, "seconds_spent": round(elapsed), "source_size": [meta["source_width"], meta["source_height"]],
                   "source_fps": meta["source_fps"], "max_time_error_ms": meta["max_time_error_ms"], "parity": parity,
                   "quality": image_quality(local / video)})
    manifest = args.v1_1_dir / "manifest_two_structures_v1.csv"
    candidates = args.weak_dir / "weak_candidate_rows.csv"
    done("smoke_loader", v1_loader(manifest, candidates, local, args.splits_v1, {video}, work, args.batches,
                                   args.workers, args.timeout))
    # Count only what is still to be written, in the cache folder and in the local folder.
    per_image = 1.2 * tar.stat().st_size / images
    storage = {}
    for name, folder, ready in (("cache", tars, lambda v: archive_matches_size(tars / f"{v}.tar", videos_dir / f"{v}.mp4")),
                                ("local", local, lambda v: (local / v).is_dir())):
        need = int(per_image * sum(math.ceil(n / FPS) for v, n in counts.items() if not ready(v)))
        free = shutil.disk_usage(folder).free
        storage[name] = {"still_needed_bytes": need, "free_bytes": free}
    done("storage", {**storage, "enough": all(x["free_bytes"] > x["still_needed_bytes"] for x in storage.values())})
    if args.stage == "smoke":
        return report

    if not steps["storage"]["enough"]:
        raise ValueError("There is not enough space for the full cache")
    try:
        extract_main(["--videos-dir", str(videos_dir), "--cache-root", str(tars), "--expected-counts", str(counts_csv),
                      "--report", str(out / "cache_report.json")])
    except SystemExit as stop:
        if stop.code:
            raise ValueError("Some recordings failed. See cache_report.json, then run again to resume") from None
    expected = {v: math.ceil(n / FPS) for v, n in counts.items()}
    remove_orphan_folders(tars, local)
    complete = verify_cache_completeness(tars, expected, mode="tar")
    quality = {"images": 0, "black": 0, "flat": 0}
    for name, number in expected.items():
        safe_unpack_tar(tars / f"{name}.tar", local, expected_frames=number, verify_all_images=True)
        for key, value in image_quality(local / name).items():
            quality[key] += value
    if complete["status"] != "READY":
        raise ValueError("The cache is not complete")
    done("cache", {"status": complete["status"], "recordings": complete["verified_videos"], **quality,
                   "bytes": sum(p.stat().st_size for p in tars.glob("video*.tar"))})
    done("v1_loader", v1_loader(manifest, candidates, local, args.splits_v1, members, work, args.batches, args.workers, args.timeout))
    return report


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    result.add_argument("--raw-root", type=Path, required=True, help="Read-only folder that holds Cholec80")
    result.add_argument("--v1-1-dir", type=Path, required=True)
    result.add_argument("--weak-dir", type=Path, required=True, help="Output of build_v1_weak_candidate.py")
    result.add_argument("--splits-v1", type=Path, required=True)
    result.add_argument("--out-dir", type=Path, required=True, help="Private folder for the cache and the report")
    result.add_argument("--work-dir", type=Path, required=True, help="Fast local folder for unpacked images")
    result.add_argument("--stage", choices=("smoke", "all"), default="smoke")
    result.add_argument("--video", help="Smoke recording. Default: the smallest labelled training file")
    result.add_argument("--v3-records", type=Path, help="Optional V3.0 record file to hash locally")
    result.add_argument("--batches", type=int, default=10)
    result.add_argument("--workers", type=int, default=2, help="DataLoader processes. 0 reads in this process")
    result.add_argument("--timeout", type=float, default=300, help="Seconds to wait for one batch from a worker")
    result.set_defaults(split_sha256=SPLIT_SHA256)
    return result


if __name__ == "__main__":
    run(parser().parse_args())
