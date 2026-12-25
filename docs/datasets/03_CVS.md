# 03 · Cholec80-CVS

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../PROJECT_STATUS.md)

**Readiness** · P0 · Zero real rows approved for training or evaluation.

**Purpose** · Provide an ordinal Two Structures grade at segment level. Preserve the Cystic Plate and Hepatocystic Triangle observations without projecting a segment score onto every image.

## Inputs and evidence

The original workbook has 572 segments. Retain source digest, sheet and row, operation, raw clock fields, criteria, total, segment ID, bounds and decision provenance. Keep human review records separate from model inputs.

**Evidence trail** · Notebook 03, sections 05–10, the source ledger, the V1.1 candidate summary and the independent queue reconciliation. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Ledger | 572 = 5 invalid clocks + 76 overlaps + 3 surgery holds + 206 all-zero skipped + 42 explicit criterion zeros + 240 positive criterion grades. | 84 held, 206 skipped and 282 pending across 67 operations. |
| Conflicts | 2,092 contested seconds in the candidate ledger, 561 with grade disagreement. | A separate source-position audit found 6,632 disputed frame positions in a major conflict. Do not add frames and seconds together. |
| Historical leakage | 601 of 6,143 training background seconds were inside held overlaps. 200 also intersected a positive source segment. | All 601 left background in the local candidate. V2.1 masks their CVS target. |
| Zero provenance | 38,099 of 40,057 historical train explicit zeros came from skipped all-zero source rows. | Observation only. An explicit criterion zero with another positive criterion is a different category. |
| Candidate release | 82,739 original rows minus 2,784 removed plus 1,704 added gives 81,659 rows. | 52,120 train, 11,515 validation and 18,024 test inventory rows. Zero eligible. |

### Counting rules for S54

Three public modules make the counts repeatable. They read no media and take no grade values.

- `source_ledger` gives each workbook row one disposition in a fixed order: invalid, overlap, held, all-zero, pending. Applied to the original workbook on 22 December 2026, this rule reproduced every ledger total above: 5, 76, 3, 206 and 282 pending across 67 operations, with 179 in frozen training. Two rules matter. A zero-length row is invalid. A row that ends outside its recording is also invalid and cannot dispute its neighbours. Ignoring them gives 278 and 175. That run bounded the length of the one affected recording from its tool file. A full run should pass every decoded length.
- `queue_membership` intersects historical proposals with the frozen split and counts every excluded key. It never lists validation or test keys.
- `queue_timing` compares the two endpoint rules. Pass `recording_frames` on a real queue. It also checks that each first clipping frame exists in its recording. A result with `recording_bounds_checked` 0 is not valid for a real queue.

The 146 historical proposals, 14 deferrals and 74 disputed anchors still need the private queue.

## Cleaning decisions and open risks

- Do not reverse a malformed clock, let a later source row win a conflict, infer an annotator ID or overwrite the source. Keep the reversed interval, its 14 timing-context deferrals, 14 conflicting source rows spanning ten ranges in another operation, and isolated endpoint disputes in private ledgers.
- The historical 146 proposals intersect 179 frozen-training candidates at 83. Nine historical proposals are validation, 54 test. Defer 14 of 83 for timing concerns. The resulting 69 candidates cover 20 operations. The other 96 of 179 require an exposure audit before any expansion.
- Observed grades 0/1/2 span 6/46/17 segments from 3/19/12 operations. The parent counts overlap. The legacy span covers 65,082 frames, roughly 43 minutes of continuous playback before adjudication.
- Use zero-based inclusive start and exclusive stop. Workbook end-inclusive sampling gives 2,732 anchors. Stopping before first clipping/cutting gives 2,658. A qualified reviewer must adjudicate the 74-anchor difference in 12 segments. Never feed future phase labels into replay.
- The [candidate approval reader](../archive/REVIEW_BASELINE.md) accepted boolean-only, contradictory and stale-source synthetic decisions with unknown visibility. Keep it disabled for real supervision.

## Prepared review tools

Tested on synthetic rows. They prepare and count human decisions and make none.

- `surgcoach.research.review_support` selects the six-segment pilot, writes forms without grade or operation, compares two reviews and measures support per grade. Set the minimum number of operations before looking at the count. Keep the linkage private.
- `surgcoach.research.build_check` compares two clean builds by bytes. `trace_supervision` gives each supervised row one status against approved and blocked intervals. A release may hold only `traced` and `background` rows. Test rows are always a problem. Background counts only inside an interval that names an approved policy. None exists, so every background row is now unauthorized.

The current V1 manifest names its label origin `source_type` with other values. K04 must write an explicit `label_source` column, `reviewed_segment` or `background`. Do not rename the old column.

## Remaining work and dependencies

- [ ] [S53 #6](https://github.com/YosefShabaan/surgcoach/issues/6) · Appoint an independent qualified reviewer and an adjudicator or preserve the hold.
- [ ] [S54 #7](https://github.com/YosefShabaan/surgcoach/issues/7) · Rebuild the restricted queue and compare source, phase and release keys by digest.
- [ ] [R11 #9](https://github.com/YosefShabaan/surgcoach/issues/9) · Require a trusted decision, reviewer, protocol, date, visibility, source, parent, bounds, split and authorized use. Reject invalid rows before output.
- [ ] [R12 #10](https://github.com/YosefShabaan/surgcoach/issues/10) · Pilot six segments across six operations, two of each observed grade and two affected endpoints. Blind the initial assessment.
- [ ] [R13 #11](https://github.com/YosefShabaan/surgcoach/issues/11) · Review 63 more after policy freeze. Route disagreement to adjudication or hold. Revisit earlier decisions after a rule change.
- [ ] [R14 #12](https://github.com/YosefShabaan/surgcoach/issues/12) · Measure per-operation class support and leave-one-surgery-out sensitivity.
- [ ] [R15 #13](https://github.com/YosefShabaan/surgcoach/issues/13) · Apply the frozen rule to a distinct permitted validation queue.
- [ ] [K04 #17](https://github.com/YosefShabaan/surgcoach/issues/17) · Build twice in fresh destinations. Compare digests, masks, provenance and counts.
- [ ] [K05 #18](https://github.com/YosefShabaan/surgcoach/issues/18) · Record a scoped decision for the first trial. Keep test sealed.

The [S51 and S53 evidence review](../archive/research/S51_S53_EVIDENCE.md) proposes a narrower human review and a source-based endpoint. It awaits the project lead's decision and changes no gate.

## Validation and definition of done

- Reject conflicting, incomplete, wrong-digest, out-of-range and wrong-use inputs. A synthetic approved control may activate only its authorized split. No decision must mean no supervision.
- Reconcile all dispositions. Require zero unauthorized loss rows, zero held background re-entry, explicit unassessable images and a defensible evaluation denominator.

**Release decision** · No automatic approval. If a class disappears or coverage is insufficient, document a hold and expand only within permitted training operations.

**Next action** · AI1 and AI3 with the independent reviewer — Arrange reviewer capacity and design the rejection matrix before passing real decisions.
