# SurgCoach Data Contract — Release v2.1-rc1 (Multi-task Student AI)

> **Status:** Candidate release (`v2.1-rc1`). Frozen `manifests/v1.0/` and `manifests/v2.0/` remain
> completely untouched. `joint_training_status` is `BLOCKED_PENDING_ALIGNMENT_AND_CVS_REVIEW`.

## Scope & Split Integrity
- **Tasks:** Phase (7), Tools (7 binary), CVS Two Structures (`0/1/2` from V1.1-rc1), Triplets (100 binary), and Cross-CholeAct Actions (7 canonical classes).
- **Split anchor:** Every `cholec80` surgery (`video01..video80`) matches frozen [`manifests/v1.0/splits_v1.json`](../manifests/v1.0/splits_v1.json) (`50 train / 14 val / 16 test`).
- **Extra domains:**
  - `cholect50_extra` (`VID92`, `VID96`, `VID103`, `VID110`, `VID111`): `split="train"`, tagged `identity_verified=0, joint_training_eligible=0`.
  - `cholecane_tw` (30 Taiwan surgeries): `split="ood_test"`, `joint_training_eligible=0`.

## Key V2.1-rc1 Repairs Over v2.0
1. **Mandatory V1.1-rc1 & black-key inputs:** `--v1-1-dir` and `--t50-black-keys` are required; missing or empty inputs raise explicitly. Output writes go through `io_safety.ensure_safe_output_dir` and `write_verified_text`.
2. **CVS provenance separated from loss target:** Preserves `cvs_observed_grade`, `has_cvs_observation`, and `cvs_grade_origin` separately from loss-facing `has_cvs` and `two_structures`. All excluded-overlap seconds (including all 601 historical V1.0 train background overlap keys) are verified `has_cvs=0, two_structures=-1`. Rows with no V1.1 CVS row use the explicit sentinel `cvs_grade_origin="no_cvs_row"` (never `"none"`, which the null-token guard treats as missing).
3. **Full surgery-hold masking:** `video15` and `video37` (`3,292` rows) are marked `surgery_hold=1` with all 5 loss-facing task masks set to `0`.
4. **VID56 quarantine ledger:** Emits `vid56_quarantine_v2_1.csv` preserving all 1,837 `VID56` source keys (never merged into `video56`).
5. **Observed black-frame triplet preservation:** On the 68 observed black shared CholecT50 frames, `recorded_triplet_ids` preserves the raw triplet IDs while `is_black_frame=1, has_triplets=0, triplet_ids="-1"`.
6. **Cross-CholeAct key-based history & gaps:** Computes `action_hist3_complete`, `action_hist3_reason`, and `action_hist16_complete` from listed keys (`72,512` complete, `160` before first listed, `14` after internal gaps across `72,686` listed Cholec80 endpoints). All 81 unlisted internal gap seconds remain unlabelled (`is_action_gap=1, has_action=0`).
7. **Alignment governance (`src/surgcoach/data/alignment_policy.py`):** Requires triple-train agreement (`v1_split == c80_reference == source_reference == "train"`), excludes the 12 historical RGB-probed case IDs from unbiased calibration selection (no offsets stored), enforces frame-exact causal subsecond availability (`+2` frames = `+80 ms` masked until arrival), rejects ties/contradictions, and applies no global shift.
8. **Dataset safety (`src/surgcoach/data/multitask_v2.py`):** Defaults to `allow_unverified_identities=False`, `exclude_surgery_holds=True`, `exclude_black_frames=True`; uses `resolve_causal_window_slots` (no endpoint substitution, `FileNotFoundError` on missing endpoint); adds `check_domain_cache_availability` (per-domain check) and `compute_masked_task_denominators`.

## Rebuild Command
```bash
PYTHONPATH=.:src python3 scripts/build_v2_release.py \
  --raw-root /content/drive/MyDrive/cholec \
  --v1-1-dir /content/drive/MyDrive/SurgCoach/manifests/v1.1-rc1 \
  --splits-v1 /content/drive/MyDrive/SurgCoach/manifests/v1.0/splits_v1.json \
  --v1-0-manifest /content/drive/MyDrive/SurgCoach/manifests/v1.0/manifest_two_structures_v1.csv \
  --t50-targets /content/drive/MyDrive/SurgCoach/reports/t50_full_targets_9209503c8f80/frame_targets.csv.gz \
  --t50-black-keys /content/drive/MyDrive/SurgCoach/reports/t50_black_keys_0f87997a5257/black_keys.csv \
  --out-dir /content/drive/MyDrive/SurgCoach/manifests/v2.1-rc1
```

