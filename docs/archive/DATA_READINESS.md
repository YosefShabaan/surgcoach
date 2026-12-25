# Data readiness | 25 December 2026

> **Archived 25 December 2026.** History, not instructions. See [the status page](../PROJECT_STATUS.md).

**Model team: read [Data release](../DATA_RELEASE.md) first.** It has the verdict for each task, the commands and the limits. This page is the longer evidence. [Quality](../DATA_QUALITY.md) · [Decisions needed](DATA_DECISIONS_NEEDED.md) · [S51](../S51_EVIDENCE.md) · [Exposure log](../EXPOSURE_LOG.md)

[Blocker register](BLOCKER_REGISTER.md) · [Data plan](DATA_PLAN_1.8.md) · [Integration matrix](../datasets/DATA_INTEGRATION.md) · Aggregate counts only. Nothing here approves a label, a release or training.

This page records what ran on real files. The read-only source folders were not changed. All working copies stayed private.

## Releases rebuilt from source

Each build ran twice from the same inputs in separate output folders. "Match" means equal SHA-256 for every file with a recorded digest.

| Release | Rows | Result |
| --- | --- | --- |
| V1.0 frozen | 82,739 | Both builds match the frozen manifest and split. |
| V2.0 frozen | 252,389 | Both builds match the frozen manifest. The summary equals the committed one. The optional black-frame list is required for a match. |
| V1.1-rc1 candidate | 81,659 | Both builds match all six recorded files. No eligible target. |
| V2.1-rc1 candidate | 252,389 | Both builds match all four recorded files. No CVS target and no joint row. |
| V3.0 inventory, V3.1 | 1,098,891 | **NOT_RUN**. The 379 MB record file and the scene-graph archive exceed the download route. |

**Inputs** · On 24 December V1.1-rc1 and V2.1-rc1 were built again in Colab from the original project files. Every recorded digest matched. V3.0 and V3.1 were not rebuilt.

**S51** · Local match 9 of 9. The checker compares names and digests with the committed list `configs/s51_trusted_digests.json`, not with the caller's list. The V3.0 record file was hashed on the project storage on 24 December and matches too. The five inputs and the V1.0 and V2.0 outputs were hashed from the original files. Independent sign-off is still NOT_RUN, so S51 stays open.

## State of each source

