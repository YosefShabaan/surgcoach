# Product architecture and experimental boundary

[Master plan](MASTER_PLAN.md) · [Data gates](DATA_PLAN.md) · [Evidence](PROJECT_STATUS.md)

## Plan A | Recorded review

This describes the intended system. The repository currently concentrates on data tooling. A single predictor is active during a replay. The reviewer chooses whether to inspect a proposed moment.

```mermaid
flowchart TD
    A["Recorded replay at 1×"] --> B["Displayed frame time and session"]
    B --> C["Past and current samples"]
    C --> D{"Evidence available?"}
    D -->|Yes| E["One active predictor"]
    D -->|No| F["Show unavailable"]
    E --> G{"Current session and valid time?"}
    G -->|No| H["Discard stale result"]
    G -->|Yes| I["Review policy and cooldown"]
    I --> J["Save event once"]
    J --> K["Show review card"]
    K --> L["Separate clip player"]
```

| Component | Contract | Failure behavior |
| --- | --- | --- |
| Replay clock | Displayed presentation time, frame index, case and generation determine the cutoff. Preserve time-base precision. | A seek or case switch increments generation and resets history. Pause cannot advance the evidence clock. |
| Preprocessing | Same frame identity and fixed evaluation transforms offline and in replay. A missing slot has an explicit validity mask. | Reject future samples. The current frame cannot impersonate missing history. |
| Predictor | Case, generation, cutoff, model version, availability and ordinal estimate. Segment grades require a documented aggregation rule. | Bound the queue. Reject stale results at commit time. Missing visibility does not become grade zero. |
| Coach | Apply a versioned eligibility, cooldown and re-arm policy to estimates. Save an idempotent event before displaying a card. | On write failure, retry or show unavailable without duplicates. No autonomous instructions. |
| Interface | Show review time and reason with a separate clip player. Preserve the main clock. | On reconnection, reconcile committed events. The clip cannot feed future evidence into the predictor. |

## Comparison

A01 uses a ResNet50 frame baseline. A02 adds a unidirectional LSTM to matched features. A03 uses asymmetric temporal shifts restricted to past and current samples. Share surgeries, decision anchors, warm-up rules, transforms, budget and the evaluation protocol. Train only with authorized labels. Perturb future frames and require unchanged earlier outputs.

Lock aggregation, policy and selection on validation before a sealed evaluation. Report segment and surgery-level macro-F1, ordinal MAE, grade 0 versus 2 confusion, coverage, temporal stability, p95 latency, card rate and clip-open success. Assess card usefulness against independent review opportunities or disclose a limited proxy. Avoid frame counts as a stand-in for independent operations.

## Plan B | Conditional hybrid extension

Compare the independent specialist against a shared causal video representation with task-specific masks. A VideoMAE-based student and an offline teacher are design candidates. Possible heads include phases, tools, actions and 100 triplet classes. An absent target contributes no loss. A task with no eligible examples must be skipped safely.

Optional question answering can retrieve independently permitted earlier evidence from the same case and domain. Apply split, identity, query, duplicate, origin and availability filters before tokenization, ranking and top-k. Never index or return reference answers for evaluation. Compare retrieval on versus off only when actual allowed evidence exists. Spatial overlays and anticipation require separate acceptance studies.
