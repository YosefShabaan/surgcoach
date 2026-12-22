# SurgCoach

SurgCoach helps a person review moments in a recorded laparoscopic cholecystectomy. Plan A starts with the Two Structures criterion at 1× replay. The current work is **data readiness**. Training and evaluation are blocked.

## Resume with any agent

Open the intended checkout at its project root. [AGENTS.md](AGENTS.md) contains shared rules. [CLAUDE.md](CLAUDE.md) imports them for Claude Code. If your tool has no automatic discovery, paste this once.

```text
Read AGENTS.md, CURRENT_TASK.md and SESSION_HANDOFF.md from the repository root.
Check the working tree, revision and linked issue. Tell me what is verified,
what is blocked and which task you are starting. Follow
docs/AUTONOMOUS_EXECUTION.md and continue within the requested scope.
```

[Current task](CURRENT_TASK.md) · [Last handoff](SESSION_HANDOFF.md) · [How to save progress](AGENTS.md#resume-and-save-progress)

When changing machines, open the branch containing the latest saved work. Local edits and unsent chat messages stay on the original machine. When handing off a dirty workspace, preserve its changes and record what remains local.

## Start here

| If you need to… | Open |
| --- | --- |
| Pick the next task and see who reviews it | [Current sprint](docs/SPRINT_CURRENT.md) · [Issues](https://github.com/YosefShabaan/surgcoach/issues) |
| Check what actually ran | [Project status](docs/PROJECT_STATUS.md) · [Engineering review](docs/REVIEW_BASELINE.md) |
| Understand product goals and engineering milestones | [Master plan](docs/MASTER_PLAN.md) · [Architecture](docs/ARCHITECTURE.md) |
| Check data gates and outstanding tasks | [Data plan 1.8 and 32 issues](docs/DATA_PLAN.md) · [10 source guides](docs/DATA_PLAN.md#dataset-guides) · [Integration](docs/datasets/DATA_INTEGRATION.md) · [Decisions](docs/DECISIONS.md) |
| Work in Antigravity | [Agent rules](AGENTS.md) · [Model setup](docs/ANTIGRAVITY.md#model-setup) · [Continue data work](docs/ANTIGRAVITY.md#continue-the-project) |
| Propose a change | [Branch, test and review workflow](CONTRIBUTING.md) |

## Local checks

From the repository root, run the setup checks with Python 3.12. They need only the standard library.

```sh
python -B tests/test_project_setup.py
```

Use an isolated environment for the Python suite. On Windows PowerShell run the following commands.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest tests/ -q -rs
```

Check the [known baseline failure](docs/REVIEW_BASELINE.md) and missing optional dependencies before interpreting counts. The private combined snapshot has different code and tests. Historical [V1](docs/DATA_CONTRACT_v1.md) and [V2](docs/DATA_CONTRACT_v2.md) contracts describe data formats. Neither grants permission to train. No media or source data is needed for these checks.
