# Start an Antigravity session

Open the repository root containing [AGENTS.md](../AGENTS.md) and `.agents/skills/`. Check the revision before work. The public project and the separate combined test export have different files. Keep a private export outside any public working tree. Do not upload private inputs to a cloud agent.

## Resume the first task

S51 remains open for private evidence. The public baseline was checked under 1.7. For a fresh public check, use the bounded prompt below. If the slash command is unavailable, explicitly read the matching SKILL.md file. The goal is evidence for [S51](https://github.com/YosefShabaan/surgcoach/issues/4) and a proposal for [R11](https://github.com/YosefShabaan/surgcoach/issues/9).

```text
/surgcoach-context Start S51. Read the public project status, current sprint, DATA_PLAN.md and the applicable docs/datasets guide. Check REVIEW_BASELINE.md and distinguish new setup tests from the original baseline.
Identify this revision and current blockers. Then, without editing tracked files,
run the project setup checks and the available repository tests in this tree.
Report exact outcomes including skips and inherited failures. Distinguish main
from the separate candidate. Do not expect 50 tests on main.
If the candidate is absent, report that part as NOT RUN. Never retrieve it.
Propose R11 rejection tests for conflicting, stale and incomplete decisions.
Return findings and next action in Egyptian Arabic. No private media, real
approvals, Drive access, training, publication or merges.
```

For a separately authorized local copy of the combined export, follow its START_HERE.md in a different workspace. Do not overlay its files onto a checkout.

## Choose the smallest tool for the job

| Built-in command | Appropriate use here |
| --- | --- |
| `/plan` | Examine R11 and agree the validation contract before changes. |
| `/goal` | Execute one bounded, verified task after the inputs are available. Explicitly define when to report an unavailable prerequisite and finish. |
| `/swarm` | Optional independent reviews of split integrity, time and masking with one verifier. Use read-only investigators and one designated editor. Check quota first. |
| `/compact` | Summarize a long session after capturing exact revisions, evidence and active issue. |

Use the workspace skills below directly from the slash menu or read their SKILL.md files manually if command discovery is unavailable. Built-in commands are supplied by the client. No custom skill grants account permissions.

| Workspace skill | Intended outcome |
| --- | --- |
| [/surgcoach-context](../.agents/skills/surgcoach-context/SKILL.md) | Resume SurgCoach, identify the active data issue and report the correct code and evidence scope before work. |
| [/data-audit](../.agents/skills/data-audit/SKILL.md) | Audit one SurgCoach data source or reviewed release and distinguish measurements from missing evidence. |
| [/leakage-check](../.agents/skills/leakage-check/SKILL.md) | Check surgery splits, temporal joins, overlap exclusions or reference-answer leakage before a SurgCoach data or evaluation change. |
| [/causality-check](../.agents/skills/causality-check/SKILL.md) | Review replay, sample windows and retrieval cutoffs for future information and stale session results. |
| [/dataset-validation](../.agents/skills/dataset-validation/SKILL.md) | Verify cache integrity, dataset loading, preprocessing parity and task masks with authorized or synthetic inputs. |
| [/experiment-review](../.agents/skills/experiment-review/SKILL.md) | Review experiment eligibility and fair comparison of the SurgCoach frame and causal temporal baselines. |
| [/pr-review](../.agents/skills/pr-review/SKILL.md) | Review a SurgCoach pull request against its real base and report evidence, regressions and privacy risks. |
| [/update-status](../.agents/skills/update-status/SKILL.md) | Update the public SurgCoach checkpoint after a verified milestone or an identified blocker. |
| [/session-handoff](../.agents/skills/session-handoff/SKILL.md) | Prepare a short, privacy-safe SurgCoach handoff for a new chat, teammate or engineering agent. |

## References

[Antigravity workspace skills](https://antigravity.google/docs/skills/) · [Rules](https://antigravity.google/docs/rules/) · [Goal](https://antigravity.google/docs/commands/goal/) · [Swarm](https://antigravity.google/docs/swarm/)
