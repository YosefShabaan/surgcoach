---
name: surgcoach-context
description: "Resume SurgCoach, identify the active data issue and report the correct code and evidence scope before work."
---

# Surgcoach Context

Read AGENTS.md, CURRENT_TASK.md, SESSION_HANDOFF.md, docs/PROJECT_STATUS.md, docs/SPRINT_CURRENT.md and the requested issue. Inspect `git status --short --branch` and `git rev-parse HEAD` when Git metadata exists. An extracted archive may have no history.

Identify the current tree as default, PR base, review candidate or unknown using actual files and provenance. Check the issue dependencies against the linked tracker. Keep reported historical data separate from local observations. If the integration snapshot is unavailable, say which checks can still run.

Return the revision, three verified facts, the immediate blocker and one executable next step. Do not initiate training, edit files or retrieve restricted inputs as part of orientation.
