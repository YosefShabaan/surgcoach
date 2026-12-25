# Data decisions that need a person

> **Archived 25 December 2026.** History, not instructions. See [the status page](../PROJECT_STATUS.md).

24 December 2026 · [Data release](../DATA_RELEASE.md) · [Data quality](../DATA_QUALITY.md) · Aggregate counts only. Nothing here is approved.

Each decision has measured options. The recommendation is an engineering proposal, not a clinical opinion.

| # | Decision | Who | Opens |
| --- | --- | --- | --- |
| 1 | Accept or reject the Two Structures weak labels (S53) | Yosef | V1.1 training and the CVS task of V2.1 |
| 2 | How the overlapping and short segments are handled (S53) | Yosef, then a qualified reviewer | Up to 96 more segments |
| 3 | Scope of joint training (OD-02) | Yosef | One model for several tasks |
| 4 | The five extra CholecT50 recordings | Yosef | 7,815 more triplet samples |
| 5 | Run card and shared place of the cache (K02) | SW1 | The first training run |
| 6 | Independent repeat of the digests (S51) | A person who did not build the files | Closing S51 |
| 7 | Merge order of the open pull requests | Yosef | One main branch for the model team |

## 1. Two Structures weak labels (S53)

**Question** · May the published segment grades be used as weak labels for training and validation, without a new clinical review?

**What the labels are** · Surgeons and residents graded segments, not frames. Every second takes the grade of its segment. No agreement figure was published. A second published rating of the same training recordings agrees only moderately. Sources and limits: [S51 and S53 evidence](research/S51_S53_EVIDENCE.md).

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

**To accept** · Yosef writes the record described in the [V1 contract](../DATA_CONTRACT_v1.md#weak-label-candidate). Its two digests are in the private `weak_summary.json` and in `manifests/v1.1-rc1/weak_summary.json`. **To reject** · Do nothing. The candidate stays inactive and the code refuses it.

## 2. Overlapping and short segments (S53)

The review list has 88 training segments (59 overlapping, 23 in recordings with a clock error, 6 under three seconds) and 8 validation segments (7 overlapping, 1 short), from 21 recordings.

| Option for overlaps | Train grade 0 | Train grade 1 | Train grade 2 | Val grade 1 | Val grade 2 |
| --- | --- | --- | --- | --- | --- |
| **Keep them out** (now) | 0 | 0 | 0 | 0 | 0 |
| Leave out only the seconds with different grades | +227 s, 2 segments | +848 s, 19 segments | +74 s, 4 segments | +261 s, 3 segments | +11 s, 1 segment |
| Leave out every contested second | +218 s, 2 segments | +798 s, 15 segments | +74 s, 4 segments | +261 s, 3 segments | +11 s, 1 segment |

**Recommendation** · Keep them out of the first baseline. In 485 training seconds the published file gives two different grades for the same moment, and a rule cannot say which one is right. A qualified reviewer can use the private review package. It hides the published grade and the recording name.

**The review package is ready and has no answers in it.** An answer changes nothing until Yosef records how answers are used.

## 3. Joint training (OD-02)

**Phase, tools and action can share one model without any time shift.** All three were labelled on the same Cholec80 recordings and point to the same cached images. The only open point is scope: the current policy holds every joint run until the owner opens it.

**Triplets need a decision.** They were labelled on CholecT50 images. Measured on 28 training recordings, the CholecT50 image is the Cholec80 frame two frames later in 26 recordings and one frame earlier in 2. That is 80 ms at most. Two facts limit its use:

- The policy asks for training recordings that were never probed before. None are left under its rules, because every candidate was opened in an earlier probe. So this measurement is exploratory and cannot serve as the confirmation that the policy describes.
- Validation and test recordings were not calibrated on purpose. Two were opened by mistake. See the [exposure log](../EXPOSURE_LOG.md).

| Option | Effect | Risk |
| --- | --- | --- |
| **A. Joint phase, tools and action. Triplets as a separate task on CholecT50 images** | 48 training operations, no shift | None from timing |
| B. One model that alternates batches, each task on its own images | Triplets included, no shift | The model may learn which dataset it sees |
| C. Use the measured shift per recording | One frame carries all labels | Needs a new policy. No general shift is allowed, because two recordings differ |

**Recommendation** · A now. B when the single tasks work. C is not needed for training.

## 4. Five extra CholecT50 recordings

| Measure | Now | With the five |
| --- | ---: | ---: |
| Training samples | 51,813 | 59,628 |
| Training recordings | 28 | 33 |
| Classes with any training sample | 92 | 96 |
| Classes in fewer than three recordings | 36 | 33 |

They add classes 31, 54, 55 and 72. Classes 5, 9, 11, 33, 40, 46 and 48 reach three recordings. Their mix of classes differs clearly from the current one: a distance of 0.39 on a scale from 0 to 1, against 0.11 between training and validation.

**Recommendation** · Train the baseline without them. Then add them in a second run and compare both on the same validation set. They come from other operations and have no Cholec80 labels, so they can only serve the triplet task. The loader refuses them unless `extra_recordings` is switched on.

## 5. Run card (K02)

SW1 records where the team keeps the release folder, who may read it and which machine runs the first baseline. Sizes and commands: [Data release](../DATA_RELEASE.md#storage-and-time).

## 6. Independent repeat (S51)

[The S51 page](../S51_EVIDENCE.md) has the commands, the expected digests and an empty record to fill in. An AI agent built and checked the files, so it cannot sign.

## 7. Merge order

1. #40 to #52 and #54 to #56, after their reviews.
2. #58 (V1.1). It replaces the test that #53 repairs, so #53 can then be closed by its owner.
3. #59 (V2.1), which is stacked on #58.

Nothing was merged by the data work.
