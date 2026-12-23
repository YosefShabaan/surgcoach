# M08 external evaluation protocol

22 December 2026 · [M08 #32](https://github.com/YosefShabaan/surgcoach/issues/32) · [Source guide](../datasets/05_CholeCANE.md) · Draft for AI3. No evaluation has run. This file authorizes none.

## Question

Does action recognition trained on the project training split still work on operations from another source? CholeCANE answers only that. It says nothing about CVS, phases or clinical safety.

## What is known

| Item | Status |
| --- | --- |
| Inventory | 59,996 rows from 30 operations, per the source guide |
| Histories, three steps | 59,701 complete, 60 short starts and 235 after gaps. They sum to 59,996 |
| Media | 7 clips from one recording were decoded. All other media are unchecked |
| Clip clock to label second | Not verified |
| Terms | The dataset record and the article state different licences, per [PR #43](https://github.com/YosefShabaan/surgcoach/pull/43) |
| Patient overlap with other sources | No published statement was found in this session. Treat as unverified |

## Order of work

1. **Coverage.** Decode every clip without looking at predictions. Mark each row verified, failed or unchecked. `external_coverage.coverage` gives the totals. Rows must reconcile to 59,996 and operations to 30.
2. **Timing.** Use a small sample fixed in advance. Compare the clip start and frame rate with the listed second. If the relation stays unknown, stop here.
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

## Rules

- Rows stay in `ood_test`. The native training tag is ignored. No tuning, calibration or model choice uses this source.
- The seven decoded clips go into the exposure record. Decoding is separate from looking at outcomes.
- If any class definition differs from the training labels, exclude the class before the run.
- Only aggregates enter the repository.

## Decisions for AI3

1. Accept macro F1 as primary, or name another measure.
2. Accept the five-operation minimum. It is a proposal, not a published rule.
3. Choose the timing sample size.
4. Name the person who authorizes the single run.
