# 04 · Cross-CholeAct

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../SPRINT_CURRENT.md)

**Readiness** · P1 · Native action lists and history audited. Cross-source timing remains provisional.

**Purpose** · Recognize seven action classes at listed times and distinguish missing context from a missing target.

## Inputs and evidence

Retain native sequence, second, category, interval and partition. Preserve both the explicit action lists and the interval descriptions. External CholeCANE media have a [separate review](05_CholeCANE.md).

**Evidence trail** · Notebook 04, sections 05, 08 and 09, and V2.1 action-history counts. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Native list | 72,686 listed seconds, 995 in held operations and 71,691 outside those holds. | A candidate second × 25 join exists. This does not verify the visual moment. |
| Historical partitions | 42 operation-level disagreements with the Cholec80 reference, affecting 40,389 nonheld candidate rows. | Do not concatenate native training partitions. |
| Missing seconds | 81 internal missing keys across seven intervals and six operations. 41 Clutching and 40 Gauze_wiping. | No label was imputed. Both sides of each gap contain listed keys. |
| History | 72,512 complete three-step histories, 160 incomplete starts and 14 affected after gaps. 71,381 complete sixteen-step histories. | Count consecutive keys rather than neighboring list positions. |

## Checks on the real action table, 23 December 2026

These counts were recomputed from the full authorized table. No label was changed.

| Check | Result | Meaning |
| --- | --- | --- |
| The 81 missing seconds | All 81 are annotated: 41 Clutching and 40 Gauze_wiping. | The source leaves these classes out of its benchmark list. No label was lost. `gap_reasons` reports the class and gives no target. |
| Label history, 16 steps | 1,305 of 72,686 windows are incomplete. | This matters only to a model that reads earlier action labels. |
| Image history, 16 steps | 46 windows are incomplete, all at the start of a recording. | An image exists before the first listed action and inside a gap. This assumes a complete one-second cache. |
| Label numbers | The split files use 0, 1, 2, 3, 5, 6 and 7. The authors' script uses 0 to 6. | Join on number and name together. The V2.0 builder does so. |
| Support in frozen training | Dissecting 28,422, Idle 6,785, Exposing 4,228, Clipping_Unclipping 3,416, Cutting 1,498, Suctioning_Irrigating 700 and Coagulating 594 seconds. | Suctioning_Irrigating occurs in only 15 operations. Report classes separately. |

Do not remove an image window because an earlier second has no listed action. Keep two masks: one for past frames and one for past labels.

## Cleaning decisions and open risks

- A listed target can still have incomplete history. Do not turn missing history into a missing action or repeat later frames.
- For the 81 interval-only keys preserve the original gap and leave action supervision inactive. The reason is now known, see above. Training on these two classes would need a new class list and an owner decision.
- The seven sampled external clips are not evidence of alignment to the internal Cholec80 clock.

## Remaining work and dependencies

- [ ] [M01 #19](https://github.com/YosefShabaan/surgcoach/issues/19) · Resolve parent identity and record partition conflicts before using any row.
- [ ] [M02 #20](https://github.com/YosefShabaan/surgcoach/issues/20) · Document a permitted independent timing source.
- [ ] [M03 #21](https://github.com/YosefShabaan/surgcoach/issues/21) · Check native media timing against availability before any join. Reject ambiguous or late frames.
- [ ] [M04 #22](https://github.com/YosefShabaan/surgcoach/issues/22) · Test separate target and history masks and an entirely inactive action batch.
- [ ] [M07 #31](https://github.com/YosefShabaan/surgcoach/issues/31) · Reconcile real authorized action windows against the native list and loader cutoffs.
- [ ] [M05 #23](https://github.com/YosefShabaan/surgcoach/issues/23) · Recheck the joint candidate only after source parity and calibration gates.

## Validation and definition of done

- Reproduce 72,512 + 160 + 14 = 72,686. All 81 missing keys must remain outside action loss. Check native keys before and after a gap and the first key of an operation.
- Change later observations in a synthetic sequence. Earlier history, masks and permitted targets must be unchanged.

**Release decision** · Require source-specific eligibility, a real loader parity report and separately verified alignment before cross-source supervision.

**Next action** · AI2 with SW1 — Prepare boundary and gap controls for the independent loader test.
