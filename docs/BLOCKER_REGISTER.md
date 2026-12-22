# Blocker register

22 December 2026 · [Policy and state definitions](AUTONOMOUS_EXECUTION.md#task-states) · [Task register](DATA_PLAN.md#task-register)

States below were assessed from the public repository and issues at `a7b676b`. The private workspace was not inspected. Dependencies in the data plan are unchanged. The last column is what can start without waiting.

## Blocked V1 work

| Task | State | Blocker and evidence | Investigation and proposed resolution | Role · decision | Can continue now |
| --- | --- | --- | --- | --- | --- |
| S51 | WAITING_FOR_ACCESS | Five private inputs and the V1.1 and V2.1 outputs were never checked in a public session. The public part was rerun: 31 passes and the known workbook failure. | Hash comparison needs no human judgment. Let a script in the private workspace compare the digests. Report this as internal automated verification. An independent operator is needed only for the claim of independent verification. | SW1 · Accept the split between the two claims | Digest checking tool, evidence checklist |
| S52 | BLOCKED_BY_DEPENDENCY | Follows S51. Agreements are private. | Public licence terms can be collected without private access. Confirming the team's own agreements needs a person. | AI1 · None yet | Public licence table per source |
| S53 | WAITING_FOR_OWNER_DECISION | No reviewer is appointed. | The protocol asks for new review of segments that surgeons already graded. Decide first whether that is required. Research the original publication before recruiting. | AI3 · Which label policy to use | Evidence note, review tool, anonymized queue format |
| S54 | WAITING_FOR_ACCESS | The review queue is private. | The counting rules can be written and tested on synthetic rows, then run once in the private workspace. | SW1 · None | Reconciliation script and tests |
| S55 | WAITING_FOR_ACCESS | Candidate worktrees A, B and C are private. | Routes are already documented in the [engineering review](REVIEW_BASELINE.md#integration-routes). | AI1 · Merge decisions | Review checklist per route |
| R11 real use | BLOCKED_BY_DEPENDENCY | S52, S53 and S54. | Separate the contract from its use. The validator and rejection tests need only synthetic decisions. | AI1 · Accept the contract | Contract module and synthetic rejection matrix |
| R12, R13 | WAITING_FOR_EXPERT_REVIEW | Clinical judgment. Scope depends on the S53 decision. | Reduce the queue to ambiguous and conflicting segments if the owner accepts that policy. | Qualified reviewer | Review form and aggregate agreement script |
| R14, R15, K04, K05 | BLOCKED_BY_DEPENDENCY | Need accepted labels, a real cache and release decisions. | None until the inputs exist. | AI3, AI1 · K05 is an owner decision | Support and build-comparison scripts on synthetic rows |
| K02 | WAITING_FOR_ACCESS | Real recording and authorization. | K01 defines the exact read. | SW1 · Approve the run card | None beyond K01 |

## Ready now

| Priority | Task | First deliverable |
| --- | --- | --- |
| 1 | S51 tooling | Digest comparison script that prints aggregate results only |
| 2 | S53 research | Whether new human review is required, with options and a recommendation |
| 3 | R11 contract | Synthetic validator that rejects incomplete, conflicting, stale and held decisions |
| 4 | K01 | Run card for one training recording with read volume and destination |
| 5 | K03 synthetic part | Offline and replay parity on numbered frames |
| 6 | M04 | Independent task masks and empty losses on synthetic batches |
| 7 | X05 | Grouped split proposal for SLAM by parent, separate from the frozen split |
| 8 | M08 | CholeCANE external evaluation protocol |
| 9 | X01, X02 synthetic part, X04 plan, X06 synthetic part | Provenance audit, isolation tests and input pipeline fixtures |

## Other work

| State | Tasks | Reason |
| --- | --- | --- |
| RESEARCH_REQUIRED | M01, M02, M06 | Compare published partitions and seek an independent timing source. Conclusions need authorized rows. |
| WAITING_FOR_ACCESS | X04 overlays, X09 | Need source images or the full motion archives. |
| BLOCKED_BY_DEPENDENCY | M03, M05, M07, X03, X07, X08 | See the data plan. Synthetic fixtures may be prepared. |

Update a row when evidence changes. Remove it when the task is COMPLETED.
