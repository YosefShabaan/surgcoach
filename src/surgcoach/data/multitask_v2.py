"""Map-style dataset contract for SurgCoach V2 (Multi-task Student AI, Release v2.0).

Supports:
- Strict surgery-level split validation across train/val/test/ood_test and optional
  parity check against frozen manifests/v1.0/splits_v1.json.
- Single-frame (window_sec=1) and strictly causal past-only temporal windows
  (e.g., window_sec=16 -> [t-15 .. t], zero future leakage).
- Masked multi-task targets: Phase (7), Tools (7 binary), CVS Two Structures (0/1/2),
  Triplets (100 binary), Actions (7 canonical classes).
- Domain-safe surgical augmentations (NO RandomHorizontalFlip).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd
from PIL import Image

REQUIRED_COLUMNS = (
    "video_id",
    "frame_idx",
    "timestamp_sec",
    "split",
    "domain",
    "img_relpath",
    "phase_id",
    "has_phase",
    "tool_vec",
    "has_tools",
    "two_structures",
    "has_cvs",
    "triplet_ids",
    "has_triplets",
    "action_id",
    "has_action",
)

PHASE_NAMES = (
    "Preparation",
    "CalotTriangleDissection",
    "ClippingCutting",
    "GallbladderDissection",
    "GallbladderPackaging",
    "CleaningCoagulation",
    "GallbladderRetraction",
)
TOOL_NAMES = (
    "Grasper",
    "Bipolar",
    "Hook",
    "Scissors",
    "Clipper",
    "Irrigator",
    "SpecimenBag",
)
ACTION_NAMES = (
    "Dissecting",
    "Exposing",
    "Cutting",
    "Suctioning_Irrigating",
    "Coagulating",
    "Clipping_Unclipping",
    "Idle",
)

NUM_PHASES = len(PHASE_NAMES)
NUM_TOOLS = len(TOOL_NAMES)
NUM_CVS_CLASSES = 3
NUM_TRIPLETS = 100
NUM_ACTIONS = len(ACTION_NAMES)

VALID_SPLITS = {"train", "val", "test", "ood_test"}
VALID_DOMAINS = {"cholec80", "cholect50_extra", "cholecane_tw"}
VALID_CVS_LABELS = {0, 1, 2}

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def validate_v2_manifest_df(
    df: pd.DataFrame,
    splits_v1: dict[str, list[str]] | None = None,
) -> None:
    """Validate V2 multi-task manifest schema, label masks, domain rules, and split integrity."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"V2 manifest missing required columns: {missing}")

    if df.empty:
        raise ValueError("V2 manifest contains no rows.")

    if df[list(REQUIRED_COLUMNS)].isna().any().any():
        raise ValueError("V2 manifest contains NaN values in required columns.")

    bad_splits = set(df["split"].astype(str).unique()) - VALID_SPLITS
    if bad_splits:
        raise ValueError(f"Invalid splits found: {sorted(bad_splits)}")

    bad_domains = set(df["domain"].astype(str).unique()) - VALID_DOMAINS
    if bad_domains:
        raise ValueError(f"Invalid domains found: {sorted(bad_domains)}")

    if not (df["frame_idx"].astype(int) == df["timestamp_sec"].astype(int) * 25).all():
        raise ValueError("frame_idx must equal timestamp_sec * 25 for all rows.")

    if df.duplicated(subset=["video_id", "timestamp_sec"]).any():
        raise ValueError("Duplicate (video_id, timestamp_sec) keys found in V2 manifest.")

    # Surgery-level split disjointness across all splits including ood_test
    split_videos = {
        s: set(df.loc[df["split"] == s, "video_id"].astype(str).unique())
        for s in VALID_SPLITS
    }
    ordered_splits = sorted(VALID_SPLITS)
    for i in range(len(ordered_splits)):
        for j in range(i + 1, len(ordered_splits)):
            a, b = ordered_splits[i], ordered_splits[j]
            overlap = split_videos[a] & split_videos[b]
            if overlap:
                raise ValueError(f"Surgery leakage between {a} and {b}: {sorted(overlap)}")

    # Domain routing invariants
    extra_bad = df.loc[(df["domain"] == "cholect50_extra") & (df["split"] != "train"), "video_id"]
    if not extra_bad.empty:
        raise ValueError(
            f"cholect50_extra videos must be strictly in 'train': {sorted(extra_bad.astype(str).unique())}"
        )
    cane_bad = df.loc[(df["domain"] == "cholecane_tw") & (df["split"] != "ood_test"), "video_id"]
    if not cane_bad.empty:
        raise ValueError(
            f"cholecane_tw videos must be strictly in 'ood_test': {sorted(cane_bad.astype(str).unique())}"
        )

    # Optional frozen V1 parity check for all cholec80 rows
    if splits_v1 is not None:
        v1_map = {str(v): str(s) for s, vids in splits_v1.items() for v in vids}
        c80_df = df.loc[df["domain"] == "cholec80", ["video_id", "split"]].drop_duplicates()
        for row in c80_df.itertuples(index=False):
            vid, sp = str(row.video_id), str(row.split)
            if vid not in v1_map or v1_map[vid] != sp:
                raise ValueError(
                    f"Cholec80 split drift for {vid}: {sp!r} != frozen V1 {v1_map.get(vid)!r}"
                )

    # Mask and label range checks
    mask_cols = ["has_phase", "has_tools", "has_cvs", "has_triplets", "has_action"]
    for col in mask_cols:
        bad = set(df[col].astype(int).unique()) - {0, 1}
        if bad:
            raise ValueError(f"Invalid mask values in {col}: {sorted(bad)}")
    if (df[mask_cols].astype(int).sum(axis=1) < 1).any():
        raise ValueError("Every row must have at least one active task mask (has_* == 1).")

    bad_phase = set(df.loc[df["has_phase"] == 1, "phase_id"].astype(int).unique()) - set(range(NUM_PHASES))
    if bad_phase:
        raise ValueError(f"Invalid phase_id values: {sorted(bad_phase)}")

    bad_cvs = set(df.loc[df["has_cvs"] == 1, "two_structures"].astype(int).unique()) - VALID_CVS_LABELS
    if bad_cvs:
        raise ValueError(f"Invalid two_structures values: {sorted(bad_cvs)}")

    bad_action = set(df.loc[df["has_action"] == 1, "action_id"].astype(int).unique()) - set(range(NUM_ACTIONS))
    if bad_action:
        raise ValueError(f"Invalid action_id values: {sorted(bad_action)}")


