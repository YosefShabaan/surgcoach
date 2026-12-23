---
name: blocker-resolution
description: "Audit suspected SurgCoach blockers to separate self-imposed hurdles from genuine gates and route work to READY tasks."
---

# Blocker Resolution

Use [BLOCKER_REGISTER.md](../../../docs/BLOCKER_REGISTER.md) and [AUTONOMOUS_EXECUTION.md](../../../docs/AUTONOMOUS_EXECUTION.md) whenever a task appears stalled, missing inputs, or dependent on human action.

## Reassessment Checklist

Before accepting any task as blocked, test these five questions:

1. **Self-imposed or real?** Is the task genuinely prevented by missing private access, owner policy, or clinical expertise, or by an outdated doc rule (such as "report only" or "one task at a time")?
2. **Automatable or manual?** Can the technical check be implemented and verified via deterministic stdlib/Python tooling (separating automated verification from later external operator sign-off)?
3. **Synthetic or real-data?** Does Track 1 (schema validator, synthetic fixture, mask test, replay parity harness, preflight estimator) actually depend on the Track 2 gate (restricted media mount, real labels, or final release freeze)?
4. **Researchable first?** Is the missing answer a `Category B` scientific or benchmark question resolvable via primary sources under [RESEARCH_PROTOCOL.md](../../../docs/RESEARCH_PROTOCOL.md)?
5. **Isolated failure?** Can an inherited failing fixture or unrelated PR hold be tracked explicitly without blocking unrelated `READY` work?

## Required 7-Field Blocker Record

For every genuine gate (`WAITING_FOR_ACCESS`, `WAITING_FOR_OWNER_DECISION`, `WAITING_FOR_EXPERT_REVIEW`, or `BLOCKED_BY_DEPENDENCY`), record all seven fields in [BLOCKER_REGISTER.md](../../../docs/BLOCKER_REGISTER.md) (or the proposed update in read-only mode):

1. **Exact blocker:** Specific missing artifact, permission, decision, or upstream output.
2. **Evidence:** Exact command, file, line, test result, or policy reference proving the gate exists.
3. **Investigation already performed:** Primary-source lookups, synthetic tests, and code checks completed.
4. **Proposed resolution:** Concrete engineering, research, or escalation step that closes the gate.
5. **Responsible role:** Exact agent role, project owner (`Yosef`), or qualified external reviewer.
6. **Required decision:** Specific `Category C`/`D` choice or access action needed (or `None` if technical).
7. **Independent work that can continue:** Named `READY` Track 1 tasks that proceed immediately.

## Routing Rule

Never stop a session at a single blocked task. Assign the narrowest true state token, isolate only the affected claim or real-data action, keep fail-closed guards intact, and immediately transition to the highest-priority independent `READY` task.
