# Task register

25 December 2026 · [Status](PROJECT_STATUS.md) · [Decisions](DECISIONS.md) · The full plan 1.8 of 22 December is in [the archive](archive/DATA_PLAN_1.8.md).

The first 15 tasks (S, R, K) support V1. The other 17 have their own gates and never block V1. "Depends on" is what a task needs to finish. Study, code and tests on made-up data can start earlier. The linked issue has the full checklist. Owners are suggested roles.

## Task register

### S · Release preparation

| Issue | Deliverable | Owner / reviewer | Depends on | State, 25 December |
| --- | --- | --- | --- | --- |
| [S51 #4](https://github.com/YosefShabaan/surgcoach/issues/4) | Reproduce the reviewed baseline in isolation | AI1 / SW1 | None | Our check passed 9 of 9. Waits for an independent person |
| [S52 #5](https://github.com/YosefShabaan/surgcoach/issues/5) | Confirm source permissions and parent surgery identity | AI1 / AI3 | S51 | Public terms are summarised. The team confirms its own agreements |
| [S53 #6](https://github.com/YosefShabaan/surgcoach/issues/6) | Arrange independent review and adjudication | AI3 / AI1 | None | Waits for Yosef |
| [S54 #7](https://github.com/YosefShabaan/surgcoach/issues/7) | Reconcile the training-only review queue | SW1 / AI1 | S51 | Done by the author of the tools. Waits for review |
| [S55 #8](https://github.com/YosefShabaan/surgcoach/issues/8) | Prepare separate integration reviews for A, B and C | AI1 / SW2 | S51 | Done in the final pull request. V3 stays separate |

### R · Segment review

| Issue | Deliverable | Owner / reviewer | Depends on | State, 25 December |
| --- | --- | --- | --- | --- |
| [R11 #9](https://github.com/YosefShabaan/surgcoach/issues/9) | Define and validate the segment review contract | AI1 / AI3 | S52, S53, S54 | Contract and tests exist. Not connected to real data |
| [R12 #10](https://github.com/YosefShabaan/surgcoach/issues/10) | Run a blinded six-segment timing and visibility pilot | Independent reviewer / AI1 | R11 | Waits for S53 and a reviewer |
| [R13 #11](https://github.com/YosefShabaan/surgcoach/issues/11) | Review the remaining training segments and adjudicate conflicts | Independent reviewer / AI3 | R12 | Waits for S53 and a reviewer |
| [R14 #12](https://github.com/YosefShabaan/surgcoach/issues/12) | Check grade support by independent surgery | AI3 / Independent reviewer | R13 | Tool exists. Waits for reviewed labels |
| [R15 #13](https://github.com/YosefShabaan/surgcoach/issues/13) | Freeze a separate validation queue | AI1 / AI3 | R14, S52 | Waits for reviewed labels |

### K · Cache and handoff

| Issue | Deliverable | Owner / reviewer | Depends on | State, 25 December |
| --- | --- | --- | --- | --- |
| [K01 #14](https://github.com/YosefShabaan/surgcoach/issues/14) | Specify one permitted recording for a cache smoke test | SW1 / AI2 | S51 | Done |
| [K02 #15](https://github.com/YosefShabaan/surgcoach/issues/15) | Verify a real 1 FPS cache end to end | SW1 / AI1 | K01, S52 | Data done. Waits for the run card |
| [K03 #16](https://github.com/YosefShabaan/surgcoach/issues/16) | Prove offline and replay preprocessing parity | AI2 / SW1 | K02 | Tools and made-up tests exist. Real replay not built |
| [K04 #17](https://github.com/YosefShabaan/surgcoach/issues/17) | Build an immutable candidate from reviewed decisions | AI1 / AI2 | R15, K03, S55 | Tool exists. Waits for R15 |
| [K05 #18](https://github.com/YosefShabaan/surgcoach/issues/18) | Record the decision on a limited A01 trial | AI3 / AI1 + SW1 | K04 | Decision of the lead |

### M · Multi-task and external actions

| Issue | Deliverable | Owner / reviewer | Depends on | State, 25 December |
| --- | --- | --- | --- | --- |
| [M01 #19](https://github.com/YosefShabaan/surgcoach/issues/19) | Resolve cross-source surgery identities and quarantines | AI1 / SW1 | None | VID56 is quarantined. Can start: review the evidence |
| [M02 #20](https://github.com/YosefShabaan/surgcoach/issues/20) | Establish an independent timing calibration cohort | AI3 / AI1 | M01 | No unused training recording is left for it |
| [M03 #21](https://github.com/YosefShabaan/surgcoach/issues/21) | Verify frame availability for each eligible recording | SW1 / AI3 | M02 | Waits for M02 |
| [M04 #22](https://github.com/YosefShabaan/surgcoach/issues/22) | Test independent task masks and empty losses | AI2 / AI1 | S51 | Done on made-up data |
| [M06 #30](https://github.com/YosefShabaan/surgcoach/issues/30) | Reconcile Full and Challenge triplet evaluation | AI1 / AI3 | M01 | Published partitions compared. Can start: rest |
| [M07 #31](https://github.com/YosefShabaan/surgcoach/issues/31) | Verify real triplet and action batches per source | AI2 / SW1 | M01, M04 | Done on real data |
| [M05 #23](https://github.com/YosefShabaan/surgcoach/issues/23) | Assess readiness for a joint V2 candidate | AI1 / AI3 | M03, M04, K05, M07 | Waits for OD-02 |
| [M08 #32](https://github.com/YosefShabaan/surgcoach/issues/32) | Define and verify the CholeCANE external evaluation set | AI3 / SW1 | None | Protocol proposed. AI3 accepts the measures |

### X · Retrieval and extensions

| Issue | Deliverable | Owner / reviewer | Depends on | State, 25 December |
| --- | --- | --- | --- | --- |
| [X01 #24](https://github.com/YosefShabaan/surgcoach/issues/24) | Audit question variants and provenance | AI3 / AI1 | None | Tools exist. Can start on the source rows |
| [X02 #25](https://github.com/YosefShabaan/surgcoach/issues/25) | Separate retrieval evidence from question annotations | SW2 / AI3 | X01 | Tools exist |
| [X06 #33](https://github.com/YosefShabaan/surgcoach/issues/33) | Build and validate the surgical VQA input pipeline | AI2 / AI3 | X01 | Protocol proposed. AI2 chooses the tokenizer |
| [X03 #26](https://github.com/YosefShabaan/surgcoach/issues/26) | Measure retrieval utility on an independent validation set | AI3 / SW2 | X02, X06 | Waits for X02 and X06 |
| [X07 #34](https://github.com/YosefShabaan/surgcoach/issues/34) | Prepare an independent SurgViVQA abstention study | AI3 / AI1 | X01, X06 | Waits for X01 and X06 |
| [X04 #27](https://github.com/YosefShabaan/surgcoach/issues/27) | Validate segmentation geometry against source images | AI1 / SW1 | None | Tools exist. Needs the source images |
| [X08 #35](https://github.com/YosefShabaan/surgcoach/issues/35) | Validate an operation-grouped segmentation loader | AI2 / SW1 | X04 | Waits for X04 |
| [X05 #28](https://github.com/YosefShabaan/surgcoach/issues/28) | Group motion clips by their parent before splitting | AI1 / AI3 | None | Tool exists. AI3 confirms the rule |
| [X09 #36](https://github.com/YosefShabaan/surgcoach/issues/36) | Verify remaining motion archives and define a SLAM loader | SW1 / AI3 | X05 | Needs the motion archives |

## Dataset guides

The column "Next step" is from plan 1.8. The register above is newer.

| Source | Priority | Completed evidence | Next step |
| --- | --- | --- | --- |
| [01 · Cholec80](datasets/01_Cholec80.md) | P0 | 80/80 decoded, 4,612,530 frames. Two recording holds. | Verify one real cache and replay parity. |
| [03 · Cholec80-CVS](datasets/03_CVS.md) | P0 | 572 decisions, 69 first-review proposals, zero approved. | Fix the approval path and arrange the blinded review. |
| [Integration · Notebook 05](datasets/DATA_INTEGRATION.md) | P0/P1 | 53 historical split conflicts. No independent calibration cases. | Keep V1 independent. Verify each mapping before joining. |
| [02 · CholecT50](datasets/02_CholecT50.md) | P1 | 100,863 images verified, 2,895 black. | Reconcile releases, quarantine and image timing. |
| [04 · Cross-CholeAct](datasets/04_CrossCholeAct.md) | P1 | 72,686 listed seconds, 81 unlisted seconds across seven gaps. | Verify action loaders, gaps and native time. |
| [05 · CholeCANE](datasets/05_CholeCANE.md) | P2 | 59,996 external rows. Only seven clips sampled. | Define external coverage and protocol. |
| [06 · Cholec80-VQA](datasets/06_Cholec80_VQA.md) | P2 | 86,364 rows across two formulations. | Reconcile variants and bind images to questions. |
| [07 · SSG-VQA](datasets/07_SSG_VQA.md) | P2 | 1,004,907 raw rows. V3.0 already removed 2,780 blank answers, leaving 1,002,127. | Check variants and loader inputs. |
| [08 · CholecInstanceSeg](datasets/08_CholecInstanceSeg.md) | P3 | 44,069 polygons rasterized in memory. | Check overlays, grouped split and mask loader. |
| [09 · SLAM](datasets/09_SLAM.md) | P3 | 4,097 indexed paths. Nine clips fully decoded. | Regroup by parent and audit remaining media. |
| [10 · SurgViVQA](datasets/10_SurgViVQA.md) | P3 | 10,400 external records from six videos. | Define the answerability and abstention study. |