## Single-task views (use these for training each task)

The manifest names one Cholec80 image per row. Triplets were labelled on the CholecT50 images, and
the frame offset between those and Cholec80 has no accepted decision (OD-02). Joint training is
therefore blocked (`joint_training_eligible=0`). `MultiTaskSurgicalDataset` returns `has_triplets=0`
on Cholec80 frames unless `allow_uncalibrated_timing=True` is passed. Actions were labelled on the
Cholec80 videos, so they stay open.

`scripts/build_task_views.py` writes one file per task. Each label points to the media it was made on:

| View | Media | Window |
| :---- | :---- | :---- |
| `phase`, `tools`, `action`, `cvs` | 1 FPS Cholec80 cache | past seconds up to the label |
| `triplets` | CholecT50 image of the same key: the PNG, or the small JPEG cache | past keys up to the label, blank images masked |

Files hold train and validation rows. Test and CholeCANE rows are only counted. The five CholecT50
recordings outside Cholec80 need an owner decision (`--extra-recordings`). `cvs` stays empty until
an accepted V1.1 folder is given as `--v1-1-dir` of `build_v2_release.py`.
Counts by split and class: `manifests/v2.1-rc1/views_summary.json`.

**Checks when a view is built and when it is read**

- The media path must be the one path that the recording and second allow. A file of another recording, second or
  split, a held recording or `VID56` is refused.
- The view must match its own digest field in `views_summary.json`, and the task check compares that with the
  committed copy. Row counts must match too.
- CVS rows must be exactly the accepted seconds and grades. The accepted candidate file and the acceptance travel
  with the manifest and the view. A `true` in the summary is not enough.
- Each cached image is compared with the digest made at extraction.

```bash
PYTHONPATH=.:src python3 scripts/build_v2_release.py --raw-root <raw> --v1-1-dir <v1.1 dir> --splits-v1 <splits_v1.json> \
  --t50-targets <t50_frame_targets.csv.gz> --t50-black-keys <t50_black_keys.csv> --v1-0-manifest <v1.0 manifest> --out-dir <v2.1 dir>
PYTHONPATH=.:src python3 scripts/build_task_views.py --v2-1-dir <v2.1 dir> --t50-targets <t50_frame_targets.csv.gz> \
  --action-lists <raw>/Cross-CholeAct/metadata/cross_CholeAct --out-dir <views dir>
# Small CholecT50 cache: the source ZIP is 63 GB of PNG. No test recording is read.
PYTHONPATH=.:src python3 scripts/build_t50_cache.py --t50-zip <CholecT50.zip> --out-dir <folder for VID*.tar>
PYTHONPATH=.:src python3 scripts/run_real_task_check.py --views-dir <views dir> --out-dir <private dir> \
  --cache-tars <folder of video*.tar> --cache-root <local folder> --t50-tars <folder of VID*.tar> --t50-media <local folder>
# Every row against the original annotation files, every image decoded. PASS needs all options.
PYTHONPATH=.:src python3 scripts/audit_release.py --help
```

`run_real_task_check.py` checks every row and file, but its loader reads a sample (`--batches`). `audit_release.py`
covers every labelled image. Both say what they skipped.

## Use a finished release

```bash
PYTHONPATH=.:src python3 scripts/release_package.py stage --root <private release folder> --local <fast local folder> \
  --tasks phase tools action triplets
```

This copies only what the tasks need, compares every file with `release_manifest.json` and unpacks the images.

```py
from surgcoach.data.task_views import TaskViewDataset
train = TaskViewDataset("<views dir>/view_phase.csv", "<unpacked cache>", "train", window=8)
# sample: image [T,3,H,W], history_mask [T], target, window_timestamps_sec [T], past_only_until_sec
```
