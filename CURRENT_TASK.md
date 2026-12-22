# Current task

**Active task** · [S51 #4](https://github.com/YosefShabaan/surgcoach/issues/4) · Data sprint 5 · 22 December 2026

**State** · WAITING_FOR_ACCESS · Public baseline reproduced. Private digest check pending. Unrelated READY work continues.

**Owner** · AI1 coordinates with SW1 as independent operator. Role assignments still need confirmation.

Read the [session handoff](SESSION_HANDOFF.md) before acting. Check the [task register](docs/DATA_PLAN.md#task-register), [sprint](docs/SPRINT_CURRENT.md) and live issue for changes.

## Next action

Take the first unclaimed READY row in [the blocker register](docs/BLOCKER_REGISTER.md) under [the execution policy](docs/AUTONOMOUS_EXECUTION.md). For S51, AI1 should confirm which evidence the authorized operator can verify. Work from the public [review baseline](docs/REVIEW_BASELINE.md) and the issue checklist. Mark each missing item **NOT RUN** and keep the issue open until independent results are reconciled.

| Path | Work that can proceed | Condition to advance |
| --- | --- | --- |
| Public checkout | Check the revision and compare any intervening changes with the handoff. A new agent can prepare the evidence checklist without repeating unchanged tests. | Recheck affected tests if the code, environment or scope changed. Investigate unexpected failures separately. |
| Restricted workspace | Only an authorized independent operator can check the handoff inventory, proofs, review guard, candidate suite, five pinned inputs and the V1.1 and V2.1 output digests. | Record the environment, results and explanations privately. Share aggregate findings only. Without access, leave this path and continue the READY rows. |
| Parallel human work | AI3 arranges [S53 #6](https://github.com/YosefShabaan/surgcoach/issues/6) and a route for disagreements. | Obtain reviewer availability and scope privately. A model review cannot satisfy S53. |

## Boundaries

- [R11 #9](https://github.com/YosefShabaan/surgcoach/issues/9) may be built and tested on synthetic decisions now. Check S52, S53, S54 and the actual candidate tree before connecting it to real data. S55 must preserve the separate integration routes.
- A synthetic replay exercise is proposed in the [handoff](SESSION_HANDOFF.md). Keep it separate from S51. It is category A work.
- Real approvals, training, evaluation and joint calibration remain blocked. Preserve the frozen split, recording holds and sealed test.

Update this short file when the active task, owner, allowed scope, blocker or next action changes. Keep evidence and interrupted work in the handoff.
