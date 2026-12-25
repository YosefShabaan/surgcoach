"""Map-style dataset contract for SurgCoach V2.1-rc1 (Multi-task Student AI).

Pure Python stdlib at import time so key-window masks, cache availability checks,
masked denominator calculations, and schema validation run without numpy/pandas/torch.

Key V2.1-rc1 repairs over V2.0:
  - Preserves V1.1 CVS provenance (`cvs_observed_grade`, `cvs_grade_origin`,
    `has_cvs_observation`) separately from loss-facing `has_cvs` and `two_structures`.
  - Carries explicit `surgery_hold`, `is_black_frame`, `recorded_triplet_ids`,
    `identity_verified`, `joint_training_eligible`, `is_action_gap`,
    `action_hist3_complete`, `action_hist3_reason`, and `action_hist16_complete`.
  - `MultiTaskSurgicalDataset` defaults to `allow_unverified_identities=False`,
    `exclude_surgery_holds=True`, `exclude_black_frames=True`, and uses strict
    causal window resolution (NO endpoint substitution, `FileNotFoundError` on
    missing endpoint, optional `playback_cutoff_sec`).
  - Domain-safe augmentations (NO RandomHorizontalFlip).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence, Set as AbstractSet
import io
import json
from pathlib import Path
from typing import Any, Callable

try:
    from surgcoach.data.cache_audit import VerifiedCache, verify_cache_completeness
    from surgcoach.data.io_safety import sha256_file
    from surgcoach.data.two_structures import GRADED_SOURCES, HELD_SURGERIES, check_header, resolve_causal_window_slots
except ImportError:  # pragma: no cover
    from .cache_audit import VerifiedCache, verify_cache_completeness
    from .io_safety import sha256_file
    from .two_structures import GRADED_SOURCES, HELD_SURGERIES, check_header, resolve_causal_window_slots

V2_1_REQUIRED_COLUMNS = (
    "video_id",
    "frame_idx",
    "timestamp_sec",
    "split",
    "domain",
    "img_relpath",
    "identity_verified",
    "joint_training_eligible",
    "surgery_hold",
    "is_black_frame",
    "phase_id",
    "has_phase",
    "tool_vec",
    "has_tools",
    "two_structures",
    "has_cvs",
    "cvs_observed_grade",
    "has_cvs_observation",
    "cvs_grade_origin",
    "triplet_ids",
    "has_triplets",
    "recorded_triplet_ids",
    "action_id",
    "has_action",
    "is_action_gap",
    "action_hist3_complete",
    "action_hist3_reason",
    "action_hist16_complete",
)
REQUIRED_COLUMNS = V2_1_REQUIRED_COLUMNS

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

TASK_MASK_COLS = ("has_phase", "has_tools", "has_cvs", "has_triplets", "has_action")
VALID_SPLITS = {"train", "val", "test", "ood_test"}
VALID_DOMAINS = {"cholec80", "cholect50_extra", "cholecane_tw"}
VALID_CVS_LABELS = {0, 1, 2}

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def derive_key_window_mask(
    listed_keys: AbstractSet[int],
    endpoint_key: int,
    window_len: int,
) -> tuple[list[int], list[bool]]:
    """Derive causal past-only key window [t-(W-1)..t] and exact boolean presence mask."""
    if window_len < 1:
        raise ValueError(f"window_len must be >= 1, got {window_len}")
    keys = [int(endpoint_key) - offset for offset in range(window_len - 1, -1, -1)]
    mask = [(k >= 0 and k in listed_keys) for k in keys]
    return keys, mask


def check_domain_cache_availability(
    cache_root: Path,
    expected_counts_by_domain: Mapping[str, Mapping[str, int]],
    *,
    mode: str = "auto",
    expected_size: int | None = 256,
) -> dict[str, Any]:
    """Verify frame cache completeness independently for each domain (never conflated)."""
    results: dict[str, Any] = {}
    for domain, expected_counts in sorted(expected_counts_by_domain.items()):
        dom_dir = cache_root if domain == "cholec80" else (cache_root / domain)
        results[domain] = verify_cache_completeness(
            dom_dir,
            dict(expected_counts),
            mode=mode,
            expected_size=expected_size,
        )
    all_ready = bool(results) and all(v["status"] == "READY" for v in results.values())
    return {
        "overall_status": "READY" if all_ready else "BLOCKED_OR_INCOMPLETE",
        "by_domain": results,
    }


def compute_masked_task_denominators(batch: Mapping[str, Any]) -> dict[str, int]:
    """Compute exact active sample count per task mask inside a batch or sample dict."""
    denoms: dict[str, int] = {}
    for col in TASK_MASK_COLS:
        val = batch.get(col)
        if val is None:
            denoms[col] = 0
        elif isinstance(val, bool):
            denoms[col] = int(val)
        elif hasattr(val, "sum") and callable(val.sum):
            denoms[col] = int(val.sum().item() if hasattr(val.sum(), "item") else val.sum())
        elif isinstance(val, Iterable) and not isinstance(val, (str, bytes)):
            denoms[col] = sum(int(bool(x)) for x in val)
        else:
            denoms[col] = int(bool(val))
    return denoms


def validate_v2_manifest_df(
    df: Any,
    splits_v1: dict[str, list[str]] | None = None,
) -> None:
    """Validate a V2.1-rc1 pandas DataFrame manifest (schema, masks, holds, split integrity)."""
    missing = [c for c in V2_1_REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"V2.1 manifest missing required columns: {missing}")
    if df.empty:
        raise ValueError("V2.1 manifest contains no rows.")
    if df[list(V2_1_REQUIRED_COLUMNS)].isna().any().any():
        raise ValueError("V2.1 manifest contains NaN values in required columns.")

    bad_splits = set(df["split"].astype(str).unique()) - VALID_SPLITS
    if bad_splits:
        raise ValueError(f"Invalid splits found: {sorted(bad_splits)}")
    bad_domains = set(df["domain"].astype(str).unique()) - VALID_DOMAINS
    if bad_domains:
        raise ValueError(f"Invalid domains found: {sorted(bad_domains)}")

    if not (df["frame_idx"].astype(int) == df["timestamp_sec"].astype(int) * 25).all():
        raise ValueError("frame_idx must equal timestamp_sec * 25 for all rows.")
    if df.duplicated(subset=["video_id", "timestamp_sec"]).any():
        raise ValueError("Duplicate (video_id, timestamp_sec) keys found in V2.1 manifest.")

    forms = {"cholec80": r"video\d{2}", "cholect50_extra": r"VID\d{2,3}", "cholecane_tw": r"CholeCANE_\w+"}
    for name, form in forms.items():
        if not df.loc[df["domain"] == name, "video_id"].astype(str).str.fullmatch(form).all():
            raise ValueError(f"A {name} recording has an unknown name")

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

    extra_bad = df.loc[(df["domain"] == "cholect50_extra") & (df["split"] != "train"), "video_id"]
    if not extra_bad.empty:
        raise ValueError(f"cholect50_extra videos must be strictly in 'train': {sorted(extra_bad.astype(str).unique())}")
    cane_bad = df.loc[(df["domain"] == "cholecane_tw") & (df["split"] != "ood_test"), "video_id"]
    if not cane_bad.empty:
        raise ValueError(f"cholecane_tw videos must be strictly in 'ood_test': {sorted(cane_bad.astype(str).unique())}")

    prefix = df["domain"].map({"cholec80": ""}).fillna(df["domain"].astype(str) + "/")
    expected = prefix + df["video_id"].astype(str) + "/" + df["timestamp_sec"].astype(int).map("{:06d}.jpg".format)
    if (df["img_relpath"].astype(str) != expected).any():
        raise ValueError("An image path is not the labelled second of its recording.")
    if ((df["domain"] == "cholec80") & df["video_id"].isin(HELD_SURGERIES) & (df["surgery_hold"].astype(int) != 1)).any():
        raise ValueError("A held surgery has lost its hold.")
    cvs = df.loc[df["has_cvs"].astype(int) == 1]
    if ((cvs["two_structures"].astype(int) != cvs["cvs_observed_grade"].astype(int)) | (cvs["has_cvs_observation"].astype(int) != 1)
            | ~cvs["cvs_grade_origin"].isin(GRADED_SOURCES)).any():
        raise ValueError("A CVS target disagrees with its recorded observation.")

    # Surgery holds must have ALL 5 loss-facing masks zeroed
    held_rows = df.loc[df["surgery_hold"].astype(int) == 1]
    if not held_rows.empty and (held_rows[list(TASK_MASK_COLS)].astype(int).sum(axis=1) != 0).any():
        raise ValueError("Held surgery rows must have all 5 loss-facing task masks set to 0.")

    # Black frames must never carry triplet supervision
    black_rows = df.loc[df["is_black_frame"].astype(int) == 1]
    if not black_rows.empty and (black_rows["has_triplets"].astype(int) != 0).any():
        raise ValueError("Black frames must have has_triplets == 0.")

    if splits_v1 is not None:
        v1_map = {str(v): str(s) for s, vids in splits_v1.items() for v in vids}
        c80_df = df.loc[df["domain"] == "cholec80", ["video_id", "split"]].drop_duplicates()
        for row in c80_df.itertuples(index=False):
            vid, sp = str(row.video_id), str(row.split)
            if vid not in v1_map or v1_map[vid] != sp:
                raise ValueError(f"Cholec80 split drift for {vid}: {sp!r} != frozen V1 {v1_map.get(vid)!r}")

    for col in TASK_MASK_COLS:
        bad = set(df[col].astype(int).unique()) - {0, 1}
        if bad:
            raise ValueError(f"Invalid mask values in {col}: {sorted(bad)}")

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


def _parse_tool_vec(raw: str) -> Any:
    import numpy as np

    parts = str(raw).split(";")
    if len(parts) != NUM_TOOLS:
        raise ValueError(f"Expected {NUM_TOOLS} tool values, got {raw!r}")
    return np.array([float(int(p)) for p in parts], dtype=np.float32)


def _parse_triplet_vec(raw: str, has_triplets: int) -> Any:
    import numpy as np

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
    """Map-style dataset reading 1 FPS cached frames with masked V2.1-rc1 multi-task targets."""

    def __init__(
        self,
        manifest_csv: str | Path,
        cache_root: str | Path,
        split: str,
        *,
        transform: Callable[[Any], Any] | None = None,
        clip_transform: Callable[[Sequence[Any]], Sequence[Any]] | None = None,
        window_sec: int = 1,
        missing_history_policy: str = "zero_pad_and_mask",
        playback_cutoff_sec: int | None = None,
        domains: tuple[str, ...] | set[str] | None = None,
        require_any_task: tuple[str, ...] | None = None,
        allow_unverified_identities: bool = False,
        exclude_surgery_holds: bool = True,
        exclude_black_frames: bool = True,
        allow_uncalibrated_timing: bool = False,
        splits_v1_json: str | Path | None = None,
        return_torch: bool = True,
        unseal_test: bool = False,
        verify_release: bool = True,
    ) -> None:
        import numpy as np
        import pandas as pd

        from surgcoach.data.splits import SPLIT_FILE
        from surgcoach.data.weak_labels import verify_cvs_rows

        if split in ("test", "ood_test") and not unseal_test:
            raise PermissionError("Test labels are sealed. The final evaluation passes unseal_test=True")
        if split not in VALID_SPLITS:
            raise ValueError(f"Unknown split {split!r}; expected one of {sorted(VALID_SPLITS)}")
        if window_sec < 1:
            raise ValueError(f"window_sec must be >= 1, got {window_sec}")
        if transform is not None and window_sec > 1:
            raise ValueError("Use clip_transform for windows. A per-frame transform changes each frame differently.")

        check_header(manifest_csv)
        df = pd.read_csv(
            manifest_csv,
            dtype={
                "tool_vec": str,
                "triplet_ids": str,
                "recorded_triplet_ids": str,
                "cvs_grade_origin": str,
                "action_hist3_reason": str,
            },
        )
        splits_v1 = json.loads(Path(splits_v1_json or SPLIT_FILE).read_text(encoding="utf-8"))
        validate_v2_manifest_df(df, splits_v1=splits_v1)
        if verify_release:
            summary = json.loads((Path(manifest_csv).parent / "summary_v2.json").read_text(encoding="utf-8"))
            if sha256_file(manifest_csv) != summary["sha256"]["manifest_multitask_v2.csv"]:
                raise ValueError("The manifest does not match its release summary")
            cvs = df.loc[df["has_cvs"].astype(int) == 1]
            verify_cvs_rows(zip(cvs["video_id"], cvs["timestamp_sec"].astype(int), cvs["two_structures"].astype(int), cvs["split"]),
                            Path(manifest_csv).parent, summary.get("cvs_authorization"))

        sub = df.loc[df["split"] == split].copy()
        if not allow_unverified_identities:
            sub = sub.loc[sub["identity_verified"].astype(int) == 1].copy()
        if exclude_surgery_holds:
            sub = sub.loc[sub["surgery_hold"].astype(int) == 0].copy()
        if exclude_black_frames:
            sub = sub.loc[sub["is_black_frame"].astype(int) == 0].copy()
        if not allow_uncalibrated_timing:
            # Triplets were labelled on the CholecT50 images. Until their timing against Cholec80
            # is accepted, they must not supervise a Cholec80 frame. Use the task view instead.
            uncalibrated = (sub["domain"] == "cholec80") & (sub["joint_training_eligible"].astype(int) == 0)
            sub.loc[uncalibrated, "has_triplets"] = 0
            sub.loc[uncalibrated, "triplet_ids"] = "-1"
        if domains is not None:
            sub = sub.loc[sub["domain"].isin(set(domains))].copy()
        if require_any_task is not None:
            mask = np.zeros(len(sub), dtype=bool)
            for flag_col in require_any_task:
                mask |= sub[flag_col].astype(int).to_numpy() == 1
            sub = sub.loc[mask].copy()

        self.df = sub.reset_index(drop=True)
        self.cache_root = Path(cache_root)
        self._cache = VerifiedCache()
        self.split = split
        self.transform = transform
        self.clip_transform = clip_transform
        self.window_sec = window_sec
        self.missing_history_policy = missing_history_policy
        self.playback_cutoff_sec = playback_cutoff_sec
        self.return_torch = return_torch

    def __len__(self) -> int:
        return len(self.df)

    def get_task_counts(self) -> dict[str, int]:
        return {col: int((self.df[col].astype(int) == 1).sum()) for col in TASK_MASK_COLS}

    def __getitem__(self, idx: int) -> dict[str, Any]:
        import numpy as np
        from PIL import Image

        row = self.df.iloc[idx]
        video_id = str(row["video_id"])
        t_sec = int(row["timestamp_sec"])
        endpoint_path = self.cache_root / str(row["img_relpath"])

        slots = resolve_causal_window_slots(
            endpoint_path.parent,
            video_id,
            t_sec,
            self.window_sec,
            playback_cutoff_sec=self.playback_cutoff_sec,
            missing_history_policy=self.missing_history_policy,
            suffix=endpoint_path.suffix or ".jpg",
        )

        pil_frames: list[Any] = []
        ref_size: tuple[int, int] | None = None
        for slot in slots:
            if slot["path"] is None:
                pil_frames.append(None)
                continue
            with Image.open(io.BytesIO(self._cache.read(slot["path"]))) as im:
                rgb = im.convert("RGB")
                ref_size = rgb.size
                pil_frames.append(rgb)

        assert ref_size is not None
        zero_pil = Image.new("RGB", ref_size, (0, 0, 0))
        filled_pil = [im if im is not None else zero_pil for im in pil_frames]
        history_mask = [bool(s["history_valid"]) for s in slots]
        win_ts = [int(s["requested_sec"]) for s in slots]

        if self.clip_transform is not None:
            transformed = list(self.clip_transform(filled_pil))
            frames_out = [t_im if raw_im is not None else (t_im * 0.0) for t_im, raw_im in zip(transformed, pil_frames)]
        elif self.transform is not None:
            frames_out = [
                self.transform(im) if raw_im is not None else (self.transform(zero_pil) * 0.0)
                for im, raw_im in zip(filled_pil, pil_frames)
            ]
        else:
            frames_out = []
            for im, raw_im in zip(filled_pil, pil_frames):
                if raw_im is None:
                    arr = np.zeros((3, ref_size[1], ref_size[0]), dtype=np.float32)
                else:
                    arr = np.transpose(np.asarray(im, dtype=np.float32) / 255.0, (2, 0, 1))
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

        has_phase = bool(int(row["has_phase"]))
        has_tools = bool(int(row["has_tools"]))
        has_cvs = bool(int(row["has_cvs"]))
        has_triplets = bool(int(row["has_triplets"]))
        has_action = bool(int(row["has_action"]))
        tool_arr = _parse_tool_vec(str(row["tool_vec"]))
        triplet_arr = _parse_triplet_vec(str(row["triplet_ids"]), int(has_triplets))

        if self.return_torch:
            import torch

            return {
                "image": image_out,
                "history_mask": torch.tensor(history_mask, dtype=torch.bool),
                "window_timestamps_sec": torch.tensor(win_ts, dtype=torch.long),
                "phase_id": torch.tensor(int(row["phase_id"]), dtype=torch.long),
                "has_phase": torch.tensor(has_phase, dtype=torch.bool),
                "tool_vec": torch.from_numpy(tool_arr),
                "has_tools": torch.tensor(has_tools, dtype=torch.bool),
                "two_structures": torch.tensor(int(row["two_structures"]), dtype=torch.long),
                "has_cvs": torch.tensor(has_cvs, dtype=torch.bool),
                "triplet_vec": torch.from_numpy(triplet_arr),
                "has_triplets": torch.tensor(has_triplets, dtype=torch.bool),
                "action_id": torch.tensor(int(row["action_id"]), dtype=torch.long),
                "has_action": torch.tensor(has_action, dtype=torch.bool),
                "surgery_hold": torch.tensor(bool(int(row["surgery_hold"])), dtype=torch.bool),
                "is_black_frame": torch.tensor(bool(int(row["is_black_frame"])), dtype=torch.bool),
                "identity_verified": torch.tensor(bool(int(row["identity_verified"])), dtype=torch.bool),
                "video_id": video_id,
                "timestamp_sec": t_sec,
                "domain": str(row["domain"]),
                "split": str(row["split"]),
            }

        return {
            "image": image_out,
            "history_mask": np.array(history_mask, dtype=bool),
            "window_timestamps_sec": np.array(win_ts, dtype=np.int64),
            "phase_id": int(row["phase_id"]),
            "has_phase": has_phase,
            "tool_vec": tool_arr,
            "has_tools": has_tools,
            "two_structures": int(row["two_structures"]),
            "has_cvs": has_cvs,
            "triplet_vec": triplet_arr,
            "has_triplets": has_triplets,
            "action_id": int(row["action_id"]),
            "has_action": has_action,
            "surgery_hold": bool(int(row["surgery_hold"])),
            "is_black_frame": bool(int(row["is_black_frame"])),
            "identity_verified": bool(int(row["identity_verified"])),
            "video_id": video_id,
            "timestamp_sec": t_sec,
            "domain": str(row["domain"]),
            "split": str(row["split"]),
        }
