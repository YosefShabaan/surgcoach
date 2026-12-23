# Contributing to SurgCoach

## Pick one issue

Read [AGENTS.md](AGENTS.md), [the execution policy](docs/AUTONOMOUS_EXECUTION.md), [the sprint](docs/SPRINT_CURRENT.md) and dependencies. Check that nobody has claimed the issue. Confirm the actual base, permission scope and work already in the tree. Start a focused branch such as `docs/S51-baseline`, `fix/R11-review-contract` or `test/K03-replay-parity`. Keep independent changes in separate PRs.

Use the latest default branch except for an explicit stack. Follow [A, B and C integration order](docs/REVIEW_BASELINE.md). Use a feature branch for implementation and a PR for review. This is a team workflow. It does not configure GitHub branch protection.

## Verify before review

1. State expected behavior and the smallest failure example. Work on synthetic inputs first. Test relevant regressions and run `python -B tests/test_project_setup.py` plus `python -B -m pytest tests/ -q -rs -p no:cacheprovider`. Document the interpreter and any unavailable packages.
2. Compare failures against the base in the same environment. Never hide a regression by disabling tests. Record limitations if a private input cannot be used.
3. Inspect `git diff --check`, `git status --short` and the staged diff. Check notebook outputs, links, binary files, cached bytecode and generated reports. Keep the frozen split intact. Ignore rules do not remove already tracked content.
4. Include issue ID, base, verification, privacy review, impact and rollback in the PR. Ask the suggested reviewer to check evidence independently. Resolve findings before integration. Merge only within explicit authorization.
5. Update the affected project status and decision log. Close an issue only when its own acceptance evidence is available. Never close a decision gate solely because a related PR merged.

## Public boundary

Use anonymous aggregate results, synthetic fixtures and relative paths. Keep restricted agreements, credentials, personal storage links, case-level review files, frames, weights and raw media outside the repository. Report sensitive material privately without pasting it in a public discussion. A current-file cleanup does not erase older Git objects. Access control belongs at the source.
