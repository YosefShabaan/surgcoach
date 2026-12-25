# SurgCoach Data Contract — Release v1.1-rc1 (V1: Two Structures)

> **Status:** Candidate release (`v1.1-rc1`). Frozen `manifests/v1.0/` remains untouched and immutable.
> Default training and evaluation status is `BLOCKED_PENDING_BOUNDARY_AND_VISIBILITY_REVIEW` until
> an acceptance record activates the weak-label candidate. ID-only approval files are refused (R11).

## Scope

- Datasets included: `Cholec80` + `Cholec80-CVS` (Two Structures criterion `0 / 1 / 2`).
- Excluded from V1 (deferred to V2): `CholecT50`, `Cross-CholeAct`.
- Frozen surgery splits: `manifests/v1.0/splits_v1.json` (`train=50`, `val=14`, `test=16`),
  verified against SHA-256 `a28ef4212881240a9c1bad0a66b92ebb83e1498adfa9b6517405440287ea2764`.
- Raw root (`MyDrive/cholec`) and frozen release directories (`v1.0`, `v2.0`, `v3.0`) are strictly
  read-only; `scripts/build_v1_release.py` rejects writes inside them and refuses to overwrite
  differing files.

## Key Repairs Over v1.0

1. **Pre-filter background exclusion map:** Built across all clock-valid source rows (including
   `excluded_overlap`, `all_zero_skipped`, and `surgery_hold`) before any row filtering, preventing
   contested or skipped intervals from leaking into `background_calot`.
2. **Restricted background sampling:** Disabled for held surgeries (`video15`, `video37`) and any
   recording with an unlocatable clock issue (`video01`, `video03`, `video06`, `video48`, `video70`).
3. **No silent reversal swapping:** Reversed intervals (`end_sec < start_sec`) are held as
   `invalid_clock`, never auto-swapped.
4. **Explicit provenance and eligibility separation:** Observed workbook grades (`observed_grade`)
   are separated from loss-facing `label` (`-1` when `target_valid == 0`), `training_eligible`, and
   `evaluation_eligible`. Provisional background rows (`background_calot`) and `all_zero_skipped`
   rows are never eligible in the default loss.
5. **Strict OOXML workbook reader:** `read_cvs_xlsx(..., backend="auto|pandas|stdlib")` requires
   `xl/workbook.xml` and `xl/worksheets/sheet1.xml`, never swallowing workbook corruption errors.
6. **Verified 1 FPS tar cache:** `extract_1fps_cache_v1.py` writes atomically with
   `_cache_meta.json`, validates existing archives before skipping, and unpacks via
   `surgcoach.data.cache_audit.safe_unpack_tar` (rejects path traversal/symlinks and writes
   `_unpack_ok.json`).
7. **Strict causal windows (no endpoint substitution):** `resolve_causal_window_slots` enforces
   `endpoint_sec <= playback_cutoff_sec`, raises `FileNotFoundError` if the current endpoint is
   missing, and never places the current/future frame into missing earlier slots.

## Candidate Artifacts (`manifests/v1.1-rc1/`)

- `manifest_two_structures_v1.csv` — 1 FPS manifest with provenance and eligibility flags.
- `segment_ledger_v1_1.csv` — Full 572-row workbook audit ledger.
- `surgery_decisions_v1_1.csv` — All 80 Cholec80 surgeries with hold/restriction status.
- `contested_seconds_v1_1.csv` — Unadjudicated overlapping seconds (unheld surgeries) preserving all
  competing segment IDs, Excel rows, grades, and total scores.
- `reconciliation_v1_0_vs_v1_1.json` — Exact reconciliation against `manifests/v1.0/`.
- `summary.json` — Deterministic summary with counts, status, and SHA-256 digests.

## Manifest Schema (`manifest_two_structures_v1.csv`)

| Column | Type | Values / Notes |
| :---- | :---- | :---- |
| `video_id` | str | e.g. `video01` |
| `frame_idx` | int | 0-indexed frame at 25 FPS (`timestamp_sec * 25`) |
| `timestamp_sec` | int | Integer second |
| `split` | str | `train` (50), `val` (14), or `test` (16) — locked to `splits_v1.json` |
| `label` | int | Loss-facing target: `0/1/2` when `target_valid == 1`, else `-1` |
| `observed_grade` | int | Raw workbook grade (`0/1/2`), or `-1` for `background_calot` |
| `source_type` | str | `explicit_cvs`, `explicit_zero`, `all_zero_skipped`, `surgery_hold`, `background_calot` |
| `grade_origin` | str | Origin tag matching `source_type` |
| `segment_id` | str | e.g. `CVS_SEG_0002` or `BG_video01_000010` |
| `segment_start_sec` | int | Segment inclusive start second |
| `segment_end_sec` | int | Segment inclusive end second |
| `review_state` | str | `PENDING_BOUNDARY_AND_VISIBILITY_REVIEW`, `SOURCE_WEAK_POLICY_ACCEPTED`, `HOLD_SURGERY`, `REVIEW_SKIPPED_ZERO`, `PROVISIONAL_BACKGROUND` |
| `visibility_assessability` | str | `unknown` until reviewed |
| `exclusion_reason` | str | Empty string only when approved without restriction |
| `target_valid` | int | `0` or `1` |
| `training_eligible` | int | `0` or `1` (`0` for held surgeries and `val`/`test`) |
| `evaluation_eligible` | int | `0` or `1` (`0` for held surgeries and `train`) |
| `img_relpath` | str | Relative path inside unpacked `cache_1fps_v1/` (e.g. `video01/000010.jpg`) |

