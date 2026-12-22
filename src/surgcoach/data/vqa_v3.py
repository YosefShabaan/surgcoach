"""Dataset contract and case-locked causal RAG index for SurgCoach Release v3.0.

Pure Python stdlib at import time so CaseLockedRAGIndex and JSONL validation work
without third-party packages; PIL/numpy/torch are imported lazily when loading images.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
import json
import math
from pathlib import Path
import re
from typing import Any, Callable

REQUIRED_FIELDS = (
    "sample_id",
    "dataset",
    "video_id",
    "frame_idx",
    "timestamp_sec",
    "split",
    "domain",
    "img_relpath",
    "question",
    "answer",
    "question_type",
)

VALID_SPLITS = {"train", "val", "test", "ood_test"}
VALID_DOMAINS = {"cholec80", "surgvivqa_colon"}
VALID_DATASETS = {
    "cholec80_vqa_cls",
    "cholec80_vqa_sent",
    "ssg_vqa",
    "surgvivqa_in",
    "surgvivqa_out",
}

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)

_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_STOP_WORDS = frozenset(
    {"a", "an", "and", "are", "at", "be", "by", "for", "in", "is", "of", "on", "or", "the", "to", "what", "which"}
)


def _tokenize(text: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOP_WORDS]


def validate_v3_record(
    record: dict[str, Any],
    v1_vid_to_split: dict[str, str] | None = None,
) -> None:
    """Validate a single V3 VQA JSONL record against schema, non-empty Q/A, and split rules."""
    missing = [k for k in REQUIRED_FIELDS if k not in record]
    if missing:
        raise ValueError(f"V3 record missing required fields: {missing}")

    for key in ("sample_id", "dataset", "video_id", "split", "domain", "img_relpath", "question", "answer", "question_type"):
        val = record[key]
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"V3 record field {key!r} must be a non-empty string, got {val!r}")

    if record["dataset"] not in VALID_DATASETS:
        raise ValueError(f"Invalid dataset {record['dataset']!r}")
    if record["split"] not in VALID_SPLITS:
        raise ValueError(f"Invalid split {record['split']!r}")
    if record["domain"] not in VALID_DOMAINS:
        raise ValueError(f"Invalid domain {record['domain']!r}")

    frame_idx = record["frame_idx"]
    ts_sec = record["timestamp_sec"]
    if not isinstance(frame_idx, int) or isinstance(frame_idx, bool) or frame_idx < 0:
        raise ValueError(f"Invalid frame_idx {frame_idx!r}")
    if not isinstance(ts_sec, int) or isinstance(ts_sec, bool) or ts_sec < 0:
        raise ValueError(f"Invalid timestamp_sec {ts_sec!r}")

    if record["domain"] == "cholec80" and v1_vid_to_split is not None:
        vid = record["video_id"]
        sp = record["split"]
        if vid not in v1_vid_to_split or v1_vid_to_split[vid] != sp:
            raise ValueError(
                f"Cholec80 split drift for {vid}: {sp!r} != frozen V1 {v1_vid_to_split.get(vid)!r}"
            )
    elif record["domain"] == "surgvivqa_colon" and record["split"] != "ood_test":
        raise ValueError(
            f"surgvivqa_colon video {record['video_id']} must be in 'ood_test', got {record['split']!r}"
        )


def validate_v3_jsonl(
    jsonl_path: str | Path,
    splits_v1: dict[str, list[str]] | None = None,
) -> dict[str, int]:
    """Stream-validate an entire V3 VQA JSONL manifest for schema, non-empty Q/A, and zero leakage."""
    v1_map = (
        {str(v): str(s) for s, vids in splits_v1.items() for v in vids}
        if splits_v1 is not None
        else None
    )
    split_videos: dict[str, set[str]] = {s: set() for s in VALID_SPLITS}
    count = 0

    with Path(jsonl_path).open("r", encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at line {line_no}: {exc}") from exc
            validate_v3_record(rec, v1_vid_to_split=v1_map)
            split_videos[rec["split"]].add(rec["video_id"])
            count += 1

    ordered = sorted(VALID_SPLITS)
    for i in range(len(ordered)):
        for j in range(i + 1, len(ordered)):
            a, b = ordered[i], ordered[j]
            overlap = split_videos[a] & split_videos[b]
            if overlap:
                raise ValueError(f"Surgery leakage between {a} and {b}: {sorted(overlap)}")

    return {"rows": count, "surgeries": len(set().union(*split_videos.values()))}


def get_default_vqa_transforms(split: str = "train", image_size: int = 256) -> Any:
    """Domain-safe torchvision transforms for laparoscopic VQA (NO RandomHorizontalFlip)."""
    from torchvision import transforms as T

    if split == "train":
        return T.Compose(
            [
                T.RandomResizedCrop(image_size, scale=(0.85, 1.0), ratio=(0.9, 1.1)),
                T.RandomRotation(degrees=10),
                T.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.15, hue=0.02),
                T.ToTensor(),
                T.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
            ]
        )
    return T.Compose(
        [
            T.Resize((image_size, image_size)),
            T.ToTensor(),
            T.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )


class SurgicalVQADataset:
    """Map-style dataset indexing manifest_vqa_v3.jsonl by byte offset for low RAM usage."""

    def __init__(
        self,
        manifest_jsonl: str | Path,
        cache_root: str | Path,
        split: str,
        *,
        datasets: set[str] | tuple[str, ...] | None = None,
        domains: set[str] | tuple[str, ...] | None = None,
        question_types: set[str] | tuple[str, ...] | None = None,
        splits_v1_json: str | Path | None = None,
        transform: Callable[[Any], Any] | None = None,
        load_image: bool = True,
        return_torch: bool = True,
        validate_all_splits: bool = True,
    ) -> None:
        if split not in VALID_SPLITS:
            raise ValueError(f"Unknown split {split!r}; expected one of {sorted(VALID_SPLITS)}")

        self.manifest_path = Path(manifest_jsonl)
        self.cache_root = Path(cache_root)
        self.split = split
        self.transform = transform
        self.load_image = load_image
        self.return_torch = return_torch

        ds_filter = set(datasets) if datasets is not None else None
        dom_filter = set(domains) if domains is not None else None
        qt_filter = set(question_types) if question_types is not None else None

        v1_map: dict[str, str] | None = None
        if splits_v1_json is not None:
            raw_v1 = json.loads(Path(splits_v1_json).read_text(encoding="utf-8"))
            v1_map = {str(v): str(s) for s, vids in raw_v1.items() for v in vids}

        self._offsets: list[int] = []
        split_videos: dict[str, set[str]] = {s: set() for s in VALID_SPLITS}

        with self.manifest_path.open("rb") as f:
            while True:
                offset = f.tell()
                raw_line = f.readline()
                if not raw_line:
                    break
                line = raw_line.strip()
                if not line:
                    continue
                rec = json.loads(line.decode("utf-8"))
                if validate_all_splits:
                    validate_v3_record(rec, v1_vid_to_split=v1_map)
                    split_videos[rec["split"]].add(rec["video_id"])
                if rec["split"] != split:
                    continue
                if ds_filter is not None and rec["dataset"] not in ds_filter:
                    continue
                if dom_filter is not None and rec["domain"] not in dom_filter:
                    continue
                if qt_filter is not None and rec["question_type"] not in qt_filter:
                    continue
                self._offsets.append(offset)

        if validate_all_splits:
            ordered = sorted(VALID_SPLITS)
            for i in range(len(ordered)):
                for j in range(i + 1, len(ordered)):
                    a, b = ordered[i], ordered[j]
                    overlap = split_videos[a] & split_videos[b]
                    if overlap:
                        raise ValueError(f"Surgery leakage between {a} and {b}: {sorted(overlap)}")

    def __len__(self) -> int:
        return len(self._offsets)

    def _load_cached_image(self, img_relpath: str) -> Any:
        import numpy as np
        from PIL import Image

        primary = self.cache_root / img_relpath
        if primary.exists():
            path = primary
        else:
            alt_suffix = ".png" if primary.suffix.lower() == ".jpg" else ".jpg"
            alt = primary.with_suffix(alt_suffix)
            path = alt if alt.exists() else primary

        with Image.open(path) as im:
            img = im.convert("RGB")
        if self.transform is not None:
            return self.transform(img)
        arr = np.asarray(img, dtype=np.float32) / 255.0
        arr = np.transpose(arr, (2, 0, 1))
        if self.return_torch:
            import torch

            return torch.from_numpy(arr)
        return arr

    def __getitem__(self, idx: int) -> dict[str, Any]:
        with self.manifest_path.open("rb") as f:
            f.seek(self._offsets[idx])
            rec = json.loads(f.readline().decode("utf-8"))

        sample: dict[str, Any] = {
            "sample_id": str(rec["sample_id"]),
            "dataset": str(rec["dataset"]),
            "video_id": str(rec["video_id"]),
            "frame_idx": int(rec["frame_idx"]),
            "timestamp_sec": int(rec["timestamp_sec"]),
            "split": str(rec["split"]),
            "domain": str(rec["domain"]),
            "img_relpath": str(rec["img_relpath"]),
            "question": str(rec["question"]),
            "answer": str(rec["answer"]),
            "question_type": str(rec["question_type"]),
        }
        if self.load_image:
            sample["image"] = self._load_cached_image(sample["img_relpath"])
        return sample


def assert_case_locked_and_causal(
    results: Iterable[dict[str, Any]],
    target_video: str,
    playback_cutoff: int,
) -> None:
    """Assert zero cross-surgery leakage and zero future leakage for RAG retrieval outputs."""
    for rec in results:
        if rec.get("video_id") != target_video:
            raise ValueError(
                f"Cross-surgery RAG leakage: requested {target_video!r}, got {rec.get('video_id')!r}"
            )
        ts = int(rec["timestamp_sec"])
        if ts > playback_cutoff:
            raise ValueError(
                f"Future RAG leakage for {target_video!r}: timestamp_sec={ts} > playback_cutoff={playback_cutoff}"
            )


class CaseLockedRAGIndex:
    """Case-locked, strictly causal RAG index partitioned by video_id.

    Guarantees on every retrieve() call:
      1. video_id == target_video (zero cross-surgery leakage)
      2. timestamp_sec <= playback_cutoff (zero future leakage)
      3. Term weighting (IDF) is computed exclusively over the causal slice <= playback_cutoff.
    """

    def __init__(self, records: Iterable[dict[str, Any]]) -> None:
        by_video: dict[str, list[dict[str, Any]]] = {}
        for rec in records:
            validate_v3_record(rec)
            vid = str(rec["video_id"])
            by_video.setdefault(vid, []).append(dict(rec))
        for vid in by_video:
            by_video[vid].sort(key=lambda r: (int(r["timestamp_sec"]), str(r["sample_id"])))
        self._by_video = by_video

    @classmethod
    def from_jsonl(
        cls,
        jsonl_path: str | Path,
        *,
        video_id: str | None = None,
        allowed_splits: set[str] | None = None,
    ) -> CaseLockedRAGIndex:
        """Stream JSONL into a CaseLockedRAGIndex, optionally loading only a single video_id."""
        loaded: list[dict[str, Any]] = []
        with Path(jsonl_path).open("r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line:
                    continue
                rec = json.loads(line)
                if video_id is not None and rec.get("video_id") != video_id:
                    continue
                if allowed_splits is not None and rec.get("split") not in allowed_splits:
                    continue
                loaded.append(rec)
        return cls(loaded)

    @property
    def video_ids(self) -> list[str]:
        return sorted(self._by_video.keys())

    def count_for_video(self, video_id: str, playback_cutoff: int | None = None) -> int:
        recs = self._by_video.get(video_id, [])
        if playback_cutoff is None:
            return len(recs)
        return sum(1 for r in recs if int(r["timestamp_sec"]) <= playback_cutoff)

    def retrieve(
        self,
        target_video: str,
        playback_cutoff: int,
        *,
        query: str | None = None,
        top_k: int = 5,
        datasets: set[str] | None = None,
        question_types: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve top_k records strictly matching target_video and timestamp_sec <= playback_cutoff."""
        if not target_video or not str(target_video).strip():
            raise ValueError("target_video must be a non-empty string.")
        if playback_cutoff < 0:
            raise ValueError(f"playback_cutoff must be >= 0, got {playback_cutoff}")
        if top_k < 1:
            raise ValueError(f"top_k must be >= 1, got {top_k}")

        # Hard case lock + hard causal cutoff
        candidates = [
            rec
            for rec in self._by_video.get(target_video, [])
            if int(rec["timestamp_sec"]) <= playback_cutoff
            and (datasets is None or rec["dataset"] in datasets)
            and (question_types is None or rec["question_type"] in question_types)
        ]
        if not candidates:
            return []

        query_tokens = set(_tokenize(query)) if query else set()
        if not query_tokens:
            selected = sorted(
                candidates,
                key=lambda r: (-int(r["timestamp_sec"]), str(r["sample_id"])),
            )[:top_k]
            assert_case_locked_and_causal(selected, target_video, playback_cutoff)
            return [dict(r) for r in selected]

        # Compute IDF strictly on the causal slice (zero future / cross-case leakage!)
        doc_tokens_list = [
            set(_tokenize(f"{r['question']} {r['answer']} {r['question_type']}"))
            for r in candidates
        ]
        df_counts: Counter[str] = Counter()
        for toks in doc_tokens_list:
            for t in toks:
                df_counts[t] += 1
        n_docs = len(candidates)

        scored: list[tuple[float, int, str, dict[str, Any]]] = []
        for rec, doc_toks in zip(candidates, doc_tokens_list):
            overlap = query_tokens & doc_toks
            if not overlap:
                continue
            score = sum(math.log((n_docs + 1.0) / (df_counts[t] + 1.0)) + 1.0 for t in overlap)
            scored.append((score, int(rec["timestamp_sec"]), str(rec["sample_id"]), rec))

        scored.sort(key=lambda item: (-item[0], -item[1], item[2]))
        selected = [item[3] for item in scored[:top_k]]
        assert_case_locked_and_causal(selected, target_video, playback_cutoff)
        return [dict(r) for r in selected]
