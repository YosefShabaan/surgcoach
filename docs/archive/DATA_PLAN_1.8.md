# Data master plan 1.8

> **Archived 25 December 2026.** History, not instructions. See [the status page](../PROJECT_STATUS.md).

22 December 2026 · [Status](PROJECT_STATUS_2026-12-22.md) · [Current sprint](SPRINT_CURRENT.md) · [Product map](MASTER_PLAN.md) · [Task register](#task-register)

**Decision** · Keep real V1 supervision, joint calibration and evaluation on hold. Keep tracking [S51](https://github.com/YosefShabaan/surgcoach/issues/4) and [S53](https://github.com/YosefShabaan/surgcoach/issues/6). The first 15 tasks support V1. The other 17 have their own gates.

## Engineering support

The register below lists what each task needs to finish. [The blocker register](BLOCKER_REGISTER.md) lists what can start now. A dependency blocks completion and real use. It does not block research, tooling or synthetic tests.

Use [Carbon High for planning and Helium High for execution](ANTIGRAVITY.md#model-setup). Ask Neon Extra to review critical changes in a separate read-only conversation. Reuse the [public S51 check](ANTIGRAVITY.md#interpret-the-result) where applicable. Follow the [issue-by-issue guide](ANTIGRAVITY.md#work-by-issue) for later handoffs. The assigned people retain responsibility for evidence, authorization and release decisions.

## Changes since 1.7

- Confirmed full end-to-end decode of all 80 source videos. Pixel quality review and loader trials still have limited scope. A 1 FPS cache needs separate evidence.
- Corrected the SSG-VQA denominator. Empty targets were removed in V3.0. Retain the audit trail without subtracting the same records twice.
- Preserved all 25 issue IDs. Added seven distinct tasks for two release variants, source-specific real batches, external-domain studies and input pipelines. Existing work has additional acceptance criteria.
- The release summaries describe historical evidence or private local candidates. The working plan revision does not publish new data or runtime code.

## Dataset guides

Choose a source to see inputs, measured totals, cleaning decisions, holds, validation, owner, next action and linked issues. Page numbers are guide identifiers. CholeCANE shares integration notebook 05. There is no extra ingestion notebook.

| Source | Priority | Completed evidence | Next step |
| --- | --- | --- | --- |
| [01 · Cholec80](../datasets/01_Cholec80.md) | P0 | 80/80 decoded, 4,612,530 frames. Two recording holds. | Verify one real cache and replay parity. |
| [03 · Cholec80-CVS](../datasets/03_CVS.md) | P0 | 572 decisions, 69 first-review proposals, zero approved. | Fix the approval path and arrange the blinded review. |
| [Integration · Notebook 05](../datasets/DATA_INTEGRATION.md) | P0/P1 | 53 historical split conflicts. No independent calibration cases. | Keep V1 independent. Verify each mapping before joining. |
| [02 · CholecT50](../datasets/02_CholecT50.md) | P1 | 100,863 images verified, 2,895 black. | Reconcile releases, quarantine and image timing. |
| [04 · Cross-CholeAct](../datasets/04_CrossCholeAct.md) | P1 | 72,686 listed seconds, 81 unlisted seconds across seven gaps. | Verify action loaders, gaps and native time. |
| [05 · CholeCANE](../datasets/05_CholeCANE.md) | P2 | 59,996 external rows. Only seven clips sampled. | Define external coverage and protocol. |
| [06 · Cholec80-VQA](../datasets/06_Cholec80_VQA.md) | P2 | 86,364 rows across two formulations. | Reconcile variants and bind images to questions. |
| [07 · SSG-VQA](../datasets/07_SSG_VQA.md) | P2 | 1,004,907 raw rows. V3.0 already removed 2,780 blank answers, leaving 1,002,127. | Check variants and loader inputs. |
| [08 · CholecInstanceSeg](../datasets/08_CholecInstanceSeg.md) | P3 | 44,069 polygons rasterized in memory. | Check overlays, grouped split and mask loader. |
| [09 · SLAM](../datasets/09_SLAM.md) | P3 | 4,097 indexed paths. Nine clips fully decoded. | Regroup by parent and audit remaining media. |
| [10 · SurgViVQA](../datasets/10_SurgViVQA.md) | P3 | 10,400 external records from six videos. | Define the answerability and abstention study. |

## How to use this plan

Each admitted subset needs verified permissions, parent identity, split, time and eligibility for the intended use. Keep record-level evidence private. Start with small synthetic controls and one permitted real sample before scaling an extraction. Preserve source files and prior releases. Record missing evidence as pending and describe the impact of exclusions.

Training readiness requires the actual approved inventory and loader checks. Completion of a data audit, full decode or issue closure cannot independently authorize a model run. Update the matching source guide and issue when evidence changes.

## Review queue and time convention

1. Preserve the frozen 50/14/16 surgery split and the prior exposure register. Of 282 candidates, 179 are in frozen training. Their intersection with 146 historical training proposals contains 83 segments. Nine historical proposals are now validation and 54 are sealed test. Keep them out of development.
2. Defer 14 of the 83 for other timing concerns. The first queue contains 69 segments from 20 operations. Observed grades 0/1/2 occur in 6/46/17 segments across 3/19/12 operations, respectively. A surgery can contribute several grades.
3. Compare two policies before any approval. At 25 FPS with zero-based frames, start at `25 × start_seconds`. A 1 FPS grid includes the workbook end if the exclusive stop is `25 × end_seconds + 1`. The legacy stop is the lesser of that value and the first clipping/cutting frame. The two rules yield 2,732 versus 2,658 candidate anchors. The difference of 74 across 12 segments needs adjudication. It is unrelated to the 601 previously contested background seconds.
4. Pilot six blinded segments across six training operations with two per observed grade and two affected boundaries. Freeze or revise the protocol before reviewing the remaining 63. Do not expose labels before the visibility decision. Keep the re-identification map separate.
5. Verify support per surgery after review and measure sensitivity to removing one operation. Lock the validation procedure before using validation. Do not use test to repair coverage.

## Release gates

- **V1.1** requires source rights, immutable identity, independent timing and visibility decisions, separate use authorization, adequate coverage, verified real cache, replay parity and two matching builds. Keep the external approval option unset until [R11](REVIEW_BASELINE.md) is resolved.
- **V2.1** additionally requires per-recording alignment. The historical training filters reduced the pool from 80 to 40 to 30 to 12 to 7 and then zero after excluding previously probed recordings. Seek independent evidence. Do not relax holdout policy.
- **V3.1** requires allowed evidence known by the exact question cutoff, independent of answers and the query. Report abstentions and coverage before any retrieval utility claim.

## Task register

These 32 issues are ordered by prerequisites within each stream. The owner and reviewer are suggested roles. The linked issue carries the full acceptance checklist and live state. The seven additions are M06–M08 and X06–X09.

### S · Release preparation

| Issue | Deliverable | Owner / reviewer | Depends on |
| --- | --- | --- | --- |
| [S51 #4](https://github.com/YosefShabaan/surgcoach/issues/4) | Reproduce the reviewed baseline in isolation | AI1 / SW1 | None |
| [S52 #5](https://github.com/YosefShabaan/surgcoach/issues/5) | Confirm source permissions and parent surgery identity | AI1 / AI3 | S51 |
| [S53 #6](https://github.com/YosefShabaan/surgcoach/issues/6) | Arrange independent review and adjudication | AI3 / AI1 | None |
| [S54 #7](https://github.com/YosefShabaan/surgcoach/issues/7) | Reconcile the training-only review queue | SW1 / AI1 | S51 |
| [S55 #8](https://github.com/YosefShabaan/surgcoach/issues/8) | Prepare separate integration reviews for A, B and C | AI1 / SW2 | S51 |

### R · Segment review

| Issue | Deliverable | Owner / reviewer | Depends on |
| --- | --- | --- | --- |
| [R11 #9](https://github.com/YosefShabaan/surgcoach/issues/9) | Define and validate the segment review contract | AI1 / AI3 | S52, S53, S54 |
| [R12 #10](https://github.com/YosefShabaan/surgcoach/issues/10) | Run a blinded six-segment timing and visibility pilot | Independent reviewer / AI1 | R11 |
| [R13 #11](https://github.com/YosefShabaan/surgcoach/issues/11) | Review the remaining training segments and adjudicate conflicts | Independent reviewer / AI3 | R12 |
| [R14 #12](https://github.com/YosefShabaan/surgcoach/issues/12) | Check grade support by independent surgery | AI3 / Independent reviewer | R13 |
| [R15 #13](https://github.com/YosefShabaan/surgcoach/issues/13) | Freeze a separate validation queue | AI1 / AI3 | R14, S52 |

### K · Cache and handoff

| Issue | Deliverable | Owner / reviewer | Depends on |
| --- | --- | --- | --- |
| [K01 #14](https://github.com/YosefShabaan/surgcoach/issues/14) | Specify one permitted recording for a cache smoke test | SW1 / AI2 | S51 |
| [K02 #15](https://github.com/YosefShabaan/surgcoach/issues/15) | Verify a real 1 FPS cache end to end | SW1 / AI1 | K01, S52 |
| [K03 #16](https://github.com/YosefShabaan/surgcoach/issues/16) | Prove offline and replay preprocessing parity | AI2 / SW1 | K02 |
| [K04 #17](https://github.com/YosefShabaan/surgcoach/issues/17) | Build an immutable candidate from reviewed decisions | AI1 / AI2 | R15, K03, S55 |
| [K05 #18](https://github.com/YosefShabaan/surgcoach/issues/18) | Record the decision on a limited A01 trial | AI3 / AI1 + SW1 | K04 |

### M · Multi-task and external actions

| Issue | Deliverable | Owner / reviewer | Depends on |
| --- | --- | --- | --- |
| [M01 #19](https://github.com/YosefShabaan/surgcoach/issues/19) | Resolve cross-source surgery identities and quarantines | AI1 / SW1 | None |
| [M02 #20](https://github.com/YosefShabaan/surgcoach/issues/20) | Establish an independent timing calibration cohort | AI3 / AI1 | M01 |
| [M03 #21](https://github.com/YosefShabaan/surgcoach/issues/21) | Verify frame availability for each eligible recording | SW1 / AI3 | M02 |
| [M04 #22](https://github.com/YosefShabaan/surgcoach/issues/22) | Test independent task masks and empty losses | AI2 / AI1 | S51 |
| [M06 #30](https://github.com/YosefShabaan/surgcoach/issues/30) | Reconcile Full and Challenge triplet evaluation | AI1 / AI3 | M01 |
| [M07 #31](https://github.com/YosefShabaan/surgcoach/issues/31) | Verify real triplet and action batches per source | AI2 / SW1 | M01, M04 |
| [M05 #23](https://github.com/YosefShabaan/surgcoach/issues/23) | Assess readiness for a joint V2 candidate | AI1 / AI3 | M03, M04, K05, M07 |
| [M08 #32](https://github.com/YosefShabaan/surgcoach/issues/32) | Define and verify the CholeCANE external evaluation set | AI3 / SW1 | None |

### X · Retrieval and extensions

| Issue | Deliverable | Owner / reviewer | Depends on |
| --- | --- | --- | --- |
| [X01 #24](https://github.com/YosefShabaan/surgcoach/issues/24) | Audit question variants and provenance | AI3 / AI1 | None |
| [X02 #25](https://github.com/YosefShabaan/surgcoach/issues/25) | Separate retrieval evidence from question annotations | SW2 / AI3 | X01 |
| [X06 #33](https://github.com/YosefShabaan/surgcoach/issues/33) | Build and validate the surgical VQA input pipeline | AI2 / AI3 | X01 |
| [X03 #26](https://github.com/YosefShabaan/surgcoach/issues/26) | Measure retrieval utility on an independent validation set | AI3 / SW2 | X02, X06 |
| [X07 #34](https://github.com/YosefShabaan/surgcoach/issues/34) | Prepare an independent SurgViVQA abstention study | AI3 / AI1 | X01, X06 |
| [X04 #27](https://github.com/YosefShabaan/surgcoach/issues/27) | Validate segmentation geometry against source images | AI1 / SW1 | None |
| [X08 #35](https://github.com/YosefShabaan/surgcoach/issues/35) | Validate an operation-grouped segmentation loader | AI2 / SW1 | X04 |
| [X05 #28](https://github.com/YosefShabaan/surgcoach/issues/28) | Group motion clips by their parent before splitting | AI1 / AI3 | None |
| [X09 #36](https://github.com/YosefShabaan/surgcoach/issues/36) | Verify remaining motion archives and define a SLAM loader | SW1 / AI3 | X05 |

## Progress rule

For each new finding record the issue, affected release, evidence, impact, owner and next review. Pause only the affected line of work. On changed provenance or timing, rebuild dependent inventories and counts in a new directory and rerun checks. Record the decision in [the decision log](../DECISIONS.md).
