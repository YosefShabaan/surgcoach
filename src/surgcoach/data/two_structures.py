"""Map-style dataset contract for SurgCoach V1 / V1.1 (Two Structures).

Stdlib-compatible validation, causal missing-history window resolution, and
segment-weighting helpers work without numpy/pandas/torch. Image loading and
torchvision transforms import optional dependencies lazily.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
import io
import json
import math
from pathlib import Path
import random
from typing import Any, Callable

from surgcoach.data.cache_audit import VerifiedCache

V1_0_REQUIRED_COLUMNS = (
    "video_id",
    "frame_idx",
    "timestamp_sec",
    "split",
    "label",
    "source_type",
    "img_relpath",
)
V1_1_REQUIRED_COLUMNS = (
    "video_id",
    "frame_idx",
    "timestamp_sec",
    "split",
    "label",
    "observed_grade",
    "source_type",
    "grade_origin",
    "segment_id",
    "segment_start_sec",
    "segment_end_sec",
    "review_state",
    "visibility_assessability",
    "exclusion_reason",
    "target_valid",
    "training_eligible",
    "evaluation_eligible",
    "img_relpath",
)
REQUIRED_COLUMNS = V1_0_REQUIRED_COLUMNS
VALID_LABELS = {0, 1, 2}
HELD_SURGERIES = ("video15", "video37")
VALID_SPLITS = {"train", "val", "test"}
# The one state that ``weak_labels.activate`` writes. A flag without it is not an approval.
ACCEPTED_REVIEW_STATE = "SOURCE_WEAK_POLICY_ACCEPTED"
V1_0_MANIFEST_SHA256 = "30536b093d5dd1bfdeecaccd5978d09fec47db39a3d6eb9b0313f9f24bb98b06"
GRADED_SOURCES = ("explicit_cvs", "explicit_zero")
VALID_HISTORY_POLICIES = {"zero_pad_and_mask", "past_hold_and_mask", "exclude"}

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def active_row_problem(row: Mapping[str, Any]) -> str:
    """Say why a row may not carry a loss-facing label, or return an empty string.

    Every field must agree. One edited flag or label is refused.
    """
    split, grade = str(row["split"]), int(row["observed_grade"])
    if int(row["label"]) != grade or grade not in VALID_LABELS:
        return "label differs from the observed grade"
    if str(row["review_state"]) != ACCEPTED_REVIEW_STATE:
        return "review state is not accepted"
    if str(row["exclusion_reason"]) not in ("", "nan"):
        return "an exclusion reason is still set"
    if (int(row["training_eligible"]), int(row["evaluation_eligible"])) != (int(split == "train"), int(split == "val")):
        return "eligibility does not fit the split"
    if str(row["source_type"]) not in GRADED_SOURCES or (str(row["source_type"]) == "explicit_zero") != (grade == 0):
        return "source type does not fit the grade"
    if not int(row["segment_start_sec"]) <= int(row["timestamp_sec"]) <= int(row["segment_end_sec"]):
        return "second is outside its segment"
    if str(row["video_id"]) in HELD_SURGERIES:
        return "held surgery"
    return ""


def check_header(path: str | Path) -> None:
    """Refuse a repeated column. Two readers could each see another one."""
    import csv

    with Path(path).open(encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle), [])
    if len(set(header)) != len(header):
        raise ValueError("A column name is repeated")


def _is_missing_scalar(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    return False


def validate_manifest_records_v1(
    records: Iterable[Mapping[str, Any]],
    *,
    splits_v1: Mapping[str, Sequence[str]] | None = None,
    held_surgeries: set[str] | None = None,
) -> dict[str, int]:
    """Validate V1.0 or V1.1 records in pure stdlib (schema, eligibility, leakage)."""
    recs = list(records)
    if not recs:
        raise ValueError("Manifest contains no rows.")

    is_v1_1 = "target_valid" in recs[0]
    req_cols = V1_1_REQUIRED_COLUMNS if is_v1_1 else V1_0_REQUIRED_COLUMNS
    v1_map = (
        {str(v): str(s) for s, vids in splits_v1.items() for v in vids}
        if splits_v1 is not None
        else None
    )
    split_videos: dict[str, set[str]] = {s: set() for s in VALID_SPLITS}
    seen_keys: set[tuple[str, int]] = set()
    eligible_count = 0

    for idx, row in enumerate(recs):
        missing = [c for c in req_cols if c not in row]
        if missing:
            raise ValueError(f"Manifest row {idx} missing required columns: {missing}")
        for col in req_cols:
            if col == "exclusion_reason":
                continue
            val = row[col]
            if _is_missing_scalar(val) or val == "":
                raise ValueError(f"Manifest row {idx} contains NaN or empty value in {col!r}")

        vid = str(row["video_id"])
        sec = int(row["timestamp_sec"])
        frame_idx = int(row["frame_idx"])
        sp = str(row["split"])
        label = int(row["label"])

        if frame_idx != sec * 25:
            raise ValueError(f"frame_idx mismatch for ({vid}, {sec}): {frame_idx}")
        if is_v1_1 and str(row["img_relpath"]) != f"{vid}/{sec:06d}.jpg":
            raise ValueError(f"The image path is not the labelled second of ({vid}, {sec})")
        if sp not in VALID_SPLITS:
            raise ValueError(f"Invalid split {sp!r} for ({vid}, {sec})")
        if v1_map is not None and v1_map.get(vid) != sp:
            raise ValueError(
                f"Split drift for {vid}: {sp!r} != frozen V1 {v1_map.get(vid)!r}"
            )

        key = (vid, sec)
        if key in seen_keys:
            raise ValueError(f"Duplicate (video_id, timestamp_sec): {key}")
        seen_keys.add(key)
        split_videos[sp].add(vid)

        if is_v1_1:
            t_valid = int(row["target_valid"])
            tr_elig = int(row["training_eligible"])
            ev_elig = int(row["evaluation_eligible"])
            obs_grade = int(row["observed_grade"])
            if t_valid not in (0, 1) or tr_elig not in (0, 1) or ev_elig not in (0, 1):
                raise ValueError(f"Invalid eligibility flags at {key}")
            if obs_grade not in {-1, 0, 1, 2}:
                raise ValueError(f"Invalid observed_grade={obs_grade} at {key}")
            if t_valid == 1:
                if label not in VALID_LABELS:
                    raise ValueError(f"Invalid label={label} for target_valid=1 at {key}")
                eligible_count += 1
            else:
                if label != -1:
                    raise ValueError(f"Expected label=-1 when target_valid=0 at {key}, got {label}")
                if tr_elig == 1 or ev_elig == 1:
                    raise ValueError(f"Ineligible target_valid=0 row marked eligible at {key}")
            if held_surgeries and vid in held_surgeries and (t_valid == 1 or tr_elig == 1 or ev_elig == 1):
                raise ValueError(f"Held surgery {vid} cannot be eligible for training/evaluation at {key}")
            if t_valid == 1 and (problem := active_row_problem(row)):
                raise ValueError(f"Unauthorized label at {key}: {problem}")
        else:
            if label not in VALID_LABELS:
                raise ValueError(f"Invalid labels found: {{{label}}}. Expected subset of {VALID_LABELS}.")
            eligible_count += 1

    for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
        overlap = split_videos[a] & split_videos[b]
        if overlap:
            raise ValueError(f"Surgery leakage between {a} and {b}: {sorted(overlap)}")

    return {"rows": len(recs), "eligible_rows": eligible_count}


def validate_manifest_df(
    df: Any,
    *,
    splits_v1: Mapping[str, Sequence[str]] | None = None,
) -> None:
    """Validate a pandas DataFrame manifest (supports both V1.0 and V1.1 schemas)."""
    if df.empty:
        raise ValueError("Manifest contains no rows.")
    is_v1_1 = "target_valid" in df.columns
    req_cols = V1_1_REQUIRED_COLUMNS if is_v1_1 else V1_0_REQUIRED_COLUMNS
    missing = [c for c in req_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Manifest missing required columns: {missing}")

    non_empty_cols = [c for c in req_cols if c != "exclusion_reason"]
    if df[non_empty_cols].isna().any().any():
        raise ValueError("Manifest contains NaN values in required columns.")

    bad_splits = set(df["split"].astype(str).unique()) - VALID_SPLITS
    if bad_splits:
        raise ValueError(f"Invalid splits found: {bad_splits}.")

    if is_v1_1:
        flags = df[["target_valid", "training_eligible", "evaluation_eligible"]].astype(int)
        if not flags.isin([0, 1]).all().all():
            raise ValueError("Invalid eligibility flags.")
        eligible = (flags["training_eligible"] == 1) | (flags["evaluation_eligible"] == 1)
        if (eligible & (flags["target_valid"] == 0)).any():
            raise ValueError("Ineligible target_valid=0 row marked eligible.")
        if ((flags["training_eligible"] == 1) & (df["split"] != "train")).any() or (
            (flags["evaluation_eligible"] == 1) & (df["split"] == "train")
        ).any():
            raise ValueError("An eligibility flag does not match the split.")
        if (eligible & df["video_id"].isin(HELD_SURGERIES)).any():
            raise ValueError("A held surgery cannot be eligible.")
        bad_valid = set(df.loc[df["target_valid"].astype(int) == 1, "label"].astype(int).unique()) - VALID_LABELS
        if bad_valid:
            raise ValueError(f"Invalid labels found: {bad_valid}. Expected subset of {VALID_LABELS}.")
        for row in df.loc[df["target_valid"].astype(int) == 1].fillna({"exclusion_reason": ""}).to_dict("records"):
            if problem := active_row_problem(row):
                raise ValueError(f"Unauthorized label at ({row['video_id']}, {row['timestamp_sec']}): {problem}")
        if (df["img_relpath"] != df["video_id"].astype(str) + "/" + df["timestamp_sec"].astype(int).map("{:06d}.jpg".format)).any():
            raise ValueError("An image path is not the labelled second of its recording.")
        bad_invalid = set(df.loc[df["target_valid"].astype(int) == 0, "label"].astype(int).unique()) - {-1}
        if bad_invalid:
            raise ValueError(f"Expected label=-1 when target_valid=0, found {bad_invalid}.")
    else:
        bad_labels = set(df["label"].astype(int).unique()) - VALID_LABELS
        if bad_labels:
            raise ValueError(f"Invalid labels found: {bad_labels}. Expected subset of {VALID_LABELS}.")

    split_videos = {
        s: set(df.loc[df["split"] == s, "video_id"].astype(str).unique())
        for s in VALID_SPLITS
    }
    for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
        overlap = split_videos[a] & split_videos[b]
        if overlap:
            raise ValueError(f"Surgery leakage between {a} and {b}: {sorted(overlap)}")

    if df.duplicated(["video_id", "timestamp_sec"]).any():
        raise ValueError("Duplicate (video_id, timestamp_sec) rows.")
    if (df["frame_idx"].astype(int) != df["timestamp_sec"].astype(int) * 25).any():
        raise ValueError("frame_idx mismatch: expected timestamp_sec * 25.")

    if splits_v1 is not None:
        v1_map = {str(v): str(s) for s, vids in splits_v1.items() for v in vids}
        for row in df[["video_id", "split"]].drop_duplicates().itertuples(index=False):
            vid, sp = str(row.video_id), str(row.split)
            if v1_map.get(vid) != sp:
                raise ValueError(f"Split drift for {vid}: {sp!r} != frozen V1 {v1_map.get(vid)!r}")


def resolve_causal_window_slots(
    video_dir: Path,
    video_id: str,
    endpoint_sec: int,
    window_sec: int,
    *,
    playback_cutoff_sec: int | None = None,
    missing_history_policy: str = "zero_pad_and_mask",
    suffix: str = ".jpg",
) -> list[dict[str, Any]]:
    """Resolve strictly causal past-only frame slots [t-(W-1)..t] with NO endpoint substitution.

    - Raises `ValueError` if `endpoint_sec > playback_cutoff_sec`.
    - Raises `FileNotFoundError` if the current endpoint frame `endpoint_sec` is missing.
    - For missing earlier slots (`offset > 0`), NEVER places the endpoint or any later frame
      into an earlier slot; emits `exists=False` and `resolved_path=None` (or an earlier
      past frame strictly `< slot_sec` when `missing_history_policy == "past_hold_and_mask"`).
    """
    if window_sec < 1:
        raise ValueError(f"window_sec must be >= 1, got {window_sec}")
    if missing_history_policy not in VALID_HISTORY_POLICIES:
        raise ValueError(
            f"Unknown missing_history_policy {missing_history_policy!r}; "
            f"expected one of {sorted(VALID_HISTORY_POLICIES)}"
        )
    if playback_cutoff_sec is not None and endpoint_sec > playback_cutoff_sec:
        raise ValueError(
            f"Causal violation for {video_id}: endpoint_sec={endpoint_sec} > "
            f"playback_cutoff_sec={playback_cutoff_sec}"
        )

    endpoint_path = video_dir / f"{endpoint_sec:06d}{suffix}"
    if not endpoint_path.is_file():
        raise FileNotFoundError(
            f"Missing current endpoint frame for {video_id} at t={endpoint_sec}s: {endpoint_path}"
        )

    slots: list[dict[str, Any]] = []
    last_past_path: Path | None = None
    last_past_sec: int | None = None

    for offset in range(window_sec - 1, -1, -1):
        slot_sec = endpoint_sec - offset
        if offset == 0:
            slots.append(
                {
                    "requested_sec": slot_sec,
                    "resolved_sec": slot_sec,
                    "path": endpoint_path,
                    "history_valid": True,
                    "missing_reason": "",
                }
            )
            continue

        if slot_sec < 0:
            slots.append(
                {
                    "requested_sec": slot_sec,
                    "resolved_sec": None,
                    "path": None,
                    "history_valid": False,
                    "missing_reason": "before_video_start",
                }
            )
            continue

        candidate = video_dir / f"{slot_sec:06d}{suffix}"
        if candidate.is_file():
            last_past_path = candidate
            last_past_sec = slot_sec
            slots.append(
                {
                    "requested_sec": slot_sec,
                    "resolved_sec": slot_sec,
                    "path": candidate,
                    "history_valid": True,
                    "missing_reason": "",
                }
            )
        elif missing_history_policy == "past_hold_and_mask" and last_past_path is not None:
            # Strictly earlier frame only — never substitutes current endpoint or future frame
            slots.append(
                {
                    "requested_sec": slot_sec,
                    "resolved_sec": last_past_sec,
                    "path": last_past_path,
                    "history_valid": False,
                    "missing_reason": "missing_past_frame_held_earlier",
                }
            )
        else:
            slots.append(
                {
                    "requested_sec": slot_sec,
                    "resolved_sec": None,
                    "path": None,
                    "history_valid": False,
                    "missing_reason": "missing_past_frame",
                }
            )

    return slots


def compute_segment_weights(segment_ids: Sequence[str]) -> list[float]:
    """Return inverse segment-length weights normalized to mean 1.0 (prevents dominance)."""
    if not segment_ids:
        return []
    counts = Counter(str(s) for s in segment_ids)
    raw = [1.0 / counts[str(s)] for s in segment_ids]
    mean_w = sum(raw) / len(raw)
    return [w / mean_w for w in raw]


def aggregate_segment_predictions(
    segment_ids: Sequence[str],
    probs: Sequence[Sequence[float]],
    labels: Sequence[int],
) -> list[dict[str, Any]]:
    """Aggregate frame probabilities to one equal-weight record per segment."""
    if not (len(segment_ids) == len(probs) == len(labels)):
        raise ValueError("segment_ids, probs, and labels must share equal length.")
    groups: dict[str, dict[str, Any]] = {}
    for seg_id, prob_vec, lab in zip(segment_ids, probs, labels):
        sid = str(seg_id)
        if sid not in groups:
            groups[sid] = {"label": int(lab), "sum": [0.0] * len(prob_vec), "n": 0}
        elif groups[sid]["label"] != int(lab):
            raise ValueError(f"Conflicting labels inside segment {sid}")
        for i, p in enumerate(prob_vec):
            groups[sid]["sum"][i] += float(p)
        groups[sid]["n"] += 1

    out: list[dict[str, Any]] = []
    for sid in sorted(groups):
        n = groups[sid]["n"]
        avg_probs = [s / n for s in groups[sid]["sum"]]
        pred = max(range(len(avg_probs)), key=lambda i: avg_probs[i])
        out.append({"segment_id": sid, "label": groups[sid]["label"], "pred": pred, "probs": avg_probs, "frames": n})
    return out


class ConsistentClipTransform:
    """Apply identical spatial/photometric augmentation across every frame in a temporal clip.

    Intentionally omits RandomHorizontalFlip to preserve left/right surgical anatomy.
    """

    def __init__(self, split: str = "train", image_size: int = 256, seed: int | None = None) -> None:
        self.split = split
        self.image_size = image_size
        self._rng = random.Random(seed) if seed is not None else None

    def __call__(self, images: Sequence[Any]) -> list[Any]:
        import torchvision.transforms.functional as TF
        from torchvision import transforms as T

        if self.split != "train":
            return [
                TF.normalize(
                    TF.to_tensor(TF.resize(im, [self.image_size, self.image_size])),
                    IMAGENET_MEAN,
                    IMAGENET_STD,
                )
                for im in images
            ]

        ref = images[0]
        if self._rng is not None:
            w, h = ref.size
            scale = self._rng.uniform(0.85, 1.0)
            ratio = self._rng.uniform(0.9, 1.1)
            area = w * h * scale
            crop_w = min(w, max(1, int(round(math.sqrt(area * ratio)))))
            crop_h = min(h, max(1, int(round(math.sqrt(area / ratio)))))
            top = self._rng.randint(0, max(0, h - crop_h))
            left = self._rng.randint(0, max(0, w - crop_w))
            angle = self._rng.uniform(-10.0, 10.0)
            bri = self._rng.uniform(0.8, 1.2)
            con = self._rng.uniform(0.8, 1.2)
            sat = self._rng.uniform(0.85, 1.15)
            hue = self._rng.uniform(-0.02, 0.02)
        else:
            top, left, crop_h, crop_w = T.RandomResizedCrop.get_params(
                ref, scale=(0.85, 1.0), ratio=(0.9, 1.1)
            )
            angle = float(T.RandomRotation.get_params([-10.0, 10.0]))
            _, bri, con, sat, hue = T.ColorJitter.get_params(
                brightness=(0.8, 1.2),
                contrast=(0.8, 1.2),
                saturation=(0.85, 1.15),
                hue=(-0.02, 0.02),
            )

        out = []
        for im in images:
            x = TF.resized_crop(im, top, left, crop_h, crop_w, [self.image_size, self.image_size])
            x = TF.rotate(x, angle)
            x = TF.adjust_brightness(x, float(bri))
            x = TF.adjust_contrast(x, float(con))
            x = TF.adjust_saturation(x, float(sat))
            x = TF.adjust_hue(x, float(hue))
            x = TF.to_tensor(x)
            x = TF.normalize(x, IMAGENET_MEAN, IMAGENET_STD)
            out.append(x)
        return out


def get_default_transforms(split: str = "train", image_size: int = 256) -> Any:
    """Domain-safe torchvision transforms for laparoscopic cholecystectomy (NO horizontal flip)."""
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


class TwoStructuresDataset:
    """Map-style dataset reading verified 1 FPS frames for Two Structures (0/1/2)."""

    def __init__(
        self,
        manifest_csv: str | Path,
        cache_root: str | Path,
        split: str,
        *,
        transform: Callable[[Any], Any] | None = None,
        clip_transform: Callable[[Sequence[Any]], Sequence[Any]] | None = None,
        include_background: bool = True,
        require_eligible: bool = True,
        require_all_classes: bool | None = None,
        window_sec: int = 1,
        missing_history_policy: str = "zero_pad_and_mask",
        playback_cutoff_sec: int | None = None,
        splits_v1_json: str | Path | None = None,
        return_torch: bool = True,
        unseal_test: bool = False,
        verify_activation: bool = True,
        allow_legacy_v1_0: bool = False,
    ) -> None:
        import pandas as pd

        from surgcoach.data.io_safety import sha256_file
        from surgcoach.data.splits import SPLIT_FILE, split_map

        if split == "test" and not unseal_test:
            raise PermissionError("Test labels are sealed. The final evaluation passes unseal_test=True")
        if split not in VALID_SPLITS:
            raise ValueError(f"Unknown split {split!r}; expected one of {sorted(VALID_SPLITS)}")
        if window_sec < 1:
            raise ValueError(f"window_sec must be >= 1, got {window_sec}")
        if missing_history_policy not in VALID_HISTORY_POLICIES:
            raise ValueError(f"Unknown missing_history_policy {missing_history_policy!r}")
        if transform is not None and window_sec > 1:
            raise ValueError("Use clip_transform for windows. A per-frame transform changes each frame differently.")

        check_header(manifest_csv)
        df = pd.read_csv(manifest_csv, keep_default_na=True, dtype={"exclusion_reason": str})
        if "target_valid" not in df.columns and not (allow_legacy_v1_0 and sha256_file(manifest_csv) == V1_0_MANIFEST_SHA256):
            raise PermissionError("A manifest without eligibility columns has no authorized label")
        if "exclusion_reason" in df.columns:
            df["exclusion_reason"] = df["exclusion_reason"].fillna("")
        splits_v1 = json.loads(Path(splits_v1_json or SPLIT_FILE).read_text(encoding="utf-8"))
        validate_manifest_df(df, splits_v1=splits_v1)
        if verify_activation and "target_valid" in df.columns and (df["target_valid"].astype(int) == 1).any():
            # Eligible labels are served only from a folder whose acceptance record fits these exact files.
            from surgcoach.data.weak_labels import verify_activation as check_folder

            if check_folder(Path(manifest_csv), split_map(splits_v1)) is None:
                raise ValueError("Labels are active but the folder is inactive")

        sub = df.loc[df["split"] == split].copy()
        is_v1_1 = "target_valid" in sub.columns
        if is_v1_1 and require_eligible:
            elig_col = "training_eligible" if split == "train" else "evaluation_eligible"
            sub = sub.loc[(sub["target_valid"].astype(int) == 1) & (sub[elig_col].astype(int) == 1)].copy()
        if not include_background:
            sub = sub.loc[~sub["source_type"].astype(str).str.startswith("background")].copy()

        self.cache_root = Path(cache_root)
        self._cache = VerifiedCache()
        if missing_history_policy == "exclude" and window_sec > 1:
            keep_idx = []
            for idx, row in sub.iterrows():
                img_path = self.cache_root / str(row["img_relpath"])
                slots = resolve_causal_window_slots(
                    img_path.parent,
                    str(row["video_id"]),
                    int(row["timestamp_sec"]),
                    window_sec,
                    playback_cutoff_sec=playback_cutoff_sec,
                    missing_history_policy="zero_pad_and_mask",
                    suffix=img_path.suffix or ".jpg",
                )
                if all(s["history_valid"] for s in slots):
                    keep_idx.append(idx)
            sub = sub.loc[keep_idx].copy()

        if require_eligible and sub.empty:
            raise RuntimeError(
                f"Training/evaluation blocked for split={split!r}: 0 eligible rows authorized in {manifest_csv}."
            )

        need_all_classes = (split == "train" and require_eligible) if require_all_classes is None else require_all_classes
        if need_all_classes:
            present = set(sub["label"].astype(int).unique())
            missing_classes = sorted(VALID_LABELS - present)
            if missing_classes:
                raise ValueError(
                    f"Missing required Two Structures classes in split={split!r}: {missing_classes}"
                )

        self.df = sub.reset_index(drop=True)
        self.split = split
        self.transform = transform
        self.clip_transform = clip_transform
        self.include_background = include_background
        self.require_eligible = require_eligible
        self.window_sec = window_sec
        self.missing_history_policy = missing_history_policy
        self.playback_cutoff_sec = playback_cutoff_sec
        self.return_torch = return_torch

    def __len__(self) -> int:
        return len(self.df)

    def get_class_weights(self) -> list[float]:
        """Inverse-frequency weights for classes [0, 1, 2], failing if a class is absent."""
        counts = [int((self.df["label"].astype(int) == c).sum()) for c in (0, 1, 2)]
        missing = [c for c, n in enumerate(counts) if n == 0]
        if missing:
            raise ValueError(f"Cannot compute class weights; missing classes in split={self.split!r}: {missing}")
        total = sum(counts)
        raw = [total / (3.0 * c) for c in counts]
        mean_w = sum(raw) / 3.0
        return [round(w / mean_w, 4) for w in raw]

    def get_segment_weights(self) -> list[float]:
        """Inverse segment-length sample weights preventing long segments from dominating."""
        col = "segment_id" if "segment_id" in self.df.columns else "video_id"
        return compute_segment_weights(self.df[col].astype(str).tolist())

    def _to_array(self, img: Any) -> Any:
        import numpy as np

        arr = np.asarray(img, dtype=np.float32) / 255.0
        return np.transpose(arr, (2, 0, 1))

    def __getitem__(self, idx: int) -> dict[str, Any]:
        import numpy as np
        from PIL import Image

        row = self.df.iloc[idx]
        video_id = str(row["video_id"])
        t_sec = int(row["timestamp_sec"])
        img_path = self.cache_root / str(row["img_relpath"])

        slots = resolve_causal_window_slots(
            img_path.parent,
            video_id,
            t_sec,
            self.window_sec,
            playback_cutoff_sec=self.playback_cutoff_sec,
            missing_history_policy=self.missing_history_policy,
            suffix=img_path.suffix or ".jpg",
        )

        # Load valid RGB frames; keep None for missing padded history slots
        pil_frames: list[Any] = []
        valid_ref_size: tuple[int, int] | None = None
        for slot in slots:
            if slot["path"] is None:
                pil_frames.append(None)
                continue
            with Image.open(io.BytesIO(self._cache.read(slot["path"]))) as im:
                rgb = im.convert("RGB")
                valid_ref_size = rgb.size
                pil_frames.append(rgb)

        assert valid_ref_size is not None
        zero_pil = Image.new("RGB", valid_ref_size, (0, 0, 0))
        filled_pil = [im if im is not None else zero_pil for im in pil_frames]
        history_mask = [bool(s["history_valid"]) for s in slots]
        win_ts = [int(s["requested_sec"]) for s in slots]

        if self.clip_transform is not None:
            transformed = list(self.clip_transform(filled_pil))
            frames_out = []
            for t_im, raw_im in zip(transformed, pil_frames):
                if raw_im is None:
                    frames_out.append(t_im * 0.0)
                else:
                    frames_out.append(t_im)
        elif self.transform is not None:
            frames_out = [
                self.transform(im) if raw_im is not None else (self.transform(zero_pil) * 0.0)
                for im, raw_im in zip(filled_pil, pil_frames)
            ]
        else:
            frames_out = []
            for im, raw_im in zip(filled_pil, pil_frames):
                arr = self._to_array(im) if raw_im is not None else np.zeros(
                    (3, valid_ref_size[1], valid_ref_size[0]), dtype=np.float32
                )
                if self.return_torch:
                    import torch

                    frames_out.append(torch.from_numpy(arr))
                else:
                    frames_out.append(arr)

        if self.window_sec == 1:
            image_out = frames_out[0]
        elif self.return_torch:
            import torch

            image_out = torch.stack(frames_out, dim=0)
        else:
            image_out = np.stack(frames_out, axis=0)

        label_val = int(row["label"])
        seg_id = str(row["segment_id"]) if "segment_id" in self.df.columns else f"{video_id}_{t_sec}"

        if self.return_torch:
            import torch

            return {
                "image": image_out,
                "label": torch.tensor(label_val, dtype=torch.long),
                "history_mask": torch.tensor(history_mask, dtype=torch.bool),
                "window_timestamps_sec": torch.tensor(win_ts, dtype=torch.long),
                "video_id": video_id,
                "timestamp_sec": t_sec,
                "source_type": str(row["source_type"]),
                "segment_id": seg_id,
            }

        return {
            "image": image_out,
            "label": label_val,
            "history_mask": np.array(history_mask, dtype=bool),
            "window_timestamps_sec": np.array(win_ts, dtype=np.int64),
            "video_id": video_id,
            "timestamp_sec": t_sec,
            "source_type": str(row["source_type"]),
            "segment_id": seg_id,
        }
