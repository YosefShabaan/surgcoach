# SurgCoach Data Contract — Release v1.0 (V1: Two Structures)

## Scope
- Datasets included: `Cholec80` + `Cholec80-CVS` (Two Structures criterion `0 / 1 / 2`).
- Excluded from V1 (deferred to V2): `CholecT50`, `Cross-CholeAct`.

## Manifest Schema (`manifest_two_structures_v1.csv`)
| Column | Type | Values / Notes |
| --- | --- | --- |
| `video_id` | str | e.g. `video01` |
| `frame_idx` | int | 0-indexed frame at 25 FPS |
| `timestamp_sec` | int | Integer second (`frame_idx // 25`) |
| `split` | str | `train`, `val`, or `test` (disjoint by `video_id`) |
| `label` | int | `0`, `1`, or `2` (Two Structures score) |
| `source_type` | str | `explicit_cvs`, `explicit_zero`, `background_calot`, `background_other` |
| `img_relpath` | str | Relative path inside `cache_1fps_root` |

## PyTorch Usage for AI Engineers
```python
from torch.utils.data import DataLoader
from surgcoach.data.two_structures import TwoStructuresDataset

train_ds = TwoStructuresDataset(
    manifest_csv="manifests/v1.0/manifest_two_structures_v1.csv",
    cache_root="/content/drive/MyDrive/SurgCoach/cache_1fps_v1",
    split="train",
)
train_loader = DataLoader(train_ds, batch_size=32, shuffle=True, num_workers=4, pin_memory=True)
batch = next(iter(train_loader))
# batch["image"]: FloatTensor [B, 3, H, W], batch["label"]: LongTensor [B]
```
