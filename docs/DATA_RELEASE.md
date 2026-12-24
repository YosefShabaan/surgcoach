# Data release for the model team

25 December 2026 · Release `surgcoach-data/2026-12-25` · [Quality](DATA_QUALITY.md) · [Decisions needed](DATA_DECISIONS_NEEDED.md) · [S51](S51_EVIDENCE.md)

**Start here.** Open `notebooks/use_data_release.ipynb` in Colab. It copies the finished data, checks every file and opens a loader for each task. The files are private. Ask SW1 for the folder. Nothing here starts training or accepts a label.

`release_manifest.json` SHA-256: `284b898923851f66cbcacde4508bfa773e73e2c5c8c6f790b333733e88289203`

## Can we train?

| Task | Data | Verdict | Condition |
| --- | --- | --- | --- |
| V2.1 phase | TRAINING READY | **GO** | K02 run card |
| V2.1 tools | TRAINING READY | **GO** | K02 run card |
| V2.1 action, on Cholec80 images | TRAINING READY | **GO** | K02 run card |
| V2.1 triplets, on CholecT50 images | TRAINING READY | **CONDITIONAL GO** | Report rare classes apart. 73 and 91 cannot be learned |
| V1.1 Two Structures | Built, checked, inactive | **NO-GO until S53** | Yosef accepts the weak-label policy |
| V2.1 CVS | Empty on purpose | **NO-GO until S53** | Same acceptance |
| Joint training | Not opened | **NO-GO until OD-02** | Yosef decides the scope |

"GO" is about the data. The start of any training is the owner's decision.

### State of each check

| State | Phase | Tools | Action | Triplets | Two Structures |
| --- | --- | --- | --- | --- | --- |
| CODE VERIFIED | yes | yes | yes | yes | yes |
| REAL LABELS VERIFIED | yes, every row | yes, every row | yes, every row | yes, every row | yes, against the published workbook |
| REAL MEDIA VERIFIED | yes, every image | yes, every image | yes, every image | yes, every image | yes, every image |
| IDENTITY VERIFIED | yes | yes | yes | yes | yes |
| ELIGIBILITY VERIFIED | yes | yes | yes | yes | Gate checked. Zero active rows |
| QUALITY AUDITED | yes | yes | yes | yes | yes |
| END-TO-END VERIFIED | yes | yes | yes | yes | On the inactive candidate |
| RELEASE REPRODUCIBLE | yes | yes | yes | yes | yes |
| TRAINING READY | yes | yes | yes | yes | no |
| EXTERNALLY BLOCKED | K02 | K02 | K02 | K02 | S53 |

"Verified" means by scripts and an AI agent. The independent human repeat (S51) is **NOT RUN**.

## What was covered

| Check | Coverage | Result |
| --- | --- | --- |
| Labels against the original annotation files | Every training and validation row: phase 145,229, tools 145,167, action 55,534, triplets 65,688 | No difference |
| Labels in the originals that were left out | 58 triplet seconds with a black image. Nothing else | Intended |
| Rows checked for recording, second, split, hold and path | V1.1 81,659, V2.1 252,389, CholecT50 keys 100,863 | No problem |
| Images opened and compared with their digest | Every image a view names: 145,229 Cholec80 and 65,688 CholecT50 | None corrupt, wrong size or changed |
| Archives compared with their images | 100 of 100: 64 Cholec80 and 36 CholecT50, without test | Pass |
| Batches through the loader | **Sample**: 3,200 windows for each task and split | Pass |
| Picture against the source video | **Sample**: 11 training recordings, 528 seconds | All equal |
| Two Structures candidate | 8,560 rows, none active. Every image present | Gate holds |
| Test data | Rows counted and digests checked. No test label was compared and no test image was opened in this audit | Closed. Earlier openings are [logged](EXPOSURE_LOG.md) |

The two samples are samples. They do not prove the unread windows or the other 69 videos.

## Data cards

All tasks use the frozen split of 50, 14 and 16 operations. Two training operations are on hold, so 48 are used. A sample is a window of 8 images, one per second, that ends at the labelled second. No future image is used. **Test stays closed**: the views hold no test row, and `stage` does not copy a test or held recording. The build folders `v1.1-rc1` and `v2.1-rc1` do hold test rows, so they are for the data team only.

| | Phase | Tools | Action | Triplets | Two Structures candidate |
| --- | --- | --- | --- | --- | --- |
| Label | One of 7 | 7 yes or no | One of 7 | 100 yes or no | Grade 0, 1 or 2 |
| Made by | Cholec80 | Cholec80 | Cross-CholeAct | CholecT50 | Cholec80-CVS, grade of the segment |
| Images | Cholec80 cache | Cholec80 cache | Cholec80 cache | CholecT50 cache | Cholec80 cache |
| Training samples, operations | 115,189, 48 | 115,141, 48 | 44,648, 48 | 51,813, 28 | 6,879, 40 |
| Validation samples, operations | 30,040, 14 | 30,026, 14 | 10,886, 14 | 13,875, 8 | 1,681, 10 |
| Validation score to beat, constant answer | 36% | 32% exact set | 61% | 11% exact set | 65% |
| Validation score to beat, elapsed time only | 61% | 33% exact set | 61% | 13% exact set | |
| Main weakness | Long runs of one label | 12% of seconds have no tool | 62% is dissection | 36 rare classes | Weak labels. Validation grade 0 is 2 operations |
| Good for | Workflow baseline | Tool presence | Step in progress | Instrument, verb, target | Agreement with published grades |
| Not for | | Counting tools of one kind | Skill or quality of the action | Claims on rare classes | Any clinical claim |

