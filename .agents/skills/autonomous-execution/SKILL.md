---
name: autonomous-execution
description: "Execute the SurgCoach 12-step autonomous engineering loop, selecting READY tasks across parallel tracks without unnecessary stops."
---

# Autonomous Execution

Follow [AUTONOMOUS_EXECUTION.md](../../../docs/AUTONOMOUS_EXECUTION.md) as the authoritative workflow for continuous engineering execution. Read [AGENTS.md](../../../AGENTS.md), [CURRENT_TASK.md](../../../CURRENT_TASK.md), [SESSION_HANDOFF.md](../../../SESSION_HANDOFF.md), and [DATA_PLAN.md](../../../docs/DATA_PLAN.md) before selecting work.

## 12-Step Operating Loop

1. Inspect the relevant repository docs, code, tests, branch, and working tree.
2. Check existing decisions in [DECISIONS.md](../../../docs/DECISIONS.md) and verified evidence before re-deriving settled facts.
3. Search primary external sources when a technical or scientific question is unresolved.
4. Prioritize original papers, DOIs, official dataset records, licenses, and official repositories.
5. Investigate established implementations and peer-reviewed protocols.
6. Identify viable engineering or modeling alternatives.
7. Compare options on scientific validity, accuracy, feasibility, leakage/causality risk, cost, and complexity.
8. Run safe local experiments or synthetic tests using disposable directories and fixed seeds.
9. Implement the best authorized solution with focused diffs inside allowed paths.
10. Verify changes with targeted tests, `python -B tests/test_project_setup.py`, and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -B -m pytest tests/ -q -rs -p no:cacheprovider`.
11. Document verified evidence, limits, skips, hashes, and decisions; update [CURRENT_TASK.md](../../../CURRENT_TASK.md) and [SESSION_HANDOFF.md](../../../SESSION_HANDOFF.md).
12. Immediately select and execute the next eligible `READY` task instead of stopping prematurely.

## Task Selection and Tracks

Use the 9 canonical states (`READY`, `IN_PROGRESS`, `RESEARCH_REQUIRED`, `WAITING_FOR_ACCESS`, `WAITING_FOR_OWNER_DECISION`, `WAITING_FOR_EXPERT_REVIEW`, `BLOCKED_BY_DEPENDENCY`, `VERIFIED`, `COMPLETED`) and separate:

- **Track 1 (Engineering / Schema / Synthetic Readiness):** Code, validators, synthetic fixtures, unit tests, cache/parity tooling, reproducibility scripts, and documentation. Execute autonomously when `READY`.
- **Track 2 (Real-Data Execution / Owner Policy / Clinical Gates):** Restricted media access, real-label activation, frozen-split edits, training authorization, and clinical adjudication. Record exact gates in [BLOCKER_REGISTER.md](../../../docs/BLOCKER_REGISTER.md) without stalling Track 1.

Prioritize data engineering and data readiness tasks (`Cholec80`, `Cholec80-CVS`, `CholecT50`, `Cross-CholeAct`, V1.1/V2.1/V3.1 candidate preparation, validation, alignment, and reproducibility) ahead of speculative model work unless the user sets another priority.

## Non-Stop Rules

Do not stop merely because the first task finished, one dependency is blocked, missing information is researchable, a technical decision needs investigation, another agent reported a blocker, a prior session ended, a context limit approaches, or independent `READY` work remains. Isolate the blocked task, classify decisions through [DECISION_POLICY.md](../../../docs/DECISION_POLICY.md), refresh the checkpoint before context limits, and continue independent authorized work.

## Safeguards

Never fabricate evidence, skip failing assertions silently, alter frozen splits, touch sealed `test`, disable causal checks, merge label semantics (`explicit_zero`, `all_zero_skipped`, `background_calot`, `unknown`, `excluded_overlap`), commit private data/paths/tokens, or bypass owner (`Category C`) or clinical (`Category D`) approvals.