def get_default_v2_transforms(split: str = "train", image_size: int = 256) -> Any:
    """Domain-safe torchvision transforms for laparoscopic cholecystectomy.

    Intentionally omits RandomHorizontalFlip to preserve left/right surgical anatomy.
    """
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


def _parse_tool_vec(raw: str) -> np.ndarray:
    parts = str(raw).split(";")
    if len(parts) != NUM_TOOLS:
        raise ValueError(f"Expected {NUM_TOOLS} tool values, got {raw!r}")
    return np.array([float(int(p)) for p in parts], dtype=np.float32)


def _parse_triplet_vec(raw: str, has_triplets: int) -> np.ndarray:
    vec = np.zeros(NUM_TRIPLETS, dtype=np.float32)
    if has_triplets != 1:
        return vec
    for tok in str(raw).split(";"):
        tid = int(tok)
        if not (0 <= tid < NUM_TRIPLETS):
            raise ValueError(f"Invalid triplet ID {tid} in {raw!r}")
        vec[tid] = 1.0
    return vec


class MultiTaskSurgicalDataset:
    """Map-style dataset reading 1 FPS cached frames with masked V2 multi-task targets."""

    def __init__(
        self,
        manifest_csv: str | Path,
        cache_root: str | Path,
        split: str,
        *,
        transform: Callable[[Image.Image], Any] | None = None,
        window_sec: int = 1,
        domains: tuple[str, ...] | set[str] | None = None,
        require_any_task: tuple[str, ...] | None = None,
        splits_v1_json: str | Path | None = None,
        return_torch: bool = True,
    ) -> None:
        if split not in VALID_SPLITS:
            raise ValueError(f"Unknown split {split!r}; expected one of {sorted(VALID_SPLITS)}")
        if window_sec < 1:
            raise ValueError(f"window_sec must be >= 1, got {window_sec}")

        df = pd.read_csv(manifest_csv, dtype={"tool_vec": str, "triplet_ids": str})
        splits_v1 = (
            json.loads(Path(splits_v1_json).read_text(encoding="utf-8"))
            if splits_v1_json is not None
            else None
        )
        validate_v2_manifest_df(df, splits_v1=splits_v1)

        sub = df.loc[df["split"] == split].copy()
        if domains is not None:
            domain_set = set(domains)
            sub = sub.loc[sub["domain"].isin(domain_set)].copy()
        if require_any_task is not None:
            mask = np.zeros(len(sub), dtype=bool)
            for flag_col in require_any_task:
                mask |= sub[flag_col].astype(int).to_numpy() == 1
            sub = sub.loc[mask].copy()

        self.df = sub.reset_index(drop=True)
        self.cache_root = Path(cache_root)
        self.split = split
        self.transform = transform
        self.window_sec = window_sec
        self.return_torch = return_torch

    def __len__(self) -> int:
        return len(self.df)

    def get_task_counts(self) -> dict[str, int]:
        """Return number of rows with active supervision mask per task."""
        return {
            col: int((self.df[col].astype(int) == 1).sum())
            for col in ("has_phase", "has_tools", "has_cvs", "has_triplets", "has_action")
        }

    def _resolve_frame_path(self, video_dir: Path, sec: int, suffix: str, fallback_path: Path) -> Path:
        # Strictly causal: clamp negative timestamps to 0 and never look into future frames (> t).
        sec_clamped = max(0, sec)
        primary = video_dir / f"{sec_clamped:06d}{suffix}"
        if primary.exists():
            return primary
        alt_suffix = ".png" if suffix.lower() == ".jpg" else ".jpg"
        alt = video_dir / f"{sec_clamped:06d}{alt_suffix}"
        if alt.exists():
            return alt
        return fallback_path

    def _load_frame(self, video_dir: Path, sec: int, suffix: str, fallback_path: Path) -> Any:
        path = self._resolve_frame_path(video_dir, sec, suffix, fallback_path)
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
        row = self.df.iloc[idx]
        t_sec = int(row["timestamp_sec"])
        fallback_path = self.cache_root / str(row["img_relpath"])
        video_dir = fallback_path.parent
        suffix = fallback_path.suffix or ".jpg"

        if self.window_sec == 1:
            image_out = self._load_frame(video_dir, t_sec, suffix, fallback_path)
        else:
            # Causal window: [t-(W-1), ..., t-1, t] — strictly zero future frames
            frames = [
                self._load_frame(video_dir, t_sec - offset, suffix, fallback_path)
                for offset in range(self.window_sec - 1, -1, -1)
            ]
            if self.return_torch:
                import torch

                image_out = torch.stack(frames, dim=0)  # [W, 3, H, W]
            else:
                image_out = np.stack(frames, axis=0)  # [W, 3, H, W]

        has_phase = bool(int(row["has_phase"]))
        has_tools = bool(int(row["has_tools"]))
        has_cvs = bool(int(row["has_cvs"]))
        has_triplets = bool(int(row["has_triplets"]))
        has_action = bool(int(row["has_action"]))

        phase_id = int(row["phase_id"])
        tool_arr = _parse_tool_vec(str(row["tool_vec"]))
        two_struct = int(row["two_structures"])
        triplet_arr = _parse_triplet_vec(str(row["triplet_ids"]), int(has_triplets))
        action_id = int(row["action_id"])

        if self.return_torch:
            import torch

            return {
                "image": image_out,
                "phase_id": torch.tensor(phase_id, dtype=torch.long),
                "has_phase": torch.tensor(has_phase, dtype=torch.bool),
                "tool_vec": torch.from_numpy(tool_arr),
                "has_tools": torch.tensor(has_tools, dtype=torch.bool),
                "two_structures": torch.tensor(two_struct, dtype=torch.long),
                "has_cvs": torch.tensor(has_cvs, dtype=torch.bool),
                "triplet_vec": torch.from_numpy(triplet_arr),
                "has_triplets": torch.tensor(has_triplets, dtype=torch.bool),
                "action_id": torch.tensor(action_id, dtype=torch.long),
                "has_action": torch.tensor(has_action, dtype=torch.bool),
                "video_id": str(row["video_id"]),
                "timestamp_sec": t_sec,
                "domain": str(row["domain"]),
                "split": str(row["split"]),
            }

        return {
            "image": image_out,
            "phase_id": phase_id,
            "has_phase": has_phase,
            "tool_vec": tool_arr,
            "has_tools": has_tools,
            "two_structures": two_struct,
            "has_cvs": has_cvs,
            "triplet_vec": triplet_arr,
            "has_triplets": has_triplets,
            "action_id": action_id,
            "has_action": has_action,
            "video_id": str(row["video_id"]),
            "timestamp_sec": t_sec,
            "domain": str(row["domain"]),
            "split": str(row["split"]),
        }
