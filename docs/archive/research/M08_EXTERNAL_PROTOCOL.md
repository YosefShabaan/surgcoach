# M08 external evaluation protocol

> **Archived 25 December 2026.** A study, not an approved rule. See [the status page](../../PROJECT_STATUS.md).

23 December 2026 · [M08 #32](https://github.com/YosefShabaan/surgcoach/issues/32) · [Source guide](../../datasets/05_CholeCANE.md) · Draft for AI3. No evaluation has run. This file authorizes none.

## Question

Does action recognition trained on the project training split still work on operations from another source? CholeCANE answers only that. It says nothing about CVS, phases or clinical safety.

## What is known

| Item | Status |
| --- | --- |
| Inventory | 59,996 rows from 30 operations, per the source guide |
| Histories, three steps | 59,701 complete, 60 short starts and 235 after gaps. They sum to 59,996 |
| Listed rows | Recomputed from the real table: 59,996 rows and 1,788 unlisted seconds inside gaps. The source annotates all 1,788 with a class that its benchmark leaves out: Clutching 766, Gauze_wiping 921 and Suturing 101 |
| Media | The team's download report covers 61,784 clips. Every header was readable. 300 clips were decoded without a failure. The other clips were not fully decoded |
| Clip clock to label second | In the 2,494 registry rows read so far, from three recordings, a clip covers three seconds: one before the labelled second, that second, and one after it |
| Frame rate | Not constant. One recording has 125 FPS and two have 59.94 FPS. Clips have 375, 180 or 179 frames |
| Class support | Clipping, Cutting, Dissecting, Exposing and Idle occur in all 30 operations, Coagulating in 24 and Suctioning in 21 |
| Validation partition | The source publishes none for this set |
| Terms | The dataset record and the article state different licences, per [PR #43](https://github.com/YosefShabaan/surgcoach/pull/43) |
| Patient overlap with other sources | No published statement was found in this session. Treat as unverified |

## Order of work

1. **Coverage.** Decode every remaining clip without looking at predictions. Mark each row verified, failed or unchecked. `external_coverage.coverage` gives the totals. Rows must reconcile to 59,996 and operations to 30.
2. **Timing.** Confirm in the full registry that every clip follows the pattern above. Then cut each clip with `external_coverage.causal_frame_range`. Compare a small sample, fixed in advance, with the source recording if it is available.
3. **Freeze.** Select the checkpoint and thresholds on the internal validation split only. Fill the twelve fields in `FREEZE_FIELDS`. `freeze_gaps` lists what is missing, blank, a placeholder or of the wrong type.
4. **Authorization.** A person approves one run. A complete form is not an approval. The form names who requests the run. Record the approval separately.
5. **One run.** Report every operation, including those with no eligible rows. A second run after any change is a new, exploratory result and must be labelled so.

## Proposed measures

| Topic | Proposal | Reason |
| --- | --- | --- |
| Primary | Macro F1 over the action classes named before the run | A frequent class must not hide a rare one |
| Class support | Name the minimum number of operations per class before the run. Proposal: 5 of 30. Report the others without a headline score | A class seen in one operation measures that operation |
| Uncertainty | 95% interval from resampling whole operations | Seconds from one operation are not independent |
| Comparison | Same metric and classes on the internal validation split, with its own interval | Shows the drop between sources |
| Coverage | Eligible rows divided by all 59,996 rows, next to every score | A score on a small part must look like one |
| Abstention | Report the score on answered rows and the answered share. Count an abstention as wrong in a second score | Abstaining must not raise the headline for free |
| History | Main score on all eligible rows. Second score on complete histories | Missing history is not a missing label |

## The last second of each clip is the future

Our coach may use only what has been shown so far. A full clip runs one second past the labelled second. A model that reads the whole clip sees the future, and its score would not compare with the internal one.

`causal_frame_range` keeps the frames up to the end of the labelled second. It uses the exact frame rate of each file. On the 2,494 real registry rows it kept 250 of 375 frames or 120 of 180 (or 179), and no later frame.

A published CholeCANE score may have used the full clip. Do not compare it with ours without saying so.

## Rules

- Rows stay in `ood_test`. The native training tag is ignored. No tuning, calibration or model choice uses this source.
- The seven decoded clips go into the exposure record. Decoding is separate from looking at outcomes.
- If any class definition differs from the training labels, exclude the class before the run.
- Only aggregates enter the repository.

## Decisions for AI3

1. Accept macro F1 as primary, or name another measure.
2. Accept the five-operation minimum. It is a proposal, not a published rule. All seven classes pass it before media checks.
3. Choose the timing sample size.
4. Accept the causal cut above. It drops one third of each clip.
5. Name the person who authorizes the single run.
