# Current task

> **Archived 25 December 2026.** History, not instructions. See [the status page](../PROJECT_STATUS.md).

**Active task** · [S54 #7](https://github.com/YosefShabaan/surgcoach/issues/7) · Data sprint 5 · 25 December 2026

**State** · VERIFIED by the author of the tools · The real ledger, queue and timing equal the published counts. See [Data readiness](DATA_READINESS.md). Review of [#44](https://github.com/YosefShabaan/surgcoach/pull/44) is still open.

**Owner** · SW1 with AI1 review per the data plan. Check the live issue for current work.

Read the [session handoff](SESSION_HANDOFF.md) before acting. Check the [task register](DATA_PLAN_1.8.md#task-register), [sprint](SPRINT_CURRENT.md) and live issue for changes.

## Next action

The data release is ready for the model team: [Data release](../DATA_RELEASE.md). SW1 approves the K02 run card. Yosef answers the [decision page](DATA_DECISIONS_NEEDED.md): weak labels (S53), joint scope (OD-02) and the five extra recordings. Until then, take the next available item in [the blocker register](BLOCKER_REGISTER.md#ready-now) under [the execution policy](AUTONOMOUS_EXECUTION.md).

## Parallel work

Keep [S51 #4](https://github.com/YosefShabaan/surgcoach/issues/4) open until the required independent checks are documented. Reuse [PR #41](https://github.com/YosefShabaan/surgcoach/pull/41) for the tool and evidence proposal. Mark missing checks **NOT RUN**.

| Path | Work that can proceed | Condition to advance |
| --- | --- | --- |
| Public checkout | Check the revision and compare any intervening changes with the handoff. A new agent can prepare the evidence checklist without repeating unchanged tests. | Recheck affected tests if the code, environment or scope changed. Investigate unexpected failures separately. |
| Restricted workspace | Only an authorized independent operator can check the handoff inventory, proofs, review guard, candidate suite, five pinned inputs and the V1.1 and V2.1 output digests. | Record the environment, results and explanations privately. Share aggregate findings only. Without access, leave this path and continue the READY rows. |
| Parallel human work | AI3 arranges [S53 #6](https://github.com/YosefShabaan/surgcoach/issues/6) and a route for disagreements. | Obtain reviewer availability and scope privately. A model review cannot satisfy S53. |

## Boundaries

- [R11 #9](https://github.com/YosefShabaan/surgcoach/issues/9) has a synthetic contract in [#42](https://github.com/YosefShabaan/surgcoach/pull/42). Check S52, S53, S54 and the actual candidate tree before connecting it to real data. S55 must preserve the separate integration routes.
- A synthetic replay exercise is proposed in the [handoff](SESSION_HANDOFF.md). Keep it separate from S51. It is category A work.
- Real approvals, training, evaluation and joint calibration remain blocked. Preserve the frozen split, recording holds and sealed test.

Update this short file when the active task, owner, allowed scope, blocker or next action changes. Keep evidence and interrupted work in the handoff.
