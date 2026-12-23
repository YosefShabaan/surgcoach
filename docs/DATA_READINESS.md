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

**S51** · Eight of nine digests match: four of five pinned inputs and all four outputs. The V3.0 record file is missing, so the checker does not report PASS. This was an internal automated run. It is not independent verification.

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

| Loader | Rows open to it | Batch checked |
| --- | --- | --- |
| V1.1 | None. Train, validation and test each stop with zero eligible rows, as intended. | With the gate off for a shape check only: image 32×4×3×64×64, label 32, history mask 32×4. |
| V2.1 train | 114,242 rows from 48 operations. Active: phase 114,242, tools 114,211, triplets 51,813, action 44,399, CVS 0. | Phase 32, tools 32×7, triplets 32×100, action 32, one mask per task. |
| V2.1 validation | 29,616 rows. Active: phase 29,616, tools 29,606, triplets 13,875, action 10,859, CVS 0. | Counts only. |

The last slot of every window was the labelled second. Empty history slots were zero and masked.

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
| V1 label policy (S53) | No CVS row can become eligible without it. Recommendation: published labels with filters, plus review of disputed segments. See the [evidence](research/S51_S53_EVIDENCE.md). | Yosef |
| One real recording for the cache test (K02) | The smallest video is about 0.6 GB. The available route stops at 10 MB. Colab with Drive access, or a run on a lab machine, would work. | Yosef or SW1 |
| V3.0 record file, scene-graph and segmentation archives | 379 MB, 29 MB and 71 MB. Same limit and same solution. | SW1 |
| Candidate code for V1.1, V2.1 and V3.1 (S55) | It is still private. The builds above used it. Publishing it needs a decision. Recommendation: one PR per route, in the documented order. | Yosef |
| Joint timing (OD-02) | No independent recording is available for calibration. V2 stays single-task. | Yosef |
