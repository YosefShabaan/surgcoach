# SurgCoach master plan

> **Archived 25 December 2026.** History, not instructions. See [the status page](../PROJECT_STATUS.md).

Plan 1.8 · 22 December 2026 · [Live status](PROJECT_STATUS_2026-12-22.md) · [Current work](SPRINT_CURRENT.md)

## Outcome

A reviewer replays a recorded procedure at 1×. The system uses only evidence already shown, estimates the ordinal Two Structures criterion and proposes a time-stamped review card. The reviewer opens the corresponding clip independently. Missing evidence yields an unavailable state. This is a graduation project for recorded-video review. No clinical deployment, autonomous action or certification of safety is in scope.

## Engineering workflow

Agents follow [the execution policy](AUTONOMOUS_EXECUTION.md). Preparation and synthetic work may start before a gate opens. The gate itself needs its listed evidence.

Use the [Antigravity model setup](ANTIGRAVITY.md#model-setup) and [handoff procedure](ANTIGRAVITY.md#handoff) for planning, implementation and technical review. The team retains the gate decisions. The [replay architecture](../ARCHITECTURE.md) specifies the predictors used in the recorded-video experiments.

## How the work fits together

The [data plan](DATA_PLAN_1.8.md) breaks down data readiness into 32 issues. The 36 product tasks below are the parent engineering map. Do not add both counts to estimate progress. G0 can advance on synthetic fixtures during human review. G1 is the critical path for real-data trials. V2 alignment and V3 retrieval have separate decisions.

| Gate | Work in scope | Evidence to advance |
| --- | --- | --- |
| G0 | End-to-end synthetic replay | Numbered frames reach a deterministic card and a separate clip player. Synthetic estimates are clearly identified. |
| G1 | Data and runtime readiness | Authorized source and label policy, surgery split, reviewed train and validation coverage, real cache verification and offline/replay parity. A limited experiment needs a recorded decision. |
| G2 | First baseline in the product | ResNet50 reloads and produces a real validation candidate. Pause, seek, stale-result and event-recovery tests pass. |
| G3 | Fair comparison | Same anchors and eligibility for the three models, selection on validation, frozen policy and a sealed surgery-level comparison. |
| G4 | Reproducible demo | Capture measured latency, card behavior, failure handling and a second operator reproducing the demo. |

## Engineering map

Each row pairs an owner with an independent reviewer. These are role suggestions, not personal assignments.

| Gate | Task | Deliverable | Owner / reviewer |
| --- | --- | --- | --- |
| G0 | P01 | Pin setup and create a numbered video fixture | SW1 / SW2 |
| G0 | D01 | Confirm separate video and workbook usage permissions | AI1 / SW1 |
| G0 | Q00 | Confirm reviewer and adjudication capacity | AI3 / AI1 |
| G0 | P02 | Fix the estimate, clock and event contract | SW2 / AI2 + SW3 |
| G0 | V01a | Select numbered frames by presentation cutoff | SW1 / AI1 |
| G0 | B01a | Serve one ordered fixture session | SW2 / SW3 |
| G0 | F01 | Report the displayed frame time from replay | SW3 / SW1 |
| G0 | B03a | Apply deterministic card rules to the fixture | SW2 / AI3 |
| G0 | F02 | Show a review card and an unavailable state | SW3 / SW2 |
| G0 | V02a | Derive fixture estimates from the sampled frames | SW1 / SW2 |
| G0 | B04a | Persist a card before showing it in the UI | SW2 / SW3 |
| G0 | V03a | Open a numbered clip independently | SW3 / SW1 |
| G0 | Q02a | Verify the complete synthetic journey | SW3 / SW1 + SW2 |
| G1 | V01b | Audit permitted frame indices against timestamps | SW1 / AI1 |
| G1 | D02 | Preserve grade origins and review segment limits | AI1 / SW1 |
| G1 | D03 | Freeze parent splits and approved sample inventory | AI1 / AI2 + AI3 |
| G1 | A00 | Demonstrate preprocessing parity | AI2 / SW1 + AI3 |
| G1 | Q04a | Measure decode and permitted pilot compute | SW1 / AI2 |
| G2 | B01b | Handle pause, seek, case switches and recovery | SW2 / SW3 |
| G2 | V02b | Reset past-only windows when the timeline changes | SW1 / AI2 |
| G2 | B02 | Bound worker queues and reject stale estimates | SW2 / AI2 |
| G2 | B03b | Review and implement card eligibility and re-arming | SW2 / AI3 |
| G2 | B04b | Recover saved events after write or connection faults | SW2 / SW3 |
| G2 | V03b | Verify clip boundaries on permitted replay | SW1 / SW3 |
| G2 | A01 | Train, validate, export and reload ResNet50 | AI2 / AI3 |
| G2 | A04a | Connect the baseline through the shared estimate interface | AI2 / SW2 |
| G2 | Q02m | Demonstrate the first validation card from a model | SW3 / AI2 + SW1 |
| G2 | Q02b | Preserve baseline fault tests for all variants | SW3 / SW2 |
| G3 | A02 | Train a unidirectional LSTM with ResNet50 features | AI2 / AI3 |
| G3 | A03 | Implement and train a causal TSM | AI3 / AI2 |
| G3 | A04b | Switch all variants behind one interface | AI3 / SW2 |
| G3 | Q01 | Lock independent review opportunities or a limited proxy | AI3 / AI1 |
| G3 | Q03a | Select model and freeze policy on validation | AI3 / AI1 + AI2 |
| G3 | Q03b | Compare once on sealed surgeries | AI3 / AI1 |
| G4 | Q04b | Measure 1× replay, latency and clip behavior | SW1 / AI3 |
| G4 | R01 | Rehearse and package with a second operator | SW3 / SW1 + SW2 |

## Extension decision

Keep the [hybrid design](../ARCHITECTURE.md) optional. Introduce each additional source only when its identity, timing, provenance, split and mask decisions can be verified. Protect the independent specialist path throughout.
