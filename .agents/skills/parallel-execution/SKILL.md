---
name: parallel-execution
description: "Coordinate multi-agent SurgCoach execution across Carbon, Helium, Neon, and cross-agent handoffs with disjoint file ownership."
---

# Parallel Execution

Follow the multi-agent operating model in [AUTONOMOUS_EXECUTION.md](../../../docs/AUTONOMOUS_EXECUTION.md) and [ANTIGRAVITY.md](../../../docs/ANTIGRAVITY.md) to run independent research, implementation, and review streams concurrently without collisions.

## Model and Agent Roles

- **Gemini Carbon High (Lead Engineer / Planner / Researcher):** Architecture, primary-source research, dependency analysis, `Category B` briefs, task decomposition, and integration supervision.
- **Gemini Helium High (Implementer / Verifier):** Scripts, data-processing pipelines, synthetic fixtures, unit tests, documentation updates, and reproducible execution.
- **Gemini Neon (Independent Technical Reviewer):** Adversarial review, leakage and causality audits, assumption challenges, scientific consistency checks, and PR verification.
- **Cross-agent continuity (Claude, Codex, other agents):** Transfer state strictly through GitHub repository files ([CURRENT_TASK.md](../../../CURRENT_TASK.md), [SESSION_HANDOFF.md](../../../SESSION_HANDOFF.md), [BLOCKER_REGISTER.md](../../../docs/BLOCKER_REGISTER.md), and [DECISIONS.md](../../../docs/DECISIONS.md)), never private chat history.

## Isolation Rules

1. Assign **disjoint file ownership** to every concurrent author. Never let two active agents edit the same file simultaneously.
2. Give concurrent editing or building agents isolated branches or worktrees; keep read-only auditors and reviewers on the exact target revision without mutating files.
3. Reserve shared checkpoint/index files ([CURRENT_TASK.md](../../../CURRENT_TASK.md), [SESSION_HANDOFF.md](../../../SESSION_HANDOFF.md), [DATA_PLAN.md](../../../docs/DATA_PLAN.md), [PROJECT_STATUS.md](../../../docs/PROJECT_STATUS.md)) for a single integrator per wave after parallel work finishes.
4. Track each agent's exact base revision, owned paths, verification command, exit code, and produced artifact status (`local only`, `committed`, `pushed`, or `merged`).
5. Never block all parallel streams because one stream hits `WAITING_FOR_ACCESS`, `WAITING_FOR_OWNER_DECISION`, or `WAITING_FOR_EXPERT_REVIEW`.

## Review Integrity

Independent technical review by a second AI model (such as Neon reviewing Helium's diff) strengthens engineering quality and catches leakage or logic bugs, **but never satisfies** independent human operator release sign-off, `Category C` owner approval, or `Category D` clinical/expert adjudication. Reconcile reviewer findings before merging; preserve all privacy, split, causality, and fail-closed invariants.
