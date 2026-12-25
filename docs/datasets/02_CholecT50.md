# 02 · CholecT50

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../PROJECT_STATUS.md)

**Readiness** · P1 · Full image inventory verified. Cross-source training blocked.

**Purpose** · Train and evaluate multi-label instrument, verb and target triplets where source membership, timing and target availability are confirmed.

## Inputs and evidence

Keep Full and Challenge archives separate. Each entry has a release, native recording, frame key, PNG and zero or more annotated triplet instances. Retain instance multiplicity when a class vector is derived.

**Evidence trail** · Notebook 02, sections 08–12, Full and Challenge comparisons, and the V2.1 candidate summary. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Full images | 100,863/100,863 PNGs decoded across 50 sequences. 100 observed classes. | No missing or failed expected image keys in the saved pass. |
| Assignments | 89,802 assigned, including 54,130 multi-label. 11,061 unassigned in 1,158 runs. | Preserve the 395 additional same-class instances over 368 keys. |
| Black images | 2,895 fully black. Of those, 68 had labels and 2,827 were unassigned. | Keep original labels, disable visual supervision. The 89,734 assigned nonblack images still need eligibility checks. |
| Windows | 89,612 nonblack three-key windows with assigned endpoint. 87,513 with all three assigned. | Use the appropriate mask for the task. |
| Challenge media | 1,318 decoded images across five sequences. 1,128 labelled keys plus 95 extra numeric images and 95 duplicate copies. | The copies matched their plain counterparts byte for byte. No duplicate training targets. |
| Challenge labels | 786 equal pairs and 342 strict subsets of Full out of 1,128. Full has one extra triplet on 334 keys and two on eight. | 187 multi-label Challenge keys. Key agreement alone does not prove pixel alignment. |

## Cleaning decisions and open risks

- Of 45 candidate shared recordings, 44 counts agree. One sequence has 1,837 keys versus 1,835 on the candidate clock. A 50-frame span difference survives a constant offset. Quarantine the whole sequence including the two labelled nonblack tail keys.
- The five extra identities account for 10,374 source keys. Removing 1,042 black and 1,517 unassigned keys in the extra subset leaves 7,815 identity-unverified candidate records. No joint use.
- **Update, 23 December 2026** · The dataset authors publish a separate source identity for each of the five extra recordings. None belongs to Cholec80. See [published partitions](../archive/research/PUBLISHED_PARTITIONS.md). Admission still needs an owner decision.
- The V2.1 candidate masks 1,717 black shared rows including the 68 observed labels. Another 136 black frames belong to the quarantined sequence. These counts reconcile with the 1,042 excluded extra black frames.
- Earlier limited timing probes found two different offsets. Keep the historical recordings outside new calibration and see the [integration policy](DATA_INTEGRATION.md).

## Remaining work and dependencies

- [ ] [M01 #19](https://github.com/YosefShabaan/surgcoach/issues/19) · Require documented parent identity and duration before admitting a disputed sequence.
- [ ] [M06 #30](https://github.com/YosefShabaan/surgcoach/issues/30) · Maintain a release-specific evaluation policy. Verify matching media where authorized and check for derivative leakage before training.
- [ ] [M02 #20](https://github.com/YosefShabaan/surgcoach/issues/20) · Find an independent calibration source without reusing the exposed pool.
- [ ] [M03 #21](https://github.com/YosefShabaan/surgcoach/issues/21) · Measure availability per recording and reject drift, ambiguity or future evidence.
- [ ] [M04 #22](https://github.com/YosefShabaan/surgcoach/issues/22) · Test empty labels, multiple instances, black inputs and inactive losses synthetically.
- [ ] [M07 #31](https://github.com/YosefShabaan/surgcoach/issues/31) · Compare a real permitted native-source batch to final targets and masks.

## Validation and definition of done

- Check the Full and Challenge counts independently, then verify the exact set relation on paired keys. Do not infer why targets differ.
- Verify 100-class encoding, black-frame masking, no invented negatives and no division by zero. Compare the common endpoint across window lengths.

**Release decision** · Use a single-source subset only with its own evidence. Joint eligibility additionally requires verified identity, timing and split agreement. Challenge results remain separate.

**Next action** · AI1 with SW1 and AI3 — Review the disputed mapping and record the two-release policy.