States: PASS, PARTIAL, BLOCKED, NOT_RUN, NOT_APPLICABLE. States of the V1 and V2 tasks are in the [task table](#v11-and-v21-by-training-task). This table was measured before the real images were read.

| Source | Inventory | Cleaning | Integration | Validation | Real data | DataLoader |
| --- | --- | --- | --- | --- | --- | --- |
| Cholec80 | PASS | PASS, two holds | PASS | PASS | PASS for labels | PARTIAL |
| Cholec80-CVS | PASS | PARTIAL | PASS | PASS | PASS for labels | BLOCKED by the label gate |
| CholecT50 | PASS | PARTIAL | PARTIAL | PASS | PARTIAL | PARTIAL |
| Cross-CholeAct | PASS | PASS | PARTIAL | PASS | PASS for labels | PARTIAL |
| CholeCANE | PASS | PASS, external only | NOT_APPLICABLE | PASS | PASS for labels | PARTIAL |
| Cholec80-VQA | PASS | PARTIAL | PARTIAL | PASS | PASS for text | NOT_RUN |
| SSG-VQA | PASS | PARTIAL | PARTIAL | PARTIAL | PARTIAL | NOT_RUN |
| CholecInstanceSeg | PASS | PARTIAL | PARTIAL | PARTIAL | PARTIAL | NOT_RUN |
| SLAM | PASS | PARTIAL | NOT_APPLICABLE | PARTIAL | PARTIAL | NOT_RUN |
| SurgViVQA | PASS | PARTIAL | NOT_APPLICABLE | PARTIAL | PARTIAL | NOT_RUN |

**DataLoader PARTIAL** means one batch with real labels, real masks and placeholder pixels, on 23 December.

These joint-loader rows were measured before `MultiTaskSurgicalDataset` closed uncalibrated labels. It now returns no triplet target on Cholec80 frames by default.

| Loader | Rows open to it | Batch checked |
| --- | --- | --- |
| V1.1 | None. Train, validation and test each stop with zero eligible rows, as intended. | With the gate off for a shape check only: image 32×4×3×64×64, label 32, history mask 32×4. |
| V2.1 train | 114,242 rows from 48 operations. Active: phase 114,242, tools 114,211, triplets 51,813, action 44,399, CVS 0. | Phase 32, tools 32×7, triplets 32×100, action 32, one mask per task. |
| V2.1 validation | 29,616 rows. Active: phase 29,616, tools 29,606, triplets 13,875, action 10,859, CVS 0. | Counts only. |

The last slot of every window was the labelled second. Empty history slots were zero and masked.

## V1.1 and V2.1 by training task

Code: [V1.1](../DATA_CONTRACT_v1.md) and [V2.1](../DATA_CONTRACT_v2.md). The 1 FPS cache holds all 80 recordings, 184,578 images from 4,612,530 source frames. Each archive passed its own check of frame count, timestamps and image digests. Every labelled image of the four V2.1 tasks was found.

| Task | Train samples (operations) | Validation samples (operations) | Labels | Real images | Training |
| --- | --- | --- | --- | --- | --- |
| V1.1 Two Structures, weak candidate | 6,879 (inactive) | 1,681 (inactive) | RELEASE REPRODUCIBLE | REAL DATA VERIFIED | BLOCKED by S53 |
| V2.1 phase | 115,189 (48) | 30,040 (14) | RELEASE REPRODUCIBLE | REAL DATA VERIFIED | Data ready. Start needs the owner. |
| V2.1 tools | 115,141 (48) | 30,026 (14) | RELEASE REPRODUCIBLE | REAL DATA VERIFIED | Data ready. Start needs the owner. |
| V2.1 action, Cholec80 frames | 44,648 (48) | 10,886 (14) | RELEASE REPRODUCIBLE | REAL DATA VERIFIED | Data ready. Start needs the owner. |
| V2.1 triplets, CholecT50 images | 51,813 (28) | 13,875 (8) | RELEASE REPRODUCIBLE | REAL DATA VERIFIED | Data ready. Start needs the owner. |
| V2.1 CVS | 0 | 0 | BLOCKED | NOT RUN | BLOCKED by S53 |
| V2.1 joint multitask | 0 | 0 | BLOCKED | NOT RUN | BLOCKED by OD-02 |

**Full audit, 25 December** · PASS, nothing skipped. Every training and validation label of the four tasks equals the original annotation file, 411,618 labels in all, 210,917 images named by the views were decoded, and all digests match. Details: [Data release](../DATA_RELEASE.md#what-was-covered).

**Loader check, 25 December** · For each task and split, 100 shuffled batches of 32 windows were read, 3,200 samples of 8×3×256×256. Shape, past-only order, masks and values passed at about 28 samples per second on two CPU cores. Triplets now use a small local cache. From the ZIP on mounted storage they gave 0.7 to 1.9.

**Whole-cache audit** · READY. All 80 source files were read again and still match their archives. 184,578 images, 4.2 GB, 18 black and 21 flat. All 6,879 training and 1,681 validation rows of the V1.1 candidate have an image, and 320 samples of each split were read.

**Limit** · Cached images were compared with the source video on 11 training recordings: 528 of 528 seconds were identical. The other 69 passed the checks of frame count, timestamps and digests.

**Weak candidate support** · Seconds by grade 0, 1 and 2: training 1,057, 4,928 and 894; validation 202, 1,087 and 392. Validation grade 0 comes from two operations, so any score for it will be unstable. Training review list: 88 segments. Validation review list: 8.

**Small classes** · Of 92 triplet classes in training, 36 appear in fewer than three operations. Classes 73 and 91 appear in validation but not in training. Action class 4 has 133 validation samples.

**To repeat** · Open `notebooks/colab_build_v1_release.ipynb`, then `notebooks/colab_v2_task_check.ipynb`. Full extraction took about six hours on a free two-core runtime. It resumes from the recordings already saved.

## Merge order for the open pull requests

No pair of #40 to #56 conflicts in text. Two relations matter:

1. #53 repairs a test that the V1.1 pull request rewrites. Close #53 if V1.1 merges first.
2. The V1.1 and V2.1 builders and loaders replace the V2.0 behavior that three tests in #45, #46 and #52 describe. Merge those pull requests first, then V1.1, then V2.1. The needed test and checker changes are ready on this branch.

## V1 label queue on the real files

| Check | Result |
| --- | --- |
| 572 workbook rows | 5 invalid, 76 overlaps, 3 held, 206 all-zero and 282 pending in 67 operations. Equal to the published ledger. |
| Queue membership | 282 candidates, 179 training, 146 with prior exposure, 14 deferred, first queue 69 in 20 operations. Equal. |
| First-queue timing | 2,732 source anchors, 2,658 before clipping, 74 removed in 12 segments. Equal. |
| All 179 training segments | 7,972 source anchors and 7,805 before clipping, 26 segments affected. |

This completes the private comparison that S54 was waiting for. The label policy S53 is still open.

## Findings from the real media

| Finding | Evidence | Result |
| --- | --- | --- |
| CholecT50 images are Cholec80 frames, moved by a fixed amount. | All 28 shared training recordings, 326 images. Within each recording every image gives the same shift: 2 frames after `key × 25` in 26 recordings and 1 frame before it in 2. The median difference at that shift is zero. | The shift is at most 80 ms. Evidence for OD-02 only. The hold stays until the owner decides. Script: `scripts/calibrate_t50_timing.py`. |
| Cross-CholeAct ships no Cholec80 clip. | The archive has CholeCANE clips and a script that cuts Cholec80 clips from the same videos. | Action now reads Cholec80 frames. |
| Action labels agree with the Cholec80 tool labels at zero offset. | Training split, best offset 0 s for five action and tool pairs. Agreement 0.94 to 0.98, and 0.64 for coagulation with bipolar. | No shift applied. In video43 the dissection is done with bipolar forceps or scissors. Forty of its seconds were viewed and the label fits. |
| A CholeCANE clip ends two seconds after its label. | 600 training clips decoded, all 3 s, no failure. Frame rates differ, 30 to 125 per second. | `past_only_until_sec` corrected from one to two seconds. |
| 1,788 CholeCANE clips are in no list. | 921 wiping, 766 clutching, 101 suturing. | Outside the seven classes. Leave them out. |
| The archive holds 59,997 macOS metadata files that end in `.mp4`. | Largest is 408 bytes. | Skip names that start with `._`. |

## New findings

| Finding | Evidence | Action |
| --- | --- | --- |
| Held operations are in the question data. | 3,292 Cholec80-VQA training rows belong to the two held operations. | Exclude them before any question training. V3.0 does not. |
| Question forms pair as recorded. | 7,538 one-to-one keys, 997 ambiguous. 38,408 positions differ by line order. | Keep the forms separate. Never pair by line. |
| Presence questions are easy to guess. | In training, the commonest class answer scores 79% on presence, 49% on counts and 40% on phase. | Report by question type beside this baseline. |
| Scene-graph questions conflict. | The project review marks 14,505 conflicting rows and 2,780 blank answers. | Set both aside. Rerun on the source rows when the archive is available. |
| The segmentation split does not fit ours. | Of the recordings in its native training part, 8 are in our test part and 7 in validation. | Assign masks by our frozen split, not the native one. |
| Segmentation masks need checks. | Of 41,933 files, 17,930 lack image size and 828 leave the image. 2,539 belong to held operations. | Resolve the size from the source frame, then clip or exclude with a reason. |
| Candidate V3.1 retrieval has three gaps. | A synthetic probe returned an item whose described frame was in the future, an item carrying `reference_answer`, and question text used as evidence. | Use the checks in `evidence_pool`, or port them, before V3.1 is integrated. |

## Tools candidate `data-tools-v1.0-rc1`

This branch combines #40 to #55 with the five fixes from the second independent review.

| Area | Fix |
| --- | --- |
| S51 checker (#52) | PASS needs all nine items, each with its own name, file and content. A matching but incomplete list is PARTIAL. |
| Past frames (#45) | A negative second is never read, even if the cache lists it. |
| Evidence (#48) | Direct calls repeat the checks used when an index is built. |
| Partitions (#54) | Only `train`, `val` and `test` are accepted. |
| Question tokens (#55) | Token ids must be non-negative integers. |

## What blocks the next step

| Item | Why | Who |
| --- | --- | --- |
| V1 label policy (S53) | No CVS row can become eligible without it. The candidate for the recommended policy is built and inactive. One acceptance record activates it. See the [V1 contract](../DATA_CONTRACT_v1.md#weak-label-candidate) and the [evidence](research/S51_S53_EVIDENCE.md). | Yosef |
| Run card (K02) | The cache and the release list are complete and audited. A person approves the run card and records where the team keeps the cache. | SW1 |
| V3.0 record file, scene-graph and segmentation archives | 379 MB, 29 MB and 71 MB. Same limit and same solution. | SW1 |
| Candidate code (S55) | V1.1 is [#58](https://github.com/YosefShabaan/surgcoach/pull/58) and V2.1 is [#59](https://github.com/YosefShabaan/surgcoach/pull/59), stacked on it. V3.1 stays private and has three open gaps. | Yosef reviews |
| Joint timing (OD-02) | A fixed shift per recording was measured on training images. Validation and test need the same check after a decision. Each task trains on its own media meanwhile. | Yosef |
| Five extra CholecT50 recordings | They add 7,815 triplet samples. Their identities are documented as separate. They stay out until accepted. | Yosef |
