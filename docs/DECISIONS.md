# Decisions

25 December 2026 · Totals only. A recommendation here is an engineering proposal, not a clinical opinion. Nothing on this page is approved until its owner says so.

## Open now

| Decision | Who | We recommend | It opens | Exact action |
| --- | --- | --- | --- | --- |
| [Merge](#final-merge) | Yosef | Yes, after his review | One clean `main` for the whole team | Squash-merge the one final pull request |
| [K02](#k02-run-card) run card | SW1 | Yes | The first training run | Write the four lines below in issue #15 |
| [S53](#s53-two-structures-weak-labels) weak labels | Yosef | Accept policy A | V1.1 training and the CVS task | Fill in one small file |
| [96 segments](#the-96-segments-under-review) | Yosef, then a qualified reviewer | Keep out for now | Up to 96 more segments | Nothing now |
| [OD-02](#od-02-joint-training) joint training | Yosef | Phase, tools and action together. Triplets apart | One model for three tasks | Write the choice in issue #23 |
| [Five extra recordings](#five-extra-cholect50-recordings) | Yosef | Not in the baseline | 7,815 triplet samples for a second run | Nothing now |
| [S51](#s51-independent-repeat) | A person who did not build the files | Do it, about one hour | Closing S51 | Follow [the S51 page](S51_EVIDENCE.md) |

Saying nothing is safe in every row. The blocked data stays blocked.

## Final merge

**Meaning** · #57 holds everything from #40 to #56, #58 and #59, plus the cleanup. No file of theirs is missing.
**Benefit** · One tested tree and one start page. **Risk** · A large diff. The old state stays in Git history.
**To accept** · Review the final pull request, then squash-merge it into `main`. After that, its owner closes #40 to #56, #58 and #59 as replaced. #3 (V3) is separate and stays open.
**Afterwards** · Tag the merge as `data-v1.0`. To undo, revert that one commit. The data on Drive is not touched by either.
**If not accepted** · The team can keep using the branch. Nothing breaks.

## K02 run card

**Meaning** · Who may read the data, where it is and which machine runs the first baseline.
**Evidence** · All 80 recordings are cached and checked. Loaders passed for all four tasks. [Sizes and speed](DATA_RELEASE.md#storage-and-time).
**Benefit** · The first baseline can start. **Risk** · Low. The licence allows non-commercial research only, so access stays inside the team.
**To accept** · SW1 copies this card to [issue #15](https://github.com/YosefShabaan/surgcoach/issues/15) and fills in the empty lines. Starting the run is still the lead's decision.

| Run card | Value |
| --- | --- |
| Data | `surgcoach-model-data-1.0`, 105 files, 4.9 GB. File list SHA-256 `e60aca181372eb882886f61884a07f2cf00ebf967a8d5939fa96d86ccffbd53a` |
| Code | Revision `d80e4490fa86d1e1ddaf370b2bf9c35f79df096c` |
| Tasks open | Phase, tools, action, triplets. One task per run. We suggest `tools` or `phase` first |
| Split | 48 training and 14 validation recordings. Triplets 28 and 8. Test is not in the package |
| Sample | 8 images at one per second, 256×256, past only, with a mask |
| Preparation | `python -m surgcoach.data.model_data <package> <local> --full`, about 5 minutes from a mounted Drive |
| Local disk and memory | 4.7 GB, and about 1 GB for each loader process |
| Reading speed | 43 to 51 samples per second on two CPU cores. More loader processes are faster |
| One pass at that speed | Phase or tools 45 minutes, action 16, triplets 18, without the model |
| First setting | No rebalancing. Training statistics from `configs/normalization.json`. No left to right flip |
| Report | Mean over recordings, each class, and the [scores to beat](DATA_RELEASE.md#data-cards) |
| Kept out | Two Structures, the 96 segments, the five extra recordings, joint training, test |
| GPU memory and training time | Not measured. No model has run |
| Who may read the data | |
| Machine and GPU | |
| First task and person | |
| Approved by, date | |

## S53: Two Structures weak labels

**Question** · May the published segment grades be used as weak labels for training and validation, without a new clinical review?

**What the labels are** · Surgeons and residents graded segments, not frames. Every second takes the grade of its segment. No agreement figure was published. A second published rating of the same training recordings agrees only moderately. Sources and limits: [S51 and S53 evidence](archive/research/S51_S53_EVIDENCE.md).

Seconds, segments and operations for each way of sampling:

| Policy | Train grade 0 | Train grade 1 | Train grade 2 | Val grade 0 | Val grade 1 | Val grade 2 |
| --- | --- | --- | --- | --- | --- | --- |
| **A. Every second** (the built candidate) | 1,057 / 30 / 9 | 4,928 / 91 / 36 | 894 / 29 / 20 | 202 / 6 / 2 | 1,087 / 15 / 8 | 392 / 10 / 6 |
| B. Cut 1 s from each end | 997 / 30 / 9 | 4,746 / 91 / 36 | 836 / 29 / 20 | 190 / 6 / 2 | 1,057 / 15 / 8 | 372 / 10 / 6 |
| C. Cut 2 s from each end | 937 / 29 / 9 | 4,564 / 90 / 36 | 778 / 29 / 20 | 178 / 6 / 2 | 1,027 / 15 / 8 | 352 / 9 / 6 |
| D. At most 16 per segment | 415 / 30 / 9 | 1,295 / 91 / 36 | 388 / 29 / 20 | 74 / 6 / 2 | 226 / 15 / 8 | 134 / 10 / 6 |
| E. One per segment | 30 / 30 / 9 | 91 / 91 / 36 | 29 / 29 / 20 | 6 / 6 / 2 | 15 / 15 / 8 | 10 / 10 / 6 |

**Recommendation** · Accept A as the label file. In training, draw segments evenly and take a random second inside each. That gives each segment the same weight, as in E, and still uses every second over time: the longest grade 1 segment lasts 577 s and would otherwise outweigh dozens of short ones. Score validation by segment and by operation, never by second alone.

**Image quality is not the limit here.** Of 6,879 training seconds, 27 have a poor or missing view. Trimming or filtering images removes little noise. The doubt is in the grade itself.

**What stays weak whatever is chosen**

- Validation grade 0 comes from two operations. A score for it will be unstable. Do not move operations between splits to repair this.
- Of the 43 training operations with an explicit grade, 25 have more than one grade, so the recording alone does not give the answer. The other 18 have one grade.
- Grade 0 can mean "not achieved" or "not visible". The source does not separate them.

**To accept** · Yosef fills in the record in the [V1 contract](DATA_CONTRACT_v1.md#weak-label-candidate). Its two digests are in `manifests/v1.1-rc1/weak_summary.json`. The data team then runs `scripts/activate_two_structures.py` with that record. It builds V1.1 and the CVS task of V2.1 in a new folder, with 6,879 training and 1,681 validation seconds, and it stops if any other task changes by a byte. The step was tested on made-up data only.
**To reject** · Do nothing. The candidate stays inactive and the code refuses it.

## The 96 segments under review

The review list has 88 training segments (59 overlapping, 23 in recordings with a clock error, 6 under three seconds) and 8 validation segments (7 overlapping, 1 short), from 21 recordings.

| Option for overlaps | Train grade 0 | Train grade 1 | Train grade 2 | Val grade 1 | Val grade 2 |
| --- | --- | --- | --- | --- | --- |
| **Keep them out** (now) | 0 | 0 | 0 | 0 | 0 |
| Leave out only the seconds with different grades | +227 s, 2 segments | +848 s, 19 segments | +74 s, 4 segments | +261 s, 3 segments | +11 s, 1 segment |
| Leave out every contested second | +218 s, 2 segments | +798 s, 15 segments | +74 s, 4 segments | +261 s, 3 segments | +11 s, 1 segment |

**Recommendation** · Keep them out of the first baseline. In 485 training seconds the published file gives two different grades for the same moment, and a rule cannot say which one is right. A qualified reviewer can use the private review package later.

**Action** · None now. If a reviewer is found, the package (88 training, 8 validation) is ready. It hides the published grade and the recording name, and it has no answers yet. An answer changes nothing until Yosef records how answers are used.

## OD-02: joint training

**Phase, tools and action can share one model without any time shift.** All three were labelled on the same Cholec80 recordings and point to the same cached images. The only open point is scope: the current policy holds every joint run until the owner opens it.

**Triplets need a decision.** They were labelled on CholecT50 images. Measured on 28 training recordings, the CholecT50 image is the Cholec80 frame two frames later in 26 recordings and one frame earlier in 2. That is 80 ms at most. Two facts limit its use:

- The policy asks for training recordings that were never probed before. None are left under its rules, because every candidate was opened in an earlier probe. So this measurement is exploratory and cannot serve as the confirmation that the policy describes.
- Validation and test recordings were not calibrated on purpose. Two were opened by mistake. See the [exposure log](EXPOSURE_LOG.md).

| Option | Effect | Risk |
| --- | --- | --- |
| **A. Joint phase, tools and action. Triplets as a separate task on CholecT50 images** | 48 training operations, no shift | None from timing |
| B. One model that alternates batches, each task on its own images | Triplets included, no shift | The model may learn which dataset it sees |
| C. Use the measured shift per recording | One frame carries all labels | Needs a new policy. No general shift is allowed, because two recordings differ |

**Recommendation** · A now. B when the single tasks work. C is not needed for training.

**To accept A** · Yosef writes it in [issue #23](https://github.com/YosefShabaan/surgcoach/issues/23). The model team then opens the three tasks with `open_task` and draws from each in turn. They share the same images, so no new data is needed. Until then the joint loader stays closed.

## Five extra CholecT50 recordings

| Measure | Now | With the five |
| --- | ---: | ---: |
| Training samples | 51,813 | 59,628 |
| Training recordings | 28 | 33 |
| Classes with any training sample | 92 | 96 |
| Classes in fewer than three recordings | 36 | 33 |

They add classes 31, 54, 55 and 72. Classes 5, 9, 11, 33, 40, 46 and 48 reach three recordings. Their mix of classes differs clearly from the current one: a distance of 0.39 on a scale from 0 to 1, against 0.11 between training and validation.

**Recommendation** · Train the baseline without them. Then add them in a second run and compare both on the same validation set. They come from other operations and have no Cholec80 labels, so they can only serve the triplet task. The loader refuses them unless `extra_recordings` is switched on.

**Action** · None for the baseline. For the second run, the data team rebuilds the triplet table with `--extra-recordings` as a new version.

## S51: independent repeat

**Meaning** · A person who did not build the files repeats the build and compares nine digests.
**Evidence** · 9 of 9 match in our own check. An AI agent did the work and the check, so it cannot sign.
**Risk of waiting** · It does not block training. It does block the claim that the release was independently reproduced.

## Log

Add a row for each new decision. Do not rewrite old ones.

| ID · 22 Dec 2026 | Decision | Evidence and reason | Reopen when | Owner |
| --- | --- | --- | --- | --- |
| D01 | Retain the frozen surgery split and whole-operation holds. | Two excess phase rows and uncertain transitions do not prove identity or timing. | Independent source correction and an audited mapping exist. | AI1 + SW1 |
| D02 | Separate explicit zero, all-zero skipped, unknown, background and overlapping coverage. | Prior analysis found 601 contested training background seconds across 13 operations, including 200 inside positive coverage. | Only a new, audited release may change eligible targets. | AI1 |
| D03 | Keep all real approval inputs disabled. | A synthetic check accepted conflicting or stale decisions. [R11](https://github.com/YosefShabaan/surgcoach/issues/9) must fail closed. | Verified input binding, independent review and explicit use decisions exist. | AI1 + AI3 |
| D04 | Defer choosing the 1 FPS end convention. | 74 anchors differ across 12 proposed review segments. No visual adjudication yet. | The reviewer resolves the policy and affected rows are recounted. | Independent reviewer |
| D05 | Do not calibrate a global shift. | Eligible independent training cohort is empty after exposure exclusions. | Independent training evidence or an authoritative map is verified. | AI3 + SW1 |
| D06 | Preserve the retrieval origin gate. | No permitted evidence in the historical QA-only evaluation. Abstention cannot establish usefulness. | Real independent prior evidence supports a controlled comparison. | AI3 + SW2 |
| D07 | Use GitHub for public engineering state and issues. Keep sensitive project records private. | The original checkpoint included personal storage links. The current public copy is an aggregate summary. Historical commits are unchanged. | Review publication scope before sharing additional material. | Project lead |

- D08 · The team verified the 80-row decode ledger. SW1 should revisit it if the source or evidence changes. The real cache test remains independent.
- D09 · AI3 owns the SSG-VQA count correction. The original total includes 2,780 blanks already excluded from V3.0. Reopen only if a different source version or filtering rule changes the denominator.
- D10 · AI1 tracks 32 distinct work items. Add native-source parity before M05 and verify the QA input path before X03. CholeCANE and SurgViVQA require separate external protocols. These changes do not block V1.

- D11 · Use [the Antigravity guide](archive/ANTIGRAVITY.md#model-setup) for engineering model selection. Separate planning, execution and technical review so a second conversation can check high-risk changes. The project lead can change the pairing if access, quota or the task changes. This decision leaves the data gates and predictor comparison intact.
- D12 · 22 December 2026 · The project lead chose continuous work within the agreed data plan. Follow [the execution policy](archive/AUTONOMOUS_EXECUTION.md) without task or PR quotas. Keep existing split, test, authorization, independent review and release requirements. This decision covers workflow only.
- D13 · 25 December 2026 · Engineering decision, open to change by the lead · The model team gets its own package without test, held or quarantined recordings. Its file list is trusted only from Git. Reason: the earlier copy tool accepted extra files and kept old ones.
- D14 · 25 December 2026 · Engineering decision, open to change by the lead · One status page, one release guide and one decision page replace nineteen overlapping ones. The old pages are in [the archive](archive/README.md).
- D15 · 25 December 2026 · Engineering decision, open to change by the lead · Removed because their job is done or another check covers it: the K01 run-card tool, the V3 baseline audit, the old copy tool and the large reproducibility script. Its guarantees are now tests, and `scripts/check_s51.py` does the S51 comparison. All of it stays in the Git history.
- D16 · 25 December 2026 · Engineering decision, open to change by the lead · The README and the notebooks use one fixed code revision instead of a branch. Reason: a branch can change after the data was checked.

A new finding pauses only the work it affects. If a source or its timing changes, rebuild into a new folder and count again.
