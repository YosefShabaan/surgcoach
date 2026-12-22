# SurgCoach Data Contract — Release v2.0 (Multi-task Student AI)

## Scope & Split Integrity
- **Tasks:** Phase recognition (7), Tool presence (7 binary), CVS Two Structures (`0/1/2`), Surgical Triplets (100 binary), and Cross-CholeAct Actions (7 canonical classes).
- **Split anchor:** Every `cholec80` surgery (`video01..video80`) is strictly locked to frozen [`manifests/v1.0/splits_v1.json`](../manifests/v1.0/splits_v1.json) (`50 train / 14 val / 16 test`, zero cross-task leakage).
- **Extra domains:**
  - `cholect50_extra` (`VID92`, `VID96`, `VID103`, `VID110`, `VID111`): routed strictly to `split="train"`.
  - `cholecane_tw` (30 `CholeCANE_*` Taiwan surgeries from Cross-CholeAct): routed strictly to `split="ood_test"` for out-of-distribution evaluation.
- **No modifications to V1:** `manifests/v1.0/` and `src/surgcoach/data/two_structures.py` remain untouched.

## Manifest Schema (`manifests/v2.0/manifest_multitask_v2.csv`)
| Column | Type | Values / Sentinel When `has_* == 0` |
| --- | --- | --- |
| `video_id` | str | `video01..video80`, `VID92..VID111`, or `CholeCANE_01..CholeCANE_50` |
| `frame_idx` | int | 0-indexed frame at 25 FPS (`timestamp_sec * 25`) |
| `timestamp_sec` | int | Integer second at 1 FPS |
| `split` | str | `train`, `val`, `test`, or `ood_test` (strictly disjoint by `video_id`) |
| `domain` | str | `cholec80`, `cholect50_extra`, or `cholecane_tw` |
| `img_relpath` | str | Relative path under `cache_root` (`video01/000010.jpg`, `cholect50_extra/VID92/000010.jpg`, `cholecane_tw/CholeCANE_01/000477.jpg`) |
| `phase_id` | int | `0..6` (`-1` when `has_phase=0`) |
| `has_phase` | int | `0` or `1` |
| `tool_vec` | str | 7 binary values separated by `;`, e.g. `1;0;0;0;0;0;0` (`0;0;0;0;0;0;0` when `has_tools=0`) |
| `has_tools` | int | `0` or `1` |
| `two_structures` | int | `0`, `1`, or `2` (`-1` when `has_cvs=0`) |
| `has_cvs` | int | `0` or `1` |
| `triplet_ids` | str | Sorted unique triplet IDs `0..99` separated by `;`, e.g. `7;14` (`-1` when `has_triplets=0`) |
| `has_triplets` | int | `0` or `1` |
| `action_id` | int | Canonical `0..6` (`-1` when `has_action=0`) |
| `has_action` | int | `0` or `1` |

> Always mask each task loss by its corresponding boolean `has_*` tensor. Sentinels prevent `NaN`s in CSV loading and are never negative supervision targets.

## Label Vocabularies
- **Phases (`0..6`):** `Preparation`, `CalotTriangleDissection`, `ClippingCutting`, `GallbladderDissection`, `GallbladderPackaging`, `CleaningCoagulation`, `GallbladderRetraction`
- **Tools (`0..6`):** `Grasper`, `Bipolar`, `Hook`, `Scissors`, `Clipper`, `Irrigator`, `SpecimenBag`
- **CVS Two Structures:** `0`, `1`, `2` (copied verbatim from V1.0 `manifest_two_structures_v1.csv`)
- **Triplets:** `0..99` multi-label (`100`-dim binary vector)
- **Actions (`0..6`, contiguous remap from raw Cross-CholeAct IDs skipping `4`):**
  - `0`: `Dissecting` (raw `0`)
  - `1`: `Exposing` (raw `1`)
  - `2`: `Cutting` (raw `2`)
  - `3`: `Suctioning_Irrigating` (raw `3`)
  - `4`: `Coagulating` (raw `5`)
  - `5`: `Clipping_Unclipping` (raw `6`)
  - `6`: `Idle` (raw `7`)

## Exclusions & Data Hygiene
- **CholecT50 `VID56`:** Excluded completely (50-frame duration mismatch vs `video56`).
- **CholecT50 black RGB frames** (`t50_black_keys_0f87997a5257/black_keys.csv`):
  - Shared `cholec80` keys: triplet mask set to `has_triplets=0` (underlying Cholec80 phase/tool/CVS/action rows retained).
  - `cholect50_extra` keys: dropped completely (along with `UNASSIGNED` frames so every `cholect50_extra` row carries active triplet supervision).
- **CholecT50 `UNASSIGNED` frames:** Never converted to negative triplet targets (`has_triplets=0`).
- **Cross-CholeAct internal gaps:** The 81 unlisted `[start, stop)` seconds (`Clutching`: 41, `Gauze_wiping`: 40) are excluded from action supervision (`has_action=0`).
- **Cholec80 terminal seconds & phase trimming:** Known trailing off-by-one phase rows on `video15` and `video37` are trimmed identically to V1.0; the 80 terminal seconds without tool annotations have `has_tools=0`.

## PyTorch Usage
```python
from torch.utils.data import DataLoader
from surgcoach.data.multitask_v2 import MultiTaskSurgicalDataset, get_default_v2_transforms

# Single-frame (window_sec=1) OR strictly causal past-only window (window_sec=16: [t-15..t])
train_ds = MultiTaskSurgicalDataset(
    manifest_csv="/content/drive/MyDrive/SurgCoach/manifests/v2.0/manifest_multitask_v2.csv",
    cache_root="/content/cache_1fps_v2",
    split="train",
    transform=get_default_v2_transforms("train", image_size=256),  # NO RandomHorizontalFlip!
    window_sec=16,
    splits_v1_json="/content/drive/MyDrive/SurgCoach/manifests/v1.0/splits_v1.json",
)
ood_ds = MultiTaskSurgicalDataset(
    manifest_csv="/content/drive/MyDrive/SurgCoach/manifests/v2.0/manifest_multitask_v2.csv",
    cache_root="/content/cache_1fps_v2",
    split="ood_test",
    transform=get_default_v2_transforms("val", image_size=256),
    window_sec=1,
)

loader = DataLoader(train_ds, batch_size=8, shuffle=True, num_workers=4, pin_memory=True)
batch = next(iter(loader))
# batch["image"]: FloatTensor [B, 16, 3, 256, 256] (or [B, 3, 256, 256] for window_sec=1)
# Masks: batch["has_phase"], batch["has_tools"], batch["has_cvs"], batch["has_triplets"], batch["has_action"]
```

## Build Script
```bash
python scripts/build_v2_release.py \
  --raw-root /content/drive/MyDrive/cholec \
  --v1-dir /content/drive/MyDrive/SurgCoach/manifests/v1.0 \
  --t50-targets /content/drive/MyDrive/SurgCoach/reports/t50_full_targets_9209503c8f80/frame_targets.csv.gz \
  --t50-black-keys /content/drive/MyDrive/SurgCoach/reports/t50_black_keys_0f87997a5257/black_keys.csv \
  --out-dir /content/drive/MyDrive/SurgCoach/manifests/v2.0
```
Note: `--t50-targets` also accepts raw `CholecT50.zip` directly (reading `labels/VID*.json` without unpacking PNGs).
