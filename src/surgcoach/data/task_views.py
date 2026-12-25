"""Single-task views of the V2.1 manifest.

Phase, tools, CVS and action were labelled on the Cholec80 videos, so they use Cholec80 frames.
Cross-CholeAct ships no Cholec80 clip, only a script that cuts them from the same videos, and its
labels agree with the Cholec80 tool labels best at zero offset. Triplets were labelled on the
CholecT50 images, so they use those. CholeCANE has its own published clips.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
import csv
import io
import json
from pathlib import Path
import re
import zipfile

from surgcoach.data.cache_audit import VerifiedCache
from surgcoach.data.io_safety import sha256_file
from surgcoach.data.splits import frozen_split_of
from surgcoach.data.two_structures import HELD_SURGERIES, check_header
from surgcoach.data.weak_labels import verify_cvs_rows

TASKS = {"phase": "has_phase", "tools": "has_tools", "triplets": "has_triplets", "action": "has_action", "cvs": "has_cvs"}
COLUMNS = ("task", "split", "domain", "video_id", "timestamp_sec", "target", "media", "media_ref", "past_only_until_sec")
OPEN_SPLITS = ("train", "val")
VIEW_SCHEMA = "surgcoach-views/2"
EXTRA_T50 = frozenset({"VID92", "VID96", "VID103", "VID110", "VID111"})
QUARANTINED_T50 = "VID56"
CLIP = re.compile(r"(?:^|/)(video\d+|[^/]+)/(\d+)_(\d+)_([^/]+)\.mp4 (\d+)$")


def check_identity(row: Mapping[str, object], split_of: Mapping[str, str]) -> None:
    """Raise unless the media file is the labelled second of the same recording, in its frozen split.

    The path is compared in full with the one path that the recording and second allow, so a file of
    another recording, a held or a quarantined one cannot stand behind an allowed name.
    """
    task, domain, video, second = str(row["task"]), str(row["domain"]), str(row["video_id"]), int(row["timestamp_sec"])
    media, ref, split = str(row["media"]), str(row["media_ref"]), str(row["split"])
    where = f"{task} {video} second {second}"
    if second < 0 or video in HELD_SURGERIES:
        raise ValueError(f"{where}: held recording or negative second")
    number = re.fullmatch(r"video(\d{2})", video)
    if domain == "cholec80":
        if not number or split_of.get(video) != split:
            raise ValueError(f"{where}: not a recording of the frozen split {split!r}")
        native = f"VID{number.group(1)}"
        wanted = (("cholect50_png", f"CholecT50/videos/{native}/{second:06d}.png") if task == "triplets"
                  else ("cholec80_1fps_cache", f"{video}/{second:06d}.jpg"))
        if task == "triplets" and native == QUARANTINED_T50:
            raise ValueError(f"{where}: quarantined recording")
    elif domain == "cholect50_extra" and task == "triplets" and video in EXTRA_T50 and split == "train":
        wanted = ("cholect50_png", f"CholecT50/videos/{video}/{second:06d}.png")
    elif domain == "cholecane_tw" and task == "action" and re.fullmatch(r"CholeCANE_\w+", video) and split == "ood_test":
        clip = re.fullmatch(rf"CholeCANE_Action/videos/{video}/{second // 60:02d}_{second % 60:02d}_[^/]+\.mp4", ref)
        wanted = ("cross_choleact_clip", ref if clip else "")
    else:
        raise ValueError(f"{where}: {domain!r} cannot supply this task and split")
    if (media, ref) != wanted:
        raise ValueError(f"{where}: the media reference belongs to something else")
    # A published clip runs from one second before the label to two seconds after it starts.
    if int(row["past_only_until_sec"]) != second + 2 * (media == "cross_choleact_clip"):
        raise ValueError(f"{where}: the time at which the media is past is wrong")


def t50_members(rows: Iterable[Mapping[str, str]]) -> dict[tuple[str, int], str]:
    """Map a recording and native key to its own PNG."""
    members = {}
    for row in rows:
        number = int(re.fullmatch(r"VID(\d+)", row["vid"]).group(1))
        for video in {f"video{number:02d}", row["vid"]}:
            key = (video, int(row["source_key"]))
            if key in members or not row["png_member"]:
                raise ValueError("CholecT50 keys must be unique and name an image")
            members[key] = row["png_member"]
    return members


def action_clips(lines: Iterable[str]) -> dict[tuple[str, int], str]:
    """Map a recording and second to its own action clip."""
    clips = {}
    for line in lines:
        if not line.strip():
            continue
        match = CLIP.search(line.strip())
        if not match or int(match.group(3)) >= 60:
            raise ValueError("An action line has an unknown form")
        key = (match.group(1), int(match.group(2)) * 60 + int(match.group(3)))
        if key in clips:
            raise ValueError("An action second is listed twice")
        # Keep the part inside the archive: <source>_Action/videos/<recording>/<clip>.mp4
        clips[key] = "/".join(line.strip().rsplit(" ", 1)[0].split("/")[-4:])
    return clips


def build_view(manifest: Iterable[Mapping[str, str]], task: str, *, members: Mapping[tuple[str, int], str] | None = None,
               clips: Mapping[tuple[str, int], str] | None = None, extra_recordings: bool = False,
               split_of: Mapping[str, str] | None = None) -> list[dict[str, object]]:
    """Return one row per usable label of ``task``, for every split.

    The caller must not write targets of a sealed split.

    ``extra_recordings`` admits the five CholecT50 recordings outside Cholec80. They have
    documented separate identities, but using them is an owner decision, so the default is off.
    ``past_only_until_sec`` is the first playback second at which the media is fully past.
    """
    flag = TASKS[task]
    split_of = split_of or frozen_split_of()
    rows = []
    for row in manifest:
        if int(row[flag]) != 1 or int(row["surgery_hold"]) == 1:
            continue
        if int(row["identity_verified"]) != 1 and not (extra_recordings and row["domain"] == "cholect50_extra"):
            continue
        key, second = (row["video_id"], int(row["timestamp_sec"])), int(row["timestamp_sec"])
        available = second
        if task == "triplets":
            if int(row["is_black_frame"]):
                raise ValueError("A black CholecT50 image carries a triplet target")
            media, ref, target = "cholect50_png", members[key], row["triplet_ids"]
        elif task == "action" and row["domain"] != "cholec80":
            media, ref, target, available = "cross_choleact_clip", clips[key], row["action_id"], second + 2
        else:
            media, ref = "cholec80_1fps_cache", row["img_relpath"]
            target = {"phase": "phase_id", "tools": "tool_vec", "cvs": "two_structures", "action": "action_id"}[task]
            target = row[target]
        rows.append({"task": task, "split": row["split"], "domain": row["domain"], "video_id": row["video_id"],
                     "timestamp_sec": second, "target": target, "media": media, "media_ref": ref,
                     "past_only_until_sec": available})
        if int(row["frame_idx"]) != second * 25:
            raise ValueError("A frame number is not its second")
        check_identity(rows[-1], split_of)
    if len({(r["video_id"], r["timestamp_sec"]) for r in rows}) != len(rows):
        raise ValueError("A view repeats a recording second")
    if len({r["media_ref"] for r in rows}) != len(rows):
        raise ValueError("Two samples share one media file")
    return rows


def view_counts(rows: Iterable[Mapping[str, object]]) -> dict[str, object]:
    """Count samples and operations. Class support is shown for training and validation only."""
    rows = list(rows)
    result: dict[str, object] = {}
    for split in sorted({str(r["split"]) for r in rows}):
        part = [r for r in rows if r["split"] == split]
        entry: dict[str, object] = {"samples": len(part), "recordings": len({r["video_id"] for r in part})}
        if split in OPEN_SPLITS:
            support, videos = Counter(), {}
            for r in part:
                target = str(r["target"])
                if r["task"] == "tools":
                    classes = [str(i) for i, bit in enumerate(target.split(";")) if bit == "1"] or ["none"]
                else:
                    classes = target.split(";")
                for name in classes:
                    support[name] += 1
                    videos.setdefault(name, set()).add(r["video_id"])
            entry["classes"] = {k: {"samples": support[k], "recordings": len(videos[k])}
                                for k in sorted(support, key=lambda x: (x == "none", int(x) if x != "none" else 0))}
        result[split] = entry
    return result


def verify_view(path: str | Path) -> dict[str, object]:
    """Check a view file against its own field in the summary beside it. Return that summary."""
    path = Path(path)
    summary = json.loads((path.parent / "views_summary.json").read_text(encoding="utf-8"))
    task = path.stem.removeprefix("view_")
    if summary.get("schema") != VIEW_SCHEMA or task not in TASKS:
        raise ValueError("The view or its summary has an unknown form")
    entry = summary["views"][task]
    if sha256_file(path) != entry["sha256"]:
        raise ValueError(f"{path.name} does not match its recorded digest")
    check_header(path)
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if {s: sum(r["split"] == s for r in rows) for s in OPEN_SPLITS} != {s: entry.get(s, {}).get("samples", 0) for s in OPEN_SPLITS}:
        raise ValueError(f"{path.name} does not have the recorded number of rows")
    if task == "cvs":
        verify_cvs_rows(((r["video_id"], int(r["timestamp_sec"]), int(r["target"]), r["split"]) for r in rows),
                        path.parent, summary.get("cvs_authorization"))
    if any(r["domain"] == "cholect50_extra" for r in rows) and summary.get("extra_recordings") is not True:
        raise PermissionError("The extra CholecT50 recordings need an owner decision")
    return summary


def read_view(path: str | Path, split: str, split_of: Mapping[str, str] | None = None) -> list[dict[str, str]]:
    """Return the rows of one split after the digest and every media identity were checked."""
    if split not in OPEN_SPLITS:
        raise ValueError("A view serves training and validation. Test labels stay sealed")
    verify_view(path)
    split_of = split_of or frozen_split_of()
    with Path(path).open(encoding="utf-8", newline="") as handle:
        everything = list(csv.DictReader(handle))
    for row in everything:
        if f"view_{row['task']}" != Path(path).stem:
            raise ValueError("A view holds one task, the one in its name")
        check_identity(row, split_of)
    if len({(r["video_id"], r["timestamp_sec"]) for r in everything}) != len(everything):
        raise ValueError("A view repeats a recording second")
    rows = [row for row in everything if row["split"] == split]
    if not rows:
        raise RuntimeError(f"No usable label in split {split!r}")
    return rows


def encode_target(task: str, raw: str):
    """Return a class number, or a 0/1 vector for tools and triplets."""
    import numpy as np

    if task == "tools":
        values = [int(x) for x in raw.split(";")]
        if len(values) != 7 or not set(values) <= {0, 1}:
            raise ValueError("A tool target needs seven 0/1 values")
        return np.array(values, dtype=np.float32)
    if task == "triplets":
        ids = [int(x) for x in raw.split(";")]
        if not all(0 <= x < 100 for x in ids):
            raise ValueError("A triplet number is outside 0 to 99")
        vector = np.zeros(100, dtype=np.float32)
        vector[ids] = 1
        return vector
    value = int(raw)
    if not 0 <= value < {"phase": 7, "action": 7, "cvs": 3}[task]:
        raise ValueError("A class number is out of range")
    return np.int64(value)


class TaskViewDataset:
    """Read one task from the media its labels were made on.

    ``media_root`` is the unpacked 1 FPS Cholec80 cache, or for triplets the CholecT50 ZIP,
    its unpacked folder, or the small JPEG cache made from it.

    A window ends at the labelled second. A missing past image is zero with ``history_mask``
    False; a missing current image raises.
    """

    def __init__(self, view_csv: str | Path, media_root: str | Path, split: str, *, window: int = 8, size: int = 256,
                 clip_transform: Callable[[Sequence[object]], Sequence[object]] | None = None,
                 split_of: Mapping[str, str] | None = None) -> None:
        if window < 1:
            raise ValueError("window must be at least 1")
        self.rows = read_view(view_csv, split, split_of)
        self.task = self.rows[0]["task"]
        self.root, self.window, self.size, self.clip_transform = Path(media_root), window, size, clip_transform
        # The derived CholecT50 cache holds the same images as JPEG, unpacked by build_t50_cache.py.
        self._cache = VerifiedCache()
        folder = self.root / Path(self.rows[0]["media_ref"]).parent
        self.small_t50 = self.task == "triplets" and self.root.is_dir() and self._cache.meta(folder) is not None
        self._zip: zipfile.ZipFile | None = None
        self._names: frozenset[str] = frozenset()
        self._pid = -1

    def __len__(self) -> int:
        return len(self.rows)

    def __getstate__(self) -> dict[str, object]:
        """Let a DataLoader worker start after the ZIP was used here. It opens its own."""
        return {**self.__dict__, "_zip": None, "_pid": -1}

    def media_path(self, ref: str) -> str:
        return ref.removesuffix(".png") + ".jpg" if self.small_t50 else ref

    def _read(self, ref: str) -> bytes | None:
        ref = self.media_path(ref)
        if self.root.suffix.lower() != ".zip":
            path = self.root / ref
            if not path.is_file():
                return None
            if path.suffix == ".jpg" and self._cache.meta(path.parent) is None:
                raise ValueError(f"{path.parent} has no cache metadata, so its images cannot be checked")
            return self._cache.read(path)
        import os

        if self._pid != os.getpid():  # A worker process must not share the file position.
            self._zip, self._pid = zipfile.ZipFile(self.root), os.getpid()
            self._names = frozenset(self._zip.namelist())
        return self._zip.read(ref) if ref in self._names else None

    def _image(self, ref: str):
        from PIL import Image

        data = self._read(ref)
        if data is None:
            return None
        image = Image.open(io.BytesIO(data)).convert("RGB")
        return image if image.size == (self.size, self.size) else image.resize((self.size, self.size), Image.Resampling.BILINEAR)

    def _past_images(self, row: Mapping[str, str]) -> tuple[list[object], list[int]]:
        end, ref = int(row["timestamp_sec"]), row["media_ref"]
        folder, name = ref.rsplit("/", 1)
        stem, suffix = name.split(".")
        if int(stem) != end:
            raise ValueError("The media file is not the labelled second")
        times = list(range(end - self.window + 1, end + 1))
        images = [self._image(f"{folder}/{t:06d}.{suffix}") if t >= 0 else None for t in times]
        if images[-1] is None:
            raise FileNotFoundError(f"The labelled image is missing: {ref}")
        if self.task == "triplets":  # CholecT50 blanks some images. A blank past image is not evidence.
            meta = self._cache.meta(self.root / folder) if self.small_t50 else None
            blank = set(meta["blank_images"]) if meta else set()  # Found on the original PNG, before JPEG loss.
            images = [i if i is not None and f"{t:06d}.jpg" not in blank and max(hi for _, hi in i.getextrema()) > 16 else None
                      for i, t in zip(images, times)]
            if images[-1] is None:
                raise ValueError("The labelled image is blank")
        return images, times

    def __getitem__(self, index: int) -> dict[str, object]:
        import numpy as np
        from PIL import Image
        import torch

        row = self.rows[index]
        images, times = self._past_images(row)
        mask = [image is not None for image in images]
        filled = [image if image is not None else Image.new("RGB", (self.size, self.size)) for image in images]
        if self.clip_transform is not None:
            frames = [torch.as_tensor(f) for f in self.clip_transform(filled)]
        else:
            frames = [torch.from_numpy(np.asarray(f, dtype=np.float32).transpose(2, 0, 1) / 255) for f in filled]
        clip = torch.stack([f if ok else f * 0 for f, ok in zip(frames, mask)])
        return {"image": clip, "history_mask": torch.tensor(mask), "target": torch.as_tensor(encode_target(self.task, row["target"])),
                "window_timestamps_sec": torch.tensor(times), "timestamp_sec": int(row["timestamp_sec"]),
                "past_only_until_sec": int(row["past_only_until_sec"]), "video_id": row["video_id"], "task": self.task}
