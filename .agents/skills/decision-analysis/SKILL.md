---
name: decision-analysis
description: "Classify SurgCoach decisions into Category A, B, C, or D and emit evidence-backed 8-part briefs for owner policy choices."
---

# Decision Analysis

Apply [DECISION_POLICY.md](../../../docs/DECISION_POLICY.md) to determine authority, prevent unnecessary human interruptions, and escalate genuine owner or clinical decisions with rigorous evidence.

## Decision Categories

- **Category A — Autonomous engineering:** Code, bug fixes, synthetic test fixtures, validators, cache/parity harnesses, reproducibility scripts, refactoring within scope, docs sync, and non-breaking cleanup. Execute, verify, and log autonomously without waiting for permission.
- **Category B — Research and recommendation:** Scientific, annotation-protocol, weak-supervision, temporal-alignment, metric, or architecture trade-offs lacking settled repo authority. Investigate primary sources first under [RESEARCH_PROTOCOL.md](../../../docs/RESEARCH_PROTOCOL.md), compare alternatives, and produce a recommendation.
- **Category C — Project owner decision (`Yosef`):** Frozen split changes (`splits_v1.json`), real-label supervision activation, sealed `test` access, V1/V2 scope or release policy, clinical-claim boundaries, external publication/merges outside scope, and active decision-register locks in [DECISIONS.md](../../../docs/DECISIONS.md).
- **Category D — Qualified human expertise:** Clinical adjudication of surgical video frames/segments, anatomical ambiguity resolution requiring surgeon judgment, and formal regulatory/clinical sign-off. An AI model cannot substitute for `Category D` expertise.

## Mandatory 8-Part Brief for Category B / C Escalation

When escalating a `Category B` recommendation for a `Category C` decision by Yosef, include all eight sections concisely:

1. **Problem:** Exact question, scope, and affected task IDs.
2. **Verified evidence:** Local measurements, counts, hashes, and test results separated from historical reports.
3. **Sources:** Primary papers, DOIs, official dataset records, official codebases, and repo references.
4. **Available options:** Concrete options including the conservative baseline and realistic alternatives.
5. **Advantages and disadvantages:** Scientific validity, benchmark alignment, noise/leakage risk, effort, and schedule impact per option.
6. **Recommended solution:** Clear preferred option with rationale.
7. **Confidence and remaining uncertainty:** Known limitations, assumptions, and open empirical risks.
8. **Exact decision required from Yosef:** Binary or multiple-choice approval needed to update [DECISIONS.md](../../../docs/DECISIONS.md) and unlock Track 2.

## Continuation Rule

Never silently commit a `Category C` or `Category D` decision. Keep real-data activation fail-closed until approved, mark only the gated decision as `WAITING_FOR_OWNER_DECISION` or `WAITING_FOR_EXPERT_REVIEW`, and immediately continue unrelated `READY` engineering work.