## Weak-label candidate

`scripts/build_v1_weak_candidate.py` applies policy `two-structures-source-weak/1`
(`src/surgcoach/data/weak_labels.py`) to a V1.1 build:

- Each second inherits the published grade of its segment. This is a weak label, not a frame-level truth.
- A segment stops before the first ClippingCutting frame. Shorter than 3 seconds goes to review.
- Overlapping segments and other segments of a recording with a clock error go to `review_worklist.csv`.
- Background, all-zero, held, invalid and test segments are never used.

The output is inactive. To activate it, the project lead writes an acceptance record with exactly
these fields and passes it with `--acceptance`:

```json
{"policy_id": "two-structures-source-weak/1", "policy_sha256": "<from weak_summary.json>",
 "candidate_sha256": "<from weak_summary.json>", "uses": ["training", "validation"],
 "accepted_by": "<name>", "accepted_on": "<YYYY-MM-DD>"}
```

The code checks that the record names this policy and this file. It cannot prove who wrote it.

**After S53, in this order**

1. Run `scripts/activate_two_structures.py` without `--acceptance`. It checks the inputs and prints the record to fill in.
2. Yosef fills in his name, the date and the uses. Run it again with `--acceptance` and a new folder.
3. Copy its `tables` folder to the private release, and commit its `views_summary.json` as `manifests/<new version>/views_summary.json`.
4. In `model_data.py` raise `VERSION` and add `"cvs"` to `TASKS`. In `build_model_data.py` point `SUMMARY` and `SOURCE["tables"]` to the new tables. Build, review and commit the new file list. The delivered package 1.0 stays as it is.

**Eligibility chain** · No single flag activates a label. `verify_activation` derives the candidate again from
the ledger and compares it with the acceptance, the recorded digests and every active row: segment, grade,
split, use, review state, exclusion reason and hold. `TwoStructuresDataset` and the V2.1 builder both call it.
A manifest without eligibility columns is refused, and so is one with a repeated column name. Without another
split file, the frozen split applies. Each cached image is compared with its digest when it is read.

## Review package

`scripts/build_review_package.py` makes a private folder per split for the segments on `review_worklist.csv`
(88 training, 8 validation). It shows full-size frames and context, hides the published grade and the recording
name, and saves the answers as CSV. The key goes to a separate folder. Answers change nothing until the project
lead records how they are used.

## Rebuild and use

```bash
PYTHONPATH=.:src python3 scripts/build_v1_release.py --raw-root <raw> --splits-v1 <splits_v1.json> \
  --v1-0-manifest <v1.0 manifest> --out-dir <v1.1 dir> --seed 42
PYTHONPATH=.:src python3 scripts/build_v1_weak_candidate.py --v1-1-dir <v1.1 dir> \
  --splits-v1 <splits_v1.json> --out-dir <weak dir>
# Real recordings: one smoke recording first, then all. Resumable.
PYTHONPATH=.:src python3 scripts/run_real_data_check.py --raw-root <raw> --v1-1-dir <v1.1 dir> \
  --weak-dir <weak dir> --splits-v1 <splits_v1.json> --out-dir <private dir> --work-dir <fast local dir> --stage smoke
```

`--workers 0` reads in one process. `--timeout` limits the wait for one batch.
`scripts/audits/check_cache_resolution.py` compares the cache with the source videos on several training recordings.

`notebooks/colab_build_v1_release.ipynb` runs the same steps in Colab.

```py
from surgcoach.data.two_structures import ConsistentClipTransform, TwoStructuresDataset

# Raises RuntimeError until an accepted candidate folder is used.
# split="test" raises PermissionError unless unseal_test=True is passed for the final evaluation.
train_ds = TwoStructuresDataset(
    manifest_csv="<active dir>/manifest_two_structures_v1.csv", cache_root="<work dir>/cache_1fps_v1",
    split="train", clip_transform=ConsistentClipTransform("train", image_size=256), include_background=False,
    window_sec=8, splits_v1_json="<splits_v1.json>",
)
```
