# Blocker register

> **Archived 25 December 2026.** History, not instructions. See [the status page](../PROJECT_STATUS.md).

25 December 2026 · [Policy and state definitions](AUTONOMOUS_EXECUTION.md#task-states) · [Task register](DATA_PLAN_1.8.md#task-register)

Check the live issues, PRs and handoff before starting. The public baseline is `a7b676b`. Real-file results are in [Data readiness](DATA_READINESS.md). A task can have both a blocked release step and work that can start now.

## Blocked V1 work

| Task | State | Blocker and evidence | Investigation and proposed resolution | Role · decision | Can continue now |
| --- | --- | --- | --- | --- | --- |
| S51 | WAITING_FOR_OWNER_DECISION | All nine files were hashed locally and match the committed list. [Data readiness](DATA_READINESS.md). | A second person follows [the S51 page](../S51_EVIDENCE.md) and fills in the record. | SW1 · Accept the split between internal and independent verification | Everything except the independent sign-off |
| S52 | BLOCKED_BY_DEPENDENCY | Follows S51. Agreements are private. | Public terms are summarized in [#43](https://github.com/YosefShabaan/surgcoach/pull/43). Two VQA repositories hold no licence file. Confirming the team's own agreements needs a person. | AI1 · Who contacts the authors | Private register template |
| S53 | WAITING_FOR_OWNER_DECISION | No reviewer is appointed. | [#41](https://github.com/YosefShabaan/surgcoach/pull/41) now matches the ledger totals and adds a second published rating of the same recordings. Agreement on Two Structures was moderate in training. The rater details are unverified. The [decision page](DATA_DECISIONS_NEEDED.md#1-two-structures-weak-labels-s53) has the measured options, and a private review package for 96 segments is built. | AI3 · Which label policy to use | Source verification, review tool, anonymized queue format |
| S54 | VERIFIED | The ledger, queue and timing checks ran on the real files and equal every published count. Checked by the author of the tools, not by an independent reviewer. [Data readiness](DATA_READINESS.md). | Review the result with [#44](https://github.com/YosefShabaan/surgcoach/pull/44). | AI1 · Accept S54 | Freeze the queue after S53 |
| S55 | WAITING_FOR_OWNER_DECISION | V1.1 is [#58](https://github.com/YosefShabaan/surgcoach/pull/58) and V2.1 is [#59](https://github.com/YosefShabaan/surgcoach/pull/59), stacked on it. C has three retrieval gaps. [Data readiness](DATA_READINESS.md). | Review V1.1, then V2.1. Fix C before proposing it. | AI1 · Publish the candidate code | Review checklist per route |
| R11 real use | BLOCKED_BY_DEPENDENCY | S52, S53 and S54. | The contract and rejection matrix are in [#42](https://github.com/YosefShabaan/surgcoach/pull/42). They are not connected to a builder. | AI1 · Accept the contract | Review #42 |
| R12, R13 | WAITING_FOR_EXPERT_REVIEW | Clinical judgment. Scope depends on the S53 decision. | Reduce the queue to ambiguous and conflicting segments if the owner accepts that policy. | Qualified reviewer | Review form and aggregate agreement script |
| R14, R15, K04, K05 | BLOCKED_BY_DEPENDENCY | Need accepted labels, a real cache and release decisions. | None until the inputs exist. | AI3, AI1 · K05 is an owner decision | Support and build-comparison scripts on synthetic rows |
| K02 | WAITING_FOR_OWNER_DECISION | All 80 recordings are cached and audited, 184,578 images. Loaders for phase, tools, action, triplets and the inactive V1.1 candidate passed on real images. [Data release](../DATA_RELEASE.md). | Approve the run card and choose where the team keeps the cache. | SW1 · Approve the run card | Prepare the single-task baseline configs |

## Existing work

- [PR #41](https://github.com/YosefShabaan/surgcoach/pull/41) contains the S51 digest checker (`scripts/verify_digests.py`) and S53 evidence proposal (`docs/research/S51_S53_EVIDENCE.md`). Reuse that work. The checker compares the supplied list, so verify completeness against the pinned inventory separately. This branch adds `scripts/verify_reproducibility.py` to complement `scripts/verify_digests.py` with public manifest parity, 80-surgery synthetic double-build V1/V2 determinism, and 5-part OOXML dual-path checks. No scientific decision has been made.
- [PR #42](https://github.com/YosefShabaan/surgcoach/pull/42) contains the R11 contract and [PR #43](https://github.com/YosefShabaan/surgcoach/pull/43) the S52 public summary (`docs/research/S52_SOURCE_PERMISSIONS.md`).
- Synthetic work under review: [#44](https://github.com/YosefShabaan/surgcoach/pull/44) S54, [#45](https://github.com/YosefShabaan/surgcoach/pull/45) K01 and K03, [#46](https://github.com/YosefShabaan/surgcoach/pull/46) M04, [#47](https://github.com/YosefShabaan/surgcoach/pull/47) X05, [#48](https://github.com/YosefShabaan/surgcoach/pull/48) X01 and X02, [#49](https://github.com/YosefShabaan/surgcoach/pull/49) M08, [#50](https://github.com/YosefShabaan/surgcoach/pull/50) X04, [#51](https://github.com/YosefShabaan/surgcoach/pull/51) R12, R14 and K04 tools. Extend these. Do not write them again.
- Isolated combined-stack check (`#40–#51` on `origin/main` `a7b676b`, Python `3.12.16`): `docs/datasets/03_CVS.md` auto-merges cleanly across `[41, 44, 51]` (3 disjoint hunks); suite reports **`358 passed, 1 inherited failed, 2 skipped, 5 subtests passed`** (`4.80s`; skips: missing `torch`/`torchvision`). Technical review of `#43, #48–#51` found 0 privacy/leakage/invariant violations and only minor/moderate hardening notes (non-blocking); `#43` can also adopt live-verified `Cholec80-CVS` Figshare `CC0` and the multi-way `Cross-CholeAct` license conflict note.

## Ready now

| Priority | Task | First deliverable |
| --- | --- | --- |
| 1 | Review of open work | Review #41 to #51. They merge together without conflicts |
| 2 | M01, M02, M06 public part | Compare published partitions and look for an independent timing source |

## Other work

| State | Tasks | Reason |
| --- | --- | --- |
| RESEARCH_REQUIRED | M01, M02, M06 | Compare published partitions and seek an independent timing source. Conclusions need authorized rows. |
| WAITING_FOR_ACCESS | X01 audit, X04 overlays, M08 coverage, X09 | Tools exist for the first three. They need source rows, images or the full motion archives. |
| WAITING_FOR_OWNER_DECISION | X06, M08 measures | AI2 chooses the question representation and tokenizer. AI3 accepts the external measures. |
| BLOCKED_BY_DEPENDENCY | M03, M05, M07, X03, X07, X08 | See the data plan. Synthetic fixtures may be prepared. |

Update a row when evidence changes. Remove it when the task is COMPLETED.
