# SurgCoach Data Contract — Release v3.0 (VQA + Teacher VLM + Case-Locked RAG)

## Scope & Split Integrity
- **Datasets included:**
  - `cholec80_vqa_cls` (`Cholec80-VQA/raw/Classification.zip`, `video01..video40`, `domain="cholec80"`)
  - `cholec80_vqa_sent` (`Cholec80-VQA/raw/Sentence.zip`, `video01..video40`, `domain="cholec80"`)
  - `ssg_vqa` (`SSG-VQA/raw/ssg-qa.zip`, 45 Cholec80 surgeries across 50 native folders including 5 `_clean`/`_old` pairs mapped to canonical `videoXX`, `domain="cholec80"`)
  - `surgvivqa_in` & `surgvivqa_out` (`SurgViVQA/raw/{in,out}_template.jsonl`, REAL-Colon-VQA, 6 colonoscopy procedures `002-001..002-006`, `domain="surgvivqa_colon"`, routed strictly to `split="ood_test"`)
- **Spatial Overlay Inventory (read-only metadata only):** `CholecInstanceSeg` (`41,933` JSON annotation metadata rows across `Cholec80`, `CholecT50`, and `Cholecseg8k`; no heavy image copying).
- **Split anchor:** Every `cholec80` record (`video01..video80`) matches frozen [`manifests/v1.0/splits_v1.json`](../manifests/v1.0/splits_v1.json) identically (`50 train / 14 val / 16 test`, zero leakage across V1, V2, and V3).

## Manifest Schema (`manifests/v3.0/manifest_vqa_v3.jsonl`)
One UTF-8 JSON object per line with exactly 11 non-empty fields:

| Field | Type | Values / Notes |
| --- | --- | --- |
| `sample_id` | str | Unique ID (`<dataset>:<source_key_or_line>:<index>`); disambiguates `SSG-VQA` `_clean`/`_old` and reused `SurgViVQA` IDs |
| `dataset` | str | `cholec80_vqa_cls`, `cholec80_vqa_sent`, `ssg_vqa`, `surgvivqa_in`, or `surgvivqa_out` |
| `video_id` | str | Canonical surgery ID (`video01..video80` or `002-001..002-006`) |
| `frame_idx` | int | 0-indexed frame at 25 FPS (`max(frame_numbers)` for `SurgViVQA` clips to preserve causality) |
| `timestamp_sec` | int | Integer second (`frame_idx // 25`) |
| `split` | str | `train`, `val`, `test`, or `ood_test` (strictly disjoint by `video_id`) |
| `domain` | str | `cholec80` or `surgvivqa_colon` |
| `img_relpath` | str | Relative image path under `cache_root` (`video01/000010.jpg` or `surgvivqa_colon/002-003/003834.jpg`) |
| `question` | str | Stripped, non-empty question string |
| `answer` | str | Stripped, non-empty answer string |
| `question_type` | str | Category (`phase_recognition`, `tool_count`, `tool_in_phase`, SSG op types, `spatial_localization`, `scene_graph_qa`, or native `SurgViVQA` type) |

## Hygiene & Exclusions
- **Empty Q/A dropped:** All lines with blank stripped questions, blank stripped answers, or malformed structure are dropped and logged under `summary_v3.json -> dropped_invalid_rows`.
- **`SSG-VQA` `_clean`/`_old` variants:** Both variants of `VID02`, `VID22`, `VID43`, `VID60`, and `VID74` map to the canonical `videoXX` ID so they always land in the exact same `splits_v1.json` partition, while `sample_id` preserves the native folder name for provenance.
- **`SurgViVQA` / REAL-Colon-VQA:** Kept strictly out of cholecystectomy `train/val/test` splits (`split="ood_test"`, `domain="surgvivqa_colon"`). Clip timestamp uses `max(frame_numbers)` so no future frames leak past the assigned index.

## Usage

### Map-Style VQA Dataset (Byte-Offset Indexed)
```python
from torch.utils.data import DataLoader
from surgcoach.data.vqa_v3 import SurgicalVQADataset, get_default_vqa_transforms

train_ds = SurgicalVQADataset(
    manifest_jsonl="/content/drive/MyDrive/SurgCoach/manifests/v3.0/manifest_vqa_v3.jsonl",
    cache_root="/content/cache_1fps_v1",
    split="train",
    datasets={"cholec80_vqa_cls", "ssg_vqa"},
    splits_v1_json="/content/drive/MyDrive/SurgCoach/manifests/v1.0/splits_v1.json",
    transform=get_default_vqa_transforms("train", image_size=256),  # NO RandomHorizontalFlip!
)
loader = DataLoader(train_ds, batch_size=32, shuffle=True, num_workers=4, pin_memory=True)
```

### Case-Locked, Strictly Causal RAG Chatbot Retrieval
```python
from surgcoach.data.vqa_v3 import CaseLockedRAGIndex

# Load only the active surgery for minimal memory footprint during 1x causal replay
rag = CaseLockedRAGIndex.from_jsonl(
    "/content/drive/MyDrive/SurgCoach/manifests/v3.0/manifest_vqa_v3.jsonl",
    video_id="video01",
)
hits = rag.retrieve(
    target_video="video01",
    playback_cutoff=120,  # Hard guarantee: timestamp_sec <= 120 and video_id == "video01"
    query="which tools are visible near the gallbladder?",
    top_k=5,
)
```
Term weights (IDF) are computed exclusively inside the `timestamp_sec <= playback_cutoff` slice of `target_video`, enforcing zero future leakage and zero cross-surgery leakage even in retrieval ranking.

## Build Script
```bash
python scripts/build_v3_release.py \
  --raw-root /content/drive/MyDrive/cholec \
  --splits-v1 manifests/v1.0/splits_v1.json \
  --out-dir /content/drive/MyDrive/SurgCoach/manifests/v3.0
```
