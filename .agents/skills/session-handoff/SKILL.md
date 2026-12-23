---
name: session-handoff
description: "Prepare a privacy-safe SurgCoach handoff capturing the primary workstream, parallel READY queue, gates, and exact evidence."
---

# Session Handoff

Read [AGENTS.md](../../../AGENTS.md), [CURRENT_TASK.md](../../../CURRENT_TASK.md), [SESSION_HANDOFF.md](../../../SESSION_HANDOFF.md), [SPRINT_CURRENT.md](../../../docs/SPRINT_CURRENT.md), [PROJECT_STATUS.md](../../../docs/PROJECT_STATUS.md), [BLOCKER_REGISTER.md](../../../docs/BLOCKER_REGISTER.md), and the active issue. Capture the exact revision, branch, pending changes, and what was executed. If the source is a private export, identify its release family and distinguish it from the repository.

At each meaningful milestone or blocker, and before a model switch or context limit, refresh both root checkpoint files in an authorized write session. In an explicitly read-only session, provide the proposed updates in chat. If the task and evidence are unchanged, leave them intact.

1. Keep `CURRENT_TASK.md` synchronized with the **primary active workstream** (status, owner, prerequisites, permitted scope, next action, and completion evidence) **plus** the parallel `READY` autonomous queue and isolated Track 2 gated tasks. Preserve the single identical `**Active task** ·` line in both `CURRENT_TASK.md` and `SESSION_HANDOFF.md` (copying the exact linked task from [DATA_PLAN.md](../../../docs/DATA_PLAN.md) or a plain parent task ID from [MASTER_PLAN.md](../../../docs/MASTER_PLAN.md)), and retain the `Next action` and `Boundaries` headings in `CURRENT_TASK.md`.
2. Record in `SESSION_HANDOFF.md` the date, branch, exact revision checked, changed paths, missing local changes, public branch or PR if available, and where each parallel stream stopped. Mark whether work is local only, committed, pushed, or merged. Pin the revision tested before the checkpoint instead of guessing a future commit.
3. Retain the sections `Scope`, `Verified results`, `Reported only`, `Blockers`, `Decisions and pending work`, and `Next command`. Record test commands, environment, counts, skips, exit codes, and any checks not run. Name the next role, genuine dependencies, and the safe verification and continuation commands for the next eligible `READY` tasks. Distinguish proposals from approved decisions and preserve Track 2 real-data, owner (`Category C`), and clinical (`Category D`) gates.
4. Check for intervening edits before saving, review the final diff for private content, and run `python -B tests/test_project_setup.py`. Preserve prior decisions in [DECISIONS.md](../../../docs/DECISIONS.md). Do not discard pending work or stage unrelated files.

Omit media, personal links, credentials, case-level records, and raw logs. Do not upload or send anything. A fresh session or peer agent must be able to distinguish the historical baseline from the candidate and immediately resume the top `READY` task without access to this chat.
