# SurgCoach status | 23 December 2026

**Continue to hold real training, evaluation and joint calibration.** Track [S51](https://github.com/YosefShabaan/surgcoach/issues/4) and [S53](https://github.com/YosefShabaan/surgcoach/issues/6) alongside [eligible engineering work](BLOCKER_REGISTER.md#ready-now). Read [the sprint](SPRINT_CURRENT.md) before starting. Counts below are snapshots, not a percentage of the product.

## Scope completed

| Data sprint | State | Evidence and limits |
| --- | --- | --- |
| 1 · Notebook inventory | Complete within scope | Eleven numbered notebooks across six folders. Inventory preserved 251 original cells and 72 outputs. |
| 2 · Video and tools | Complete within scope | 80/80 recordings indexed and decoded through the final frame. Visual review was sampled. Two holds remain. |
| 3 · Segment accounting | Complete within scope | All 572 source rows have engineering dispositions. No human visibility decision is implied. |
| 4 · Timing probes | Complete within scope | Limited full-resolution matches and action-history gap counts recorded. No universal correction approved. |
| 5 · Identity and decisions | In progress | Local candidate code and independent review proposals exist. Source scope, human review and integration are pending. |
| 6 · Cache and delivery | Partial | Synthetic tests passed. Real verified cache, parity, validated decisions and a reproducible authorized release remain open. |

## What is actually available

| Evidence | What it means |
| --- | --- |
| Default-branch runtime | V1.0 and V2.0 tools are historical baselines. Do not use their labels as the repaired release. The baseline has an inherited Excel fixture failure with pandas installed. |
| [V3.0 pull request](https://github.com/YosefShabaan/surgcoach/pull/3) | Separate pending base for the retrieval changes. Keep its review independent. |
| V1.1 local candidate | Prior reconstruction yielded 81,659 rows and zero eligible real targets. The review gate still needs hardening. |
| V2.1 local candidate | Prior reconstruction yielded 252,389 rows across 115 identifiers. No active CVS supervision or joint eligibility. |
| V3.1 local candidate | Synthetic isolation verified. Historical retrieval evaluation abstained on 300 of 300 queries because of disallowed origins. Real utility is unmeasured. |
| Sprint 0 and plan 1.8 | Public planning documents, 32 linked issues and nine workspace skills. The [engineering review](REVIEW_BASELINE.md) separates local checks from reported results. |

The [first review queue](DATA_PLAN.md) and cache preflight can move forward independently of V2. No model training, evaluation or clinical validation is claimed. This public record deliberately excludes the private working log and per-case materials.

## Current engineering workflow

[The execution policy](AUTONOMOUS_EXECUTION.md) sets how agents choose and escalate work. [The blocker register](BLOCKER_REGISTER.md) holds the current state of each task.

The [Antigravity guide](ANTIGRAVITY.md#model-setup) records the recommended model roles, a read-only starting prompt and a separate review step. It does not establish any local client settings, new candidate verification or data approval.

## Latest verification

On 23 December 2026 the open engineering branches were corrected after an independent review. Checks on real tables then added code to several branches and two new PRs. Merged locally they give 704 passes, no failure and no skip. [#53](https://github.com/YosefShabaan/surgcoach/pull/53) repairs the Excel fixture, so the inherited failure stays on `main` until that PR is merged. The corrections still need a reviewer. The V1 private queue and recordings were not read. The [handoff](../SESSION_HANDOFF.md) lists the real files that were. The paragraphs below describe earlier revisions.

The [active task](../CURRENT_TASK.md) and [session handoff](../SESSION_HANDOFF.md) record the next owner and exact checks. The handoff update adds one documentation test. All nine setup checks passed locally. The full suite had 31 passes, the inherited Excel fixture failure and no skips.

At the earlier plan 1.8 revision `35036aa`, the public check passed all eight documentation tests. The full public suite had 30 passes and the same single spreadsheet fixture failure as the base. The public 1.7 runtime and setup checks gave 27 passes and one inherited spreadsheet fixture failure locally and in an isolated Antigravity rerun. The separate private candidate gave 50 passes. No independent private-input reconciliation was performed in those runs. The [1.8 data register](DATA_PLAN.md) distinguishes native-source loader work, external evaluation and deferred expansions. The [integration matrix](datasets/DATA_INTEGRATION.md#cross-source-mapping-matrix) identifies the conditions for each join.
