# Data release for the model team

25 December 2026 · Package `surgcoach-model-data-1.0` · [Quality and usage rules](DATA_QUALITY.md) · [Decisions](DECISIONS.md)

**Start with the [README](../README.md#quick-start).** It has the install, copy and loading steps. This page has the verdict, the numbers and the limits.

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

"GO" and "TRAINING READY" are about the data. **No training is authorized yet.** That is the decision of the project lead.

### State of each check

| State | Phase | Tools | Action | Triplets | Two Structures |
| --- | --- | --- | --- | --- | --- |
| CODE VERIFIED | yes | yes | yes | yes | yes |
| REAL LABELS VERIFIED | yes, every row | yes, every row | yes, every row | yes, every row | yes, against the published workbook |
| REAL MEDIA VERIFIED | yes, every labelled image | yes, every labelled image | yes, every labelled image | yes, every labelled image | yes, every labelled image |
| IDENTITY VERIFIED | yes | yes | yes | yes | yes |
| ELIGIBILITY VERIFIED | yes | yes | yes | yes | Gate checked. Zero active rows |
| QUALITY AUDITED | yes | yes | yes | yes | yes |
| END-TO-END VERIFIED | yes | yes | yes | yes | On the inactive candidate |
| RELEASE REPRODUCIBLE | yes | yes | yes | yes | yes |
| TRAINING READY, data side | yes | yes | yes | yes | no |
| TRAINING AUTHORIZED | no | no | no | no | no |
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
| Picture against the source video | **Sample**: 528 seconds from 11 training recordings, 48 seconds each. Not all their images | All equal |
| Two Structures candidate | 8,560 rows, none active. Every image present | Gate holds |
| Test data | Rows counted and digests checked. No test label was compared and no test image was opened in this audit | Closed. Earlier openings are [logged](EXPOSURE_LOG.md) |

**Full checks**: labels, rows, digests, decoding and archives. **Sampled checks**: loader batches and the comparison with the source video. The samples do not prove the unread windows, the other seconds of those 11 videos or the other 69 videos.

## Data cards

All tasks use the frozen split of 50, 14 and 16 operations. Two training operations are on hold, so 48 are used. A sample is a window of 8 images, one per second, that ends at the labelled second. No future image is used. **Test stays closed**: the package holds no test, held or quarantined recording.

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

## What is in the package

| Folder | Files | Size | Content |
| --- | ---: | ---: | --- |
| `tables` | 5 | 35 MB | One table per task, and counts |
| `cholec80` | 62 | 3.3 GB | Images for phase, tools and action |
| `cholect50` | 36 | 1.5 GB | Images for triplets |
| `release_manifest.json`, `README.md` | 2 | small | File list, licence and rules |

That is 104 listed files and the list itself, **105 files** in all. The archives hold **217,722 images**. The tables name **210,917** of them as labelled images. The other 6,805 are CholecT50 images without a usable triplet label. A window can show them as past images, and blank ones are masked.

The program trusts the file list in `manifests/surgcoach-model-data-1.0/`, not the one beside the data. It refuses an extra or missing file, and a changed file of the tasks you choose. A genuine system file of macOS or Windows is ignored and never copied. Any other hidden file is refused. `--full` checks every byte of the package, accepts no extra file at all, and also reads the local files of tasks that you did not choose. It never deletes a file that it did not make. A new version gets a new folder name, so versions cannot mix.

The package was built from the audited private release `surgcoach-data/2026-12-25`, list `284b898923851f66cbcacde4508bfa773e73e2c5c8c6f790b333733e88289203`. That folder also holds test rows, so only the data team uses it.

## Storage and time

| Item | Measured on a free Colab machine, two CPU cores |
| --- | --- |
| Install in an empty environment | About 2 and a half minutes |
| Copy, check and unpack all four tasks | Under 4 minutes from a mounted Drive |
| Check again on a later run | Under 2 minutes |
| Local disk for all four tasks | 4.7 GB. Archives are not kept |
| Memory | Under 1 GB for one loader process |
| Reading speed, windows of 8 images, two loader processes | 43 to 51 samples per second |
| One pass over every phase sample | About 45 minutes at that speed |

These were measured on 25 December in a clean environment that had only this repository and the package. The same run read 480 samples or more of each task and split, and it confirmed that every defect of the last review is refused.

Two CPU cores will be slower than most GPUs. Use more loader processes, or take every fourth second in training: phase labels change only 280 times in 48 operations, so little is lost.

Use a local disk. Reading thousands of small files from a mounted Drive is slow and can stop the Drive process.

## Rules for the first runs

The [usage rules](DATA_QUALITY.md#usage-rules) give the reason and the code for each.

1. One task per model first. Use the same window for all.
2. Normalise with the training statistics in `configs/normalization.json`.
3. Ignore masked slots.
4. Choose settings on validation.
5. Report the mean over recordings beside the mean over seconds, and each class on its own.
6. Compare with the two simple scores above. "Elapsed time" uses five-minute steps. A model near them has learned little from the picture.
7. Change the sampling only in training, and as a separate run.

## Known limits

- The other 69 Cholec80 recordings were not compared picture by picture with the source.
- Labels are taken as published. Their clinical correctness was not judged.
- Haze and "overexposed" flags describe the look of an image. They are not defect labels.
- The same AI agent wrote the tools, built the files and checked them. A separate AI review confirmed 18 defects in the code, and a second one found errors in these pages and in the copy step. The confirmed ones were fixed. A third AI review (ChatGPT and Codex) reports that all 105 package files and 136 private release files match their digests, and that the 942 tests of that revision pass. No person has repeated the work yet.
