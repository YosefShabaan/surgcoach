# Blocker register

23 December 2026 · [Policy and state definitions](AUTONOMOUS_EXECUTION.md#task-states) · [Task register](DATA_PLAN.md#task-register)

Check the live issues, PRs and handoff before starting. The public baseline is `a7b676b`. Private checks remain outstanding. A task can have both a blocked release step and work that can start now.

## Blocked V1 work

| Task | State | Blocker and evidence | Investigation and proposed resolution | Role · decision | Can continue now |
| --- | --- | --- | --- | --- | --- |
| S51 | WAITING_FOR_ACCESS | Five private inputs and the V1.1 and V2.1 outputs were never checked in a public session. The public part was rerun: 31 passes and the known workbook failure. | Hash comparison needs no human judgment. Let a script in the private workspace compare the digests. Report this as internal automated verification. An independent operator is needed only for the claim of independent verification. | SW1 · Accept the split between the two claims | Review #41 and check coverage of all five inputs and both outputs |
| S52 | BLOCKED_BY_DEPENDENCY | Follows S51. Agreements are private. | Public terms are summarized in [#43](https://github.com/YosefShabaan/surgcoach/pull/43). Two VQA repositories hold no licence file. Confirming the team's own agreements needs a person. | AI1 · Who contacts the authors | Private register template |
| S53 | WAITING_FOR_OWNER_DECISION | No reviewer is appointed. | [#41](https://github.com/YosefShabaan/surgcoach/pull/41) now matches the ledger totals and adds a second published rating of the same recordings. Agreement on Two Structures was moderate in training. The rater details are unverified. | AI3 · Which label policy to use | Source verification, review tool, anonymized queue format |
| S54 | WAITING_FOR_ACCESS | The review queue is private. | [#44](https://github.com/YosefShabaan/surgcoach/pull/44) reproduces the 572-row ledger from the public workbook, including 282 pending and 179 in training. The 146 proposals, 14 deferrals and 74 anchors need the private queue. | SW1 · None | Run the three audit modules in the private workspace |
| S55 | WAITING_FOR_ACCESS | Candidate worktrees A, B and C are private. | Routes are already documented in the [engineering review](REVIEW_BASELINE.md#integration-routes). | AI1 · Merge decisions | Review checklist per route |
| R11 real use | BLOCKED_BY_DEPENDENCY | S52, S53 and S54. | The contract and rejection matrix are in [#42](https://github.com/YosefShabaan/surgcoach/pull/42). They are not connected to a builder. | AI1 · Accept the contract | Review #42 |
| R12, R13 | WAITING_FOR_EXPERT_REVIEW | Clinical judgment. Scope depends on the S53 decision. | Reduce the queue to ambiguous and conflicting segments if the owner accepts that policy. | Qualified reviewer | Review form and aggregate agreement script |
| R14, R15, K04, K05 | BLOCKED_BY_DEPENDENCY | Need accepted labels, a real cache and release decisions. | None until the inputs exist. | AI3, AI1 · K05 is an owner decision | Support and build-comparison scripts on synthetic rows |
| K02 | WAITING_FOR_ACCESS | Real recording and authorization. | [#45](https://github.com/YosefShabaan/surgcoach/pull/45) has the run card planner. It blocks a held, untrained or unpermitted recording. | SW1 · Approve the run card | Fill one private card |

## Existing work

- [PR #41](https://github.com/YosefShabaan/surgcoach/pull/41) contains the S51 digest checker (`scripts/verify_digests.py`) and S53 evidence proposal (`docs/research/S51_S53_EVIDENCE.md`). Reuse that work. The checker compares the supplied list, so verify completeness against the pinned inventory separately. This branch adds `scripts/verify_reproducibility.py` to complement `scripts/verify_digests.py` with public manifest parity, 80-surgery synthetic double-build V1/V2 determinism, and 5-part OOXML dual-path checks. No scientific decision has been made.
- [PR #42](https://github.com/YosefShabaan/surgcoach/pull/42) contains the R11 contract and [PR #43](https://github.com/YosefShabaan/surgcoach/pull/43) the S52 public summary (`docs/research/S52_SOURCE_PERMISSIONS.md`).
- Synthetic work under review: [#44](https://github.com/YosefShabaan/surgcoach/pull/44) S54, [#45](https://github.com/YosefShabaan/surgcoach/pull/45) K01 and K03, [#46](https://github.com/YosefShabaan/surgcoach/pull/46) M04, [#47](https://github.com/YosefShabaan/surgcoach/pull/47) X05, [#48](https://github.com/YosefShabaan/surgcoach/pull/48) X01 and X02, [#49](https://github.com/YosefShabaan/surgcoach/pull/49) M08, [#50](https://github.com/YosefShabaan/surgcoach/pull/50) X04, [#51](https://github.com/YosefShabaan/surgcoach/pull/51) R12, R14 and K04 tools. Extend these. Do not write them again.
- Isolated combined-stack check (`#40–#51` on `origin/main` `a7b676b`, Python `3.12.16`): `docs/datasets/03_CVS.md` auto-merges cleanly across `[41, 44, 51]` (3 disjoint hunks); suite reports **`358 passed, 1 inherited failed, 2 skipped, 5 subtests passed`** (`4.80s`; skips: missing `torch`/`torchvision`). Technical review of `#43, #48–#51` found 0 privacy/leakage/invariant violations and only minor/moderate hardening notes (non-blocking); `#43` can also adopt live-verified `Cholec80-CVS` Figshare `CC0` and the multi-way `Cross-CholeAct` license conflict note.

## Ready now

| Priority | Task | First deliverable |
| --- | --- | --- |
| 1 | Review of open work | Review the corrections in #42 and #44 to #51, then #53 (Excel fixture). All of them merge together without conflicts |
| 2 | Exposure register | List the training recordings of any pretrained weights, using the rule in [#54](https://github.com/YosefShabaan/surgcoach/pull/54) |

## Other work

| State | Tasks | Reason |
| --- | --- | --- |
| WAITING_FOR_OWNER_DECISION | M01, M06 | Published partitions are compared in [#54](https://github.com/YosefShabaan/surgcoach/pull/54). AI1 decides whether the five extra CholecT50 recordings enter a single-source study. |
| RESEARCH_REQUIRED | M02 | No published timing source was found. Joint timing stays on hold. |
| WAITING_FOR_ACCESS | X01 audit of the two gallbladder question sets, X04 and X08 on full source records, M08 full clip registry, M07 triplet images, X09 | Tools exist for all but X09. The public SurgViVQA files, the public mask sample and the real action table are already checked. |
| WAITING_FOR_OWNER_DECISION | X06, M08 measures | AI2 chooses the text encoder, with a proposal in [#55](https://github.com/YosefShabaan/surgcoach/pull/55). AI3 accepts the external measures and the causal clip cut. |
| WAITING_FOR_OWNER_DECISION | X02 real use, K04 background, M04 manifest | AI3 and SW2 name the first approved evidence origin. A background policy is needed before any background row counts. AI1 accepts the exclusion ledger for fully masked rows. |
| BLOCKED_BY_DEPENDENCY | M03, M05, X03, X07 | See the data plan. The X07 protocol is drafted in [#55](https://github.com/YosefShabaan/surgcoach/pull/55). |

Update a row when evidence changes. Remove it when the task is COMPLETED.
