---
name: session-handoff
description: "Save SurgCoach progress so that another person or agent can continue without this chat."
---

1. Update docs/PROJECT_STATUS.md: what changed, what is blocked, the next step and who. Remove what is no longer true.
2. Record a new decision in docs/DECISIONS.md. Never edit an old one.
3. Say what is only local, committed, pushed or merged, with the revision you tested, the command, and failures and skips.
4. Read the diff for private links, recordings and paths. Run `python -m pytest tests/test_project_setup.py`.

In a read-only session, give the text in chat instead.
