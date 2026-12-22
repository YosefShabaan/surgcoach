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

## Cleaning decisions and open risks

- A listed target can still have incomplete history. Do not turn missing history into a missing action or repeat later frames.
- For the 81 interval-only keys preserve the original gap and leave action supervision inactive. A source clarification requires a new revision and reconciliation.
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
