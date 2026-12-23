# Data readiness | 23 December 2026

[Blocker register](BLOCKER_REGISTER.md) · [Data plan](DATA_PLAN.md) · [Integration matrix](datasets/DATA_INTEGRATION.md) · Aggregate counts only. Nothing here approves a label, a release or training.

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

**Input limits** · Cholec80 phase and tool files were rebuilt from the project's processed intervals. All 160 have the source file size, and four compared with their originals were identical. CholecT50 used the project's processed target table and black-frame list, not the 62.7 GB archive. Cross-CholeAct used the source lists.

**S51** · PARTIAL. The checker now compares names and digests with the committed list `configs/s51_trusted_digests.json`, not with the caller's list. Eight of nine items were hashed locally and match. The project owner's team reported that the storage metadata of the V3.0 record file shows the trusted digest. The checker records that as `METADATA_MATCH`, which never counts as PASS. Three things stay separate: metadata match (reported), local hash (NOT_RUN for V3.0) and independent sign-off (NOT_RUN).

## State of each source

States: PASS, PARTIAL, BLOCKED, NOT_RUN, NOT_APPLICABLE. No source is ready for training or evaluation, because no verified image cache exists and the owner decisions below are open.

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

**DataLoader PARTIAL** means that the private candidate loader returned one batch with real labels, real masks and placeholder pixels. No real frame was read.

These joint-loader rows were measured before `MultiTaskSurgicalDataset` closed uncalibrated labels. It now returns no triplet or action target on Cholec80 frames by default.

| Loader | Rows open to it | Batch checked |
| --- | --- | --- |
| V1.1 | None. Train, validation and test each stop with zero eligible rows, as intended. | With the gate off for a shape check only: image 32×4×3×64×64, label 32, history mask 32×4. |
| V2.1 train | 114,242 rows from 48 operations. Active: phase 114,242, tools 114,211, triplets 51,813, action 44,399, CVS 0. | Phase 32, tools 32×7, triplets 32×100, action 32, one mask per task. |
| V2.1 validation | 29,616 rows. Active: phase 29,616, tools 29,606, triplets 13,875, action 10,859, CVS 0. | Counts only. |

The last slot of every window was the labelled second. Empty history slots were zero and masked.

## V1.1 and V2.1 by training task

Code: [V1.1](DATA_CONTRACT_v1.md) and [V2.1](DATA_CONTRACT_v2.md). Labels are from real files. Images were tested with artificial recordings only, because no real image has been read yet.

| Task | Train samples (operations) | Validation samples (operations) | Labels | Real images | Training |
| --- | --- | --- | --- | --- | --- |
| V1.1 Two Structures, weak candidate | 6,879 (inactive) | 1,681 (inactive) | RELEASE REPRODUCIBLE | NOT RUN | BLOCKED by S53 |
| V2.1 phase | 115,189 (48) | 30,040 (14) | RELEASE REPRODUCIBLE | NOT RUN | BLOCKED by the cache |
| V2.1 tools | 115,141 (48) | 30,026 (14) | RELEASE REPRODUCIBLE | NOT RUN | BLOCKED by the cache |
| V2.1 triplets, CholecT50 images | 51,813 (28) | 13,875 (8) | RELEASE REPRODUCIBLE | NOT RUN | BLOCKED by the archive |
| V2.1 action, Cross-CholeAct clips | 44,648 (48) | 10,886 (14) | RELEASE REPRODUCIBLE | NOT RUN | BLOCKED by the archive |
| V2.1 CVS | 0 | 0 | BLOCKED | NOT RUN | BLOCKED by S53 |
| V2.1 joint multitask | 0 | 0 | BLOCKED | NOT RUN | BLOCKED by OD-02 |

**Weak candidate support** · Seconds by grade 0, 1 and 2: training 1,057, 4,928 and 894; validation 202, 1,087 and 392. Validation grade 0 comes from two operations, so any score for it will be unstable. Training review list: 88 segments. Validation review list: 8.

**Small classes** · Of 92 triplet classes in training, 36 appear in fewer than three operations. Classes 73 and 91 appear in validation but not in training. Action class 4 has 133 validation samples.

**To run the images** · Open `notebooks/colab_build_v1_release.ipynb`, run the smoke cell, then the full cell. Then open `notebooks/colab_v2_task_check.ipynb`. Both write aggregate reports to a private folder.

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
| V1 label policy (S53) | No CVS row can become eligible without it. The candidate for the recommended policy is built and inactive. One acceptance record activates it. See the [V1 contract](DATA_CONTRACT_v1.md#weak-label-candidate) and the [evidence](research/S51_S53_EVIDENCE.md). | Yosef |
| Real images (K02) | The extraction, checks and loaders are ready and tested on artificial recordings. A person must connect Drive in Colab, or run the same command on a lab machine. | Any member with Drive access |
| V3.0 record file, scene-graph and segmentation archives | 379 MB, 29 MB and 71 MB. Same limit and same solution. | SW1 |
| Candidate code (S55) | V1.1 is [#58](https://github.com/YosefShabaan/surgcoach/pull/58) and V2.1 is [#59](https://github.com/YosefShabaan/surgcoach/pull/59), stacked on it. V3.1 stays private and has three open gaps. | Yosef reviews |
| Joint timing (OD-02) | No independent recording is available for calibration. Each task trains on its own media instead. | Yosef |
| Five extra CholecT50 recordings | They add 7,815 triplet samples. Their identities are documented as separate. They stay out until accepted. | Yosef |
