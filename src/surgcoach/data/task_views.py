"""Single-task views of the V2.1 manifest.

The multitask manifest points every shared recording at its Cholec80 frame. Triplet and
action labels were made on other media, and their timing against Cholec80 is not calibrated.
A view therefore pairs each label with the media it was made on. Views never join two
sources, so they need no joint timing decision.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
import csv
import io
from pathlib import Path
import re
import zipfile

TASKS = {"phase": "has_phase", "tools": "has_tools", "triplets": "has_triplets", "action": "has_action", "cvs": "has_cvs"}
COLUMNS = ("task", "split", "domain", "video_id", "timestamp_sec", "target", "media", "media_ref", "past_only_until_sec")
OPEN_SPLITS = ("train", "val")
CLIP = re.compile(r"(?:^|/)(video\d+|[^/]+)/(\d+)_(\d+)_([^/]+)\.mp4 (\d+)$")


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
               clips: Mapping[tuple[str, int], str] | None = None, extra_recordings: bool = False) -> list[dict[str, object]]:
    """Return one row per usable label of ``task``, for every split.

    The caller must not write targets of a sealed split.

    ``extra_recordings`` admits the five CholecT50 recordings outside Cholec80. They have
    documented separate identities, but using them is an owner decision, so the default is off.
    ``past_only_until_sec`` is the first playback second at which the media is fully past.
    """
    flag = TASKS[task]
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
        elif task == "action":
            # A clip shows the second after its start, so it is past only one second later.
            media, ref, target, available = "cross_choleact_clip", clips[key], row["action_id"], second + 1
        else:
            media, ref = "cholec80_1fps_cache", row["img_relpath"]
            target = {"phase": "phase_id", "tools": "tool_vec", "cvs": "two_structures"}[task]
            target = row[target]
        rows.append({"task": task, "split": row["split"], "domain": row["domain"], "video_id": row["video_id"],
                     "timestamp_sec": second, "target": target, "media": media, "media_ref": ref,
                     "past_only_until_sec": available})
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


def read_view(path: str | Path, split: str) -> list[dict[str, str]]:
    if split not in OPEN_SPLITS:
        raise ValueError("A view serves training and validation. Test labels stay sealed")
    with Path(path).open(encoding="utf-8", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["split"] == split]
    if not rows:
        raise RuntimeError(f"No usable label in split {split!r}")
    if len({row["task"] for row in rows}) != 1:
        raise ValueError("A view holds one task")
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

    ``media_root`` is the unpacked 1 FPS cache for phase, tools and CVS, the CholecT50 folder
    or ZIP for triplets, and the unpacked Cross-CholeAct folder for action.

    A window ends at the labelled second. A missing past image is zero with ``history_mask``
    False; a missing current image raises. An action sample is ``window`` frames spread over
    its own clip, which is complete only at ``past_only_until_sec``.
    """

    def __init__(self, view_csv: str | Path, media_root: str | Path, split: str, *, window: int = 8, size: int = 256,
                 clip_transform: Callable[[Sequence[object]], Sequence[object]] | None = None) -> None:
        if window < 1:
            raise ValueError("window must be at least 1")
        self.rows = read_view(view_csv, split)
        self.task = self.rows[0]["task"]
        self.root, self.window, self.size, self.clip_transform = Path(media_root), window, size, clip_transform
        self._zip: zipfile.ZipFile | None = None
        self._names: frozenset[str] = frozenset()
        self._pid = -1

    def __len__(self) -> int:
        return len(self.rows)

    def _read(self, ref: str) -> bytes | None:
        if self.root.suffix.lower() != ".zip":
            path = self.root / ref
            return path.read_bytes() if path.is_file() else None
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
            images = [i if i is not None and max(hi for _, hi in i.getextrema()) > 16 else None for i in images]
            if images[-1] is None:
                raise ValueError("The labelled image is blank")
        return images, times

    def _clip_images(self, row: Mapping[str, str]) -> tuple[list[object], list[int]]:
        import av
        from PIL import Image

        data = self._read(row["media_ref"])
        if data is None:
            raise FileNotFoundError(f"The labelled clip is missing: {row['media_ref']}")
        with av.open(io.BytesIO(data)) as container:
            frames = [f.to_image().convert("RGB").resize((self.size, self.size), Image.Resampling.BILINEAR)
                      for f in container.decode(video=0)]
        if not frames:
            raise ValueError("A clip has no frame")
        last = len(frames) - 1
        picks = [round(i * last / max(1, self.window - 1)) for i in range(self.window)] if self.window > 1 else [last]
        return [frames[i] for i in picks], [int(row["timestamp_sec"])] * self.window

    def __getitem__(self, index: int) -> dict[str, object]:
        import numpy as np
        from PIL import Image
        import torch

        row = self.rows[index]
        images, times = self._clip_images(row) if self.task == "action" else self._past_images(row)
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
