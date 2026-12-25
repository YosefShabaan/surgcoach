# Contributing

1. Pick one open issue from [the task register](docs/DATA_PLAN.md) and check that nobody has it. Read [the rules](AGENTS.md).
2. Branch from `main`, for example `fix/R11-review-contract`. Keep one subject per pull request.
3. Write a failing example on made-up data first. Then run `python -m pytest`. If a test already failed on `main`, say so. Do not hide it.
4. Look at `git diff --staged` for private links, recordings, notebook outputs and generated files. Removing them later does not remove them from the history.
5. In the pull request give the issue, what changed, how you tested it and how to undo it. Another person reviews. The project lead merges.
6. Close an issue only when its own evidence exists. A merged pull request does not close a decision.
