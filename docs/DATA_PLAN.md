# Data plan 1.7

22 December 2026 · [Status](PROJECT_STATUS.md) · [Current sprint](SPRINT_CURRENT.md) · [Master plan](MASTER_PLAN.md)

Use the issues below for live state and acceptance evidence. These 25 items cover unfinished work at the planning snapshot. The first 15 support V1. Later work cannot hold up an independent specialist when its own gates are met.

## Evidence by source

Counts below describe prior inventory and review work. They do not grant training permission. All source access and row-level details stay private.

| Source | Recorded evidence | Remaining check |
| --- | --- | --- |
| 01 · Cholec80 | 80 recordings, 4,612,530 indexed frames, 4,612,532 phase rows. Pixel inspection was sampled. | Preserve both recording holds and investigate 12 uncertain transitions. Extra phase rows do not lift the holds. |
| 02 · CholecT50 | 100,863 decoded images, 89,802 assigned, 2,895 black including 68 assigned. | Verify parent identities and timing. Keep the 1,837 disputed keys quarantined. Preserve labels on masked frames separately. |
| 03 · CVS | 572 rows split into 84 held, 206 with every score zero and 282 for range review. Of the 282, 42 are criterion zeros with another positive criterion. | Independently review bounds, visibility and use authorization. Never substitute a skipped zero for an explicit criterion negative. |
| 04 · Cross-CholeAct | 72,686 listed seconds. 72,512 complete three-step windows, 160 shortened starts and 14 incomplete after gaps. | Preserve 81 internal missing seconds. Compute history from actual keys. Distinguish missing history from missing targets. |
| 05 · Integration | Earlier comparison of 36 images over 12 recordings exposed split and offset risks. | Exclude whole previously probed recordings. Use per-recording evidence. No global time shift. |
| 06 · Cholec80-VQA | 43,182 lines per representation, 38,408 differences. | Trace variants to the same parent and decide the reference form. A difference alone does not prove an error. |
| 07 · SSG-VQA | 1,002,127 entries with 2,780 empty answers. | Preserve source variants and remove empty targets from supervision. |
| 08 · CholecInstanceSeg | 44,069 polygons rasterized in memory. Missing dimensions and out-of-bounds coordinates remain. | Recover trusted dimensions and verify overlay alignment. |
| 09 · SLAM | 4,097 paths, nine sampled clips and 34 cross-partition parent groups. | Create a separate proposal grouped by parent. Preserve V1. |
| 10 · SurgViVQA | 5,200 per source variant in another domain. | Treat as a separate external-domain study. |

The tool table has 3,290 held observations. The V2 full-second grid has 3,292 held rows. Different denominators explain the apparent mismatch. The 1,717 masked black rows in the V2 candidate are also a different population from the full T50 inventory.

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

### K · Cache and replay

| Issue | Deliverable | Owner / reviewer | Depends on |
| --- | --- | --- | --- |
| [K01 #14](https://github.com/YosefShabaan/surgcoach/issues/14) | Specify one permitted recording for a cache smoke test | SW1 / AI2 | S51 |
| [K02 #15](https://github.com/YosefShabaan/surgcoach/issues/15) | Verify a real 1 FPS cache end to end | SW1 / AI1 | K01, S52 |
| [K03 #16](https://github.com/YosefShabaan/surgcoach/issues/16) | Prove offline and replay preprocessing parity | AI2 / SW1 | K02 |
| [K04 #17](https://github.com/YosefShabaan/surgcoach/issues/17) | Build an immutable candidate from reviewed decisions | AI1 / AI2 | R15, K03, S55 |
| [K05 #18](https://github.com/YosefShabaan/surgcoach/issues/18) | Record the decision on a limited A01 trial | AI3 / AI1 + SW1 | K04 |

### M · Multi-task alignment

| Issue | Deliverable | Owner / reviewer | Depends on |
| --- | --- | --- | --- |
| [M01 #19](https://github.com/YosefShabaan/surgcoach/issues/19) | Resolve cross-source surgery identities and quarantines | AI1 / SW1 | None |
| [M02 #20](https://github.com/YosefShabaan/surgcoach/issues/20) | Establish an independent timing calibration cohort | AI3 / AI1 | M01 |
| [M03 #21](https://github.com/YosefShabaan/surgcoach/issues/21) | Verify frame availability for each eligible recording | SW1 / AI3 | M02 |
| [M04 #22](https://github.com/YosefShabaan/surgcoach/issues/22) | Test independent task masks and empty losses | AI2 / AI1 | S51 |
| [M05 #23](https://github.com/YosefShabaan/surgcoach/issues/23) | Assess readiness for a joint V2 candidate | AI1 / AI3 | M03, M04, K05 |

### X · Extensions and retrieval

| Issue | Deliverable | Owner / reviewer | Depends on |
| --- | --- | --- | --- |
| [X01 #24](https://github.com/YosefShabaan/surgcoach/issues/24) | Audit question variants and provenance | AI3 / AI1 | None |
| [X02 #25](https://github.com/YosefShabaan/surgcoach/issues/25) | Separate retrieval evidence from question annotations | SW2 / AI3 | X01 |
| [X03 #26](https://github.com/YosefShabaan/surgcoach/issues/26) | Measure retrieval utility on an independent validation set | AI3 / SW2 | X02 |
| [X04 #27](https://github.com/YosefShabaan/surgcoach/issues/27) | Validate segmentation geometry against source images | AI1 / SW1 | None |
| [X05 #28](https://github.com/YosefShabaan/surgcoach/issues/28) | Group motion clips by their parent before splitting | AI1 / AI3 | None |

## Progress rule

For each new finding record the issue, affected release, evidence, impact, owner and next review. Pause only the affected line of work. On changed provenance or timing, rebuild dependent inventories and counts in a new directory and rerun checks. Record the decision in [the decision log](DECISIONS.md).
