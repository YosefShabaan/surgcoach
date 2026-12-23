---
name: update-status
description: "Update the public SurgCoach checkpoint after a verified milestone or an identified blocker."
---

# Update Status

Review the relevant issue, scope, revision, commands, counts and dated decision. Keep CURRENT_TASK.md and SESSION_HANDOFF.md synchronized at milestones. Update only affected entries in docs/PROJECT_STATUS.md and docs/SPRINT_CURRENT.md. In read-only scope return a proposed update in chat. Update the task's row in docs/BLOCKER_REGISTER.md using the states in docs/AUTONOMOUS_EXECUTION.md. Append to docs/DECISIONS.md for a policy change. Keep docs/SURGCOACH_STATE.md a stable pointer if possible.

Preserve the difference between planned, locally verified, reported, blocked and merged work. Include next owner and evidence needed for closure. Do not change frozen manifests, disclose personal storage or copy private queues. Keep prior decisions traceable.

Run `python -B tests/test_project_setup.py` and inspect the diff. Return the proposed summary and any unresolved conflict. Publishing, issue closure and modifying private storage require the corresponding user scope.
