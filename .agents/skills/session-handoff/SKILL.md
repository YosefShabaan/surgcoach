---
name: session-handoff
description: "Prepare a short, privacy-safe SurgCoach handoff for a new chat, teammate or engineering agent."
---

# Session Handoff

Read AGENTS.md, CURRENT_TASK.md, SESSION_HANDOFF.md, the sprint, status and active issue. Capture the exact revision, branch, pending changes and what was executed. If the source is a private export, identify its release family and distinguish it from the repository.

At each meaningful milestone or blocker and before a model switch or context limit, refresh both root files in an authorized write session. In read-only scope provide the two proposed updates in chat. If the task and evidence are unchanged, leave them intact.

1. CURRENT_TASK.md keeps one active task, status, owner, prerequisites, permitted scope, next action and completion evidence. Keep the same `**Active task** ·` field in both files. Copy the exact linked task from the data register, or use a plain parent task ID from the master plan. Keep the Next action and Boundaries headings in CURRENT_TASK.md.
2. SESSION_HANDOFF.md records the date, branch, exact revision checked, changed paths, missing local changes, public branch or PR if available and where work stopped. Mark whether work is local only, committed, pushed or merged. Pin the revision tested before the checkpoint instead of guessing a future commit.
3. Retain the sections Scope, Verified results, Reported only, Blockers, Decisions and pending work, and Next command. Record test commands, environment, counts, skips, exit codes and any checks not run. Name the next owner, dependency and one safe command. Distinguish proposals from decisions and retain the real-data gates.
4. Check for intervening edits before saving, review the final diff for private content and run `python -B tests/test_project_setup.py`. Preserve prior decisions in docs/DECISIONS.md. Do not discard pending work or stage unrelated files.

Omit media, personal links, credentials, case-level records and raw logs. Do not upload or send anything. A new session must be able to distinguish the historical baseline from the candidate without access to this chat.
