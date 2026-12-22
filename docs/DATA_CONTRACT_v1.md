# SurgCoach Data Contract — Release v1.0 (V1: Two Structures)

## Scope

- Datasets included: `Cholec80` + `Cholec80-CVS` (Two Structures criterion `0 / 1 / 2`).
- Excluded from V1 (deferred to V2): `CholecT50`, `Cross-CholeAct`.

## Manifest Schema (`manifests/v1.0/manifest_two_structures_v1.csv`)

| Column | Type | Values / Notes |
| :---- | :---- | :---- |
| `video_id` | str | e.g. `video01` |
| `frame_idx` | int | 0-indexed frame at 25 FPS |
| `timestamp_sec` | int | Integer second (`frame_idx // 25`) |
| `split` | str | `train` (50), `val` (14), or `test` (16) — strictly disjoint by `video_id` |
| `label` | int | `0`, `1`, or `2` (Two Structures score) |
| `source_type` | str | `explicit_cvs`, `explicit_zero`, `background_calot` |
| `img_relpath` | str | Relative path inside unpacked `cache_1fps_v1/` (e.g. `video01/000010.jpg`) |

## Fast Colab Usage for AI Engineers

```py
import sys
from pathlib import Path
from torch.utils.data import DataLoader

sys.path.insert(0, "/content/drive/MyDrive/SurgCoach/src")
sys.path.insert(0, "/content/drive/MyDrive/SurgCoach/scripts")

from extract_1fps_cache_v1 import unpack_tars_to_local
from two_structures import TwoStructuresDataset, get_default_transforms

# 1. Unpack 80 video*.tar files from Drive to fast local Colab SSD (~1-2 min once per session)
unpack_tars_to_local(
    tar_dir=Path("/content/drive/MyDrive/SurgCoach/cache_1fps_v1_tars"),
    local_cache_root=Path("/content/cache_1fps_v1"),
)

# 2. Single-frame baseline (window_sec=1) OR Causal Temporal (window_sec=8: past-only [t-7..t])
train_ds = TwoStructuresDataset(
    manifest_csv="/content/drive/MyDrive/SurgCoach/manifests/v1.0/manifest_two_structures_v1.csv",
    cache_root="/content/cache_1fps_v1",
    split="train",
    transform=get_default_transforms("train", image_size=256),  # NO horizontal flip!
    include_background=True,
    window_sec=1,
)
val_cvs_ds = TwoStructuresDataset(
    manifest_csv="/content/drive/MyDrive/SurgCoach/manifests/v1.0/manifest_two_structures_v1.csv",
    cache_root="/content/cache_1fps_v1",
    split="val",
    transform=get_default_transforms("val", image_size=256),
    include_background=False,  # pure CVS segments for Macro-F1 / QWK
    window_sec=1,
)

class_weights = train_ds.get_class_weights()  # pass to CrossEntropyLoss / CORAL
train_loader = DataLoader(train_ds, batch_size=32, shuffle=True, num_workers=4, pin_memory=True)
```

