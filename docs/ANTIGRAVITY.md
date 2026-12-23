# Antigravity execution guide

[Data plan 1.8](DATA_PLAN.md) · [Current sprint](SPRINT_CURRENT.md) · [First prompt](#first-prompt) · [Work by issue](#work-by-issue) · [Handoff](#handoff)

**Returning to the project?** Read [CURRENT_TASK.md](../CURRENT_TASK.md) and [SESSION_HANDOFF.md](../SESSION_HANDOFF.md) before choosing a prompt. Use the [short resume prompt](../README.md#resume-with-any-agent) after a model switch. The first prompt below is for a new or changed baseline.

Open the root containing [AGENTS.md](../AGENTS.md). Use [Continue the project](#continue-the-project) for ongoing work. The read-only baseline prompt is for a requested audit. Reuse unchanged evidence.

## Model setup

These are our engineering defaults for this sprint. They do not select a predictor for the [surgical replay](ARCHITECTURE.md) or change who owns an issue.

| When | Select | Deliverable |
| --- | --- | --- |
| Scope the issue and review the design | **Gemini Carbon High** as planner | Identify prerequisites, affected files, failure cases, acceptance checks and reasons to stop. |
| Inspect a checkout or implement a scoped change | **Gemini Helium High** as executor | Capture the environment and run the checks. Continue authorized engineering work without a new assignment per issue. Use Medium for routine summaries if available. Roles are defined in [the policy](AUTONOMOUS_EXECUTION.md#roles). |
| Check high-risk changes after execution | **Gemini Neon Extra** in a fresh read-only conversation | Verify actual evidence against the issue. Challenge leakage, time and release assumptions. Use Neon High if Extra is unavailable. |
| Resolve escalated decisions | Project lead, optionally assisted by Astra outside Antigravity | Review a sanitized handoff. The qualified reviewer retains the timing and visibility decisions. No model may grant approval or sign off a release. |

1. In the Antigravity App, open **Settings → Models** (or **Models & Usage**) **→ Orchestrator Settings**. Choose Carbon High for the planner and Helium High for the executor. Select **Orchestrator** under the conversation box. Check the displayed pair.
2. If the client lacks these controls, use any available model to continue the current scope. Record what actually ran.
3. Use Neon separately when a diff, a disputed result or an approval rule needs a second technical review. A second model cannot supply the independent operator or qualified reviewer required by the data plan.
4. Check remaining usage before parallel work. Start with one conversation. Save a short handoff before switching models. Do not repeat an unchanged run solely to collect another model's opinion.

## First prompt

Copy the block into the project conversation. If a slash command is missing, open the matching `.agents/skills/<name>/SKILL.md` and use its instructions. If GitHub is unavailable, use the local register and flag the live issue as unverified.

```text
/surgcoach-context Start S51 (#4). Public checkout only. Read-only report.
Read AGENTS.md, docs/PROJECT_STATUS.md, docs/SPRINT_CURRENT.md,
docs/DATA_PLAN.md, docs/REVIEW_BASELINE.md and docs/datasets/DATA_INTEGRATION.md.
Use the data-audit workspace skill for the public evidence.
Identify the tree, branch, HEAD, working changes, Python and dependency versions.
Compare with the public baseline at 41d92ac. Report drift without resetting files.
In the existing environment run from the project root
python -B tests/test_project_setup.py
python -B -m pytest tests/ -q -rs -p no:cacheprovider
Report commands, exit codes, pass/fail/skip counts, missing dependencies and
whether the inherited Excel fixture failure is the same. Do not fix it here.
Keep the private candidate and real verification separate. Mark unavailable
checks NOT RUN. Do not retrieve the candidate. List private checks still needed.
Propose one negative and one valid synthetic R11 case. Do not implement them.
Report in Egyptian Arabic, including one next action and who owns it.
No edits, installs, Drive access, private inputs, real approvals, training,
evaluation, pushes, issue closure or merges. Stop after the report.
```

### Interpret the result

| Evidence | What it can establish |
| --- | --- |
| Public plan 1.8 at `41d92ac` | Eight setup checks passed. The complete local suite had 30 passes and one inherited failure in `test_read_cvs_xlsx_stdlib_inline_str_and_numbers` with pandas installed. Setup checks are included in that suite. Compare names, versions and skips before drawing conclusions. |
| Separate combined candidate | 50 passes in the earlier isolated run. This result belongs to the private snapshot. Never copy it over the checkout or use its count as the target for `main`. |
| Outstanding S51 evidence | An independent operator in an authorized private workspace must verify the handoff inventory, synthetic proofs, review guard, candidate suite, five pinned inputs and outputs of V1.1 and V2.1. Use that export's `START_HERE.md`. Keep identifiers, hashes of sensitive files and raw evidence private. |

**Continue rule** · A public check can finish while S51 remains open. Isolate what is missing and continue under [the execution policy](AUTONOMOUS_EXECUTION.md). If a new failure appears, record the failing test, revision, environment and smallest reproduction. Separate the original workbook fixture issue from any regression. If the private snapshot is missing, record the gap and continue every task that does not need it. Never upload a private export to a cloud agent.

## Work by issue

Human roles and full dependencies live in the [task register](DATA_PLAN.md#task-register). Read those dependencies before changing state. The suggested model sequence below applies to public evidence or synthetic work.

| Work | Approach | Before advancing |
| --- | --- | --- |
| [S51](https://github.com/YosefShabaan/surgcoach/issues/4) and [S53](https://github.com/YosefShabaan/surgcoach/issues/6) | Carbon scopes the verification. Helium runs the first check. AI3 arranges a qualified reviewer and a route for disagreements privately. | Separate public and private evidence. Missing reviewers keep supervision blocked. |
| S52, S54, S55 preparation | Helium uses `/data-audit`. Neon checks identity and overlap with `/leakage-check` and branch bases with `/pr-review`. | Verify rights, frozen parent split, the proposed 69 training segments and separate A, B and C integration routes. Leave PR 3 independent. |
| [R11](https://github.com/YosefShabaan/surgcoach/issues/9) synthetic contract | Carbon uses `/plan` for the decision contract. Helium tests the existing implementation on synthetic cases when available. Neon reviews in a clean conversation. | Require S52, S53, S54 and a confirmed target tree for real integration. Reject incomplete, conflicting and stale decisions before output. A valid synthetic control must work. Preserve all hard holds. |
| R12–R15 | The qualified reviewer handles the blinded six-segment pilot and adjudication. Helium can check aggregate counts. Neon checks split exposure. | Confirm the rule before the remaining 63. Check grade-zero support by surgery, freeze validation separately and leave test sealed. |
| K01–K03 | Prepare a synthetic estimate now. Confirm actual inputs after S51. Use `/dataset-validation` and `/causality-check` for cache and replay parity. | K02 needs K01 and S52 plus authorized access. Show matching anchors and no future substitution before expansion. |
| K04–K05 | Helium can verify synthetic release checks. Neon uses `/experiment-review` to challenge the evidence. | Require R15, K03 and S55 before K04. Human owners record an explicit go or hold at K05. No automatic training. |
| M and X work | Keep multi-task alignment and retrieval on separate tracks. Use Neon only for focused timing, identity and answer-isolation reviews. | V1 stays independent. M07 precedes M05 and X06 precedes X03. |

## Follow-up prompts

### Continue the project

Use this for a normal working session. The first prompt above is only for a new or changed baseline.

```text
/surgcoach-context Continue SurgCoach under docs/AUTONOMOUS_EXECUTION.md.
Take the highest-priority READY task in docs/BLOCKER_REGISTER.md that nobody
has claimed. Research before asking. Isolate blocked work and continue.
At milestones update CURRENT_TASK.md and SESSION_HANDOFF.md. Continue independent work while reviews are pending.
Keep every invariant in AGENTS.md. No real label approvals, training,
evaluation or merges. Report in Egyptian Arabic with evidence.
```

### Plan a change with Carbon

Use this for a proposal while dependencies are open. The synthetic contract can be implemented now. Connect it to a candidate only after confirming the source tree and prerequisites. The approval reader described in the [engineering review](REVIEW_BASELINE.md) was observed on the candidate.

```text
/plan Prepare the R11 contract proposal only. Check #9, its prerequisites
and docs/datasets/03_CVS.md. Separate observations from trusted decisions.
Map source, split, parent, segment, boundaries, visibility, reviewer, date,
protocol and permitted use. Specify fail-closed tests for missing evidence,
conflicts in either row order, stale inputs, invalid bounds and held rows.
Include a no-file control and one valid training-only synthetic control.
State the target tree, unresolved dependencies and rollback. No edits or data access.
```

### Implement with Helium

Replace bracketed fields before use. Category A work needs no separate approval. Research category B independently. Use the accepted decision for steps that require C or D.

```text
/goal Implement [issue] on [verified base and branch] within [allowed files].
Check AGENTS.md and the linked dependencies. If an input is missing, record
the blocker, complete the parts that do not need it and report the rest. Use synthetic fixtures only. Run focused
and full tests, compare failures to the base and inspect the diff.
Record changed paths, test evidence and rollback. Publish only as authorized.
Continue the next eligible task within scope. Keep real approvals and training closed.
```

### Review with Neon

```text
/pr-review Review [issue] against [base] and [head or local diff] read-only.
Check acceptance criteria independently. Use leakage-check for splits and
causality-check for time when applicable. Test the smallest counterexample.
Report severity, path and line, reproduction, impact and missing evidence.
Distinguish inherited failures from regressions. No edits or publication.
```

## Handoff

Follow the [checkpoint rules](../AGENTS.md#resume-and-save-progress). Use `/session-handoff` to capture the issue, branch, revision, changed paths, tests and exit codes, skipped checks, blockers, remaining owner and next action. Share only aggregate, public-safe evidence. Use `/update-status` after verification when a status update is in scope. Keep review files and per-case decisions in restricted storage.

## Choose the smallest tool for the job

| Built-in command | Appropriate use here |
| --- | --- |
| `/plan` | Examine R11 and agree the validation contract before changes. |
| `/goal` | Continue the agreed work, verify each change and move past blocked items. |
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
| [/autonomous-execution](../.agents/skills/autonomous-execution/SKILL.md) | Execute the SurgCoach 12-step autonomous engineering loop across parallel tracks without unnecessary stops. |
| [/research-first](../.agents/skills/research-first/SKILL.md) | Conduct primary-source scientific and technical research before escalating a Category B question or blocker. |
| [/blocker-resolution](../.agents/skills/blocker-resolution/SKILL.md) | Audit suspected blockers to separate self-imposed hurdles from genuine gates and route work to READY tasks. |
| [/decision-analysis](../.agents/skills/decision-analysis/SKILL.md) | Classify decisions into Category A–D and emit evidence-backed 8-part briefs for owner policy choices. |
| [/parallel-execution](../.agents/skills/parallel-execution/SKILL.md) | Coordinate multi-agent execution across Carbon, Helium, Neon and cross-agent handoffs with disjoint file ownership. |

## References

[Model and Orchestrator settings](https://antigravity.google/docs/models/) · [Command availability](https://antigravity.google/docs/slash-commands/) · [Antigravity workspace skills](https://antigravity.google/docs/skills/) · [Rules](https://antigravity.google/docs/rules/) · [Goal](https://antigravity.google/docs/commands/goal/) · [Swarm](https://antigravity.google/docs/swarm/)
