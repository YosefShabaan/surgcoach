# Published partitions against the frozen split

> **Archived 25 December 2026.** A study, not an approved rule. See [the status page](../../PROJECT_STATUS.md).

23 December 2026 · [M01 #19](https://github.com/YosefShabaan/surgcoach/issues/19) · [M02 #20](https://github.com/YosefShabaan/surgcoach/issues/20) · [M06 #30](https://github.com/YosefShabaan/surgcoach/issues/30) · Research only. No split, mapping or hold changed.

## What matters first

- **Every published training partition contains our held-out recordings.** The frozen split must replace the native one for every source.
- **A pretrained model carries the same leak.** A model trained on a published partition may have seen 12 to 22 of our 30 validation and test recordings. Record the training recordings of any pretrained weights before using them.
- **The five extra CholecT50 recordings are not Cholec80 recordings.** The authors publish a separate identity for each.
- **No published source found here gives the frame offset that M02 needs.** Joint timing stays on hold.

## Comparison

The frozen split has 50 training, 14 validation and 16 test recordings.

| Native partition | Shared recordings | Same partition | In native training but held out here | Held out there but in our training |
| --- | ---: | ---: | ---: | ---: |
| Cholec80, author file | 80 | 35 | 15 | 25 |
| CholecT50, standard | 45 | 21 | 12 | 10 |
| CholecT50, challenge | 45 | 29 | 13 | 2 |
| Cross-CholeAct | 80 | 37 | 22 (13 validation, 9 test) | 17 |

The Cross-CholeAct row comes from the real action table. The 43 recordings that disagree hold 43,766 of its 72,686 listed seconds. The [source guide](../../datasets/04_CrossCholeAct.md) reports 42 recordings and 40,389 seconds, because it compares with an older Cholec80 reference and leaves out the held recordings. The two counts answer different questions.

Reproduce the first two rows with `scripts/compare_published_splits.py` and the authors' [overlap repository](https://github.com/CAMMA-public/camma_dataset_overlaps). The challenge partition is in the [CholecT50 loader](https://github.com/CAMMA-public/cholect50/blob/master/dataloader_pth.py).

## Identity of the extra recordings

The overlap repository maps 120 recording numbers to 120 different source identities. Numbers 1 to 80 are Cholec80. The five extra CholecT50 numbers 92, 96, 103, 110 and 111 have identities that none of the 80 share. The CholecT50 documentation also says that video numbers are consistent across these datasets.

This answers the recording question. It does not prove that two recordings show different patients, and the file does not say so.

| Extra recordings | Overlap with Endoscapes |
| --- | --- |
| 96, 110 | In its training partition |
| 103 | In its validation partition |
| 92, 111 | None |

**Proposal for the owner** · Accept these five as separate recordings for a single-source triplet study. Keep them out of joint use. They account for 7,815 candidate rows that the [source guide](../../datasets/02_CholecT50.md) lists as identity-unverified.

## Other overlaps to record

- Endoscapes shares six recordings with Cholec80. In the frozen split, three are in training, one in validation and two in test. All three held-out ones are in the Endoscapes training or validation partition. Weights trained on Endoscapes are therefore not clean for our evaluation.
- The authors advise leaving out the Strasbourg part of M2CAI, because it repeats Cholec80 test recordings.

## Timing

The CholecT50 documentation says that images were extracted in sequence at 1 FPS. It gives no start offset and no frame rule. The [CholecInstanceSeg paper](https://arxiv.org/abs/2406.16039) reports that Cholec80 and CholecT50 were extracted with different methods. That agrees with the two offsets that the team saw earlier. It supports the hold and gives no correction.

Single-source work does not depend on M02 and can continue. See M04, M06, M07 and M08.

## Rule to add to the exposure register

For each pretrained backbone or teacher, store the source, the training recordings and the count that falls in our validation and test splits. If the list is unknown, call the result exposed. General image weights such as ImageNet have no known overlap.