**Images** · 1 per second at 256×256, JPEG. The true picture is wide, so shapes are squeezed. [What that costs](DATA_QUALITY.md#cache-against-the-source).

**Licence** · Cholec80, CholecT50 and the labels made from them are for non-commercial research. Keep the files inside the team.

## Files

| Folder in the private release | Files | Size | For |
| --- | ---: | ---: | --- |
| `v2.1-views-r2`, one table per task | 6 | 35 MB | Model team |
| `cache_1fps_v1_tars`, Cholec80 images | 80, of which `stage` copies 62 | 4.2 GB | Model team, through `stage` |
| `cache_t50_256_tars`, CholecT50 images | 36, none of test | 1.5 GB | Model team |
| `v1.1-rc1` and `v1.1-weak`, Two Structures | 10 | 16 MB | Data team. Holds test rows |
| `v2.1-rc1`, wide table | 4 | 35 MB | Data team. Holds test rows |

`release_manifest.json` gives the SHA-256 of every file. Older folders on the Drive (`v2.1-views`, `real_task_report.json` and similar) are history. Do not train from them and do not delete them.

## Storage and time

| Item | Measured on a free Colab machine, two CPU cores |
| --- | --- |
| Copy, check and unpack all four tasks | Under 3 minutes |
| Local disk for all four tasks | 9.3 GB, archives and images together |
| Memory | Under 3 GB with two loader processes |
| Reading speed, windows of 8 images | About 28 samples per second |
| One pass over every phase sample | About 70 minutes at that speed |

Two CPU cores will be slower than most GPUs. Use more loader processes, or take every fourth second in training: phase labels change only 280 times in 48 operations, so little is lost.

Use a local disk. Reading thousands of small files from a mounted Drive is slow and can stop the Drive process.

## Commands

```sh
export PYTHONPATH=.:src
# Copy, check and unpack. Safe to repeat.
python scripts/release_package.py stage --root <private folder> --local <local folder> --sha256 <digest above> --tasks phase tools action triplets
# Check every row and some batches of real images.
python scripts/run_real_task_check.py --views-dir <local>/v2.1-views-r2 --cache-root <local>/images/cholec80 --cache-tars <local>/cache_1fps_v1_tars \
  --t50-media <local>/images/t50 --t50-tars <local>/cache_t50_256_tars --out-dir <new empty folder>
```

```py
from torch.utils.data import DataLoader
from surgcoach.data.task_views import TaskViewDataset

train = TaskViewDataset("<local>/v2.1-views-r2/view_tools.csv", "<local>/images/cholec80", "train", window=8)
batch = next(iter(DataLoader(train, batch_size=16, shuffle=True, num_workers=2)))
# image [16,8,3,256,256] from 0 to 1 · history_mask [16,8] · target [16,7]
```

For triplets use `view_triplets.csv` with `<local>/images/t50`. For Two Structures, after acceptance, see the [V1 contract](DATA_CONTRACT_v1.md#rebuild-and-use).

**Rebuild from the raw files** · `notebooks/colab_build_v1_release.ipynb`, then `notebooks/colab_v2_task_check.ipynb`. The Cholec80 images take about six hours on a free machine and continue after a stop.

## Rules for the first runs

1. One task per model first. Use the same split and window for all.
2. Normalise from training images only.
3. Mask by `history_mask`. A missing past image is zero with a mask of 0. For triplets, so is a blank one. The six black Cholec80 training images keep a mask of 1.
4. Choose settings on validation. Do not open test.
5. Report the mean over operations beside the mean over seconds, and each class on its own.
6. Compare with the two simple scores above. They were learned on training and measured on validation, over seconds. "Elapsed time" uses five-minute steps. A model near them has learned little from the picture.
7. Change sampling only in training, and as a separate run.

## Before and after this work

| Item | Before | Now |
| --- | --- | --- |
| Label rows of every release file | | Byte for byte the same. No label was changed |
| Media of another recording under a label | Accepted | Refused when a view is built and when it is read |
| Two Structures row with edited flags or the old V1.0 file | Could be read | Refused. The acceptance is derived again from the ledger |
| View digest | One of several places | One exact field, checked on every read |
| Loader without a split file | Trusted the file | Uses the frozen split |
| Timing script | Read any recording | Training only. The two held-out openings are [logged](EXPOSURE_LOG.md) |
| Same picture as the source | 1 recording | 11 recordings |
| Test images in the copy for the model team | Copied with the rest | Left out |
| Triplet images | 63 GB archive, about 1 sample per second | 1.5 GB cache, about 28 samples per second |
| Image quality | Black images only | Ten measures for every training and validation image |
| Labels against the original files | By count and digest | Every training and validation row |

## Known limits

- The other 69 Cholec80 recordings were not compared picture by picture with the source.
- Labels are taken as published. Their clinical correctness was not judged.
- Haze and "overexposed" flags describe the look of an image. They are not defect labels.
- The same AI agent wrote the tools, built the files and checked them. A separate AI review confirmed 18 defects in the code, and a second one found errors in these pages and in the copy step. The confirmed ones were fixed. No person has repeated the work yet.
