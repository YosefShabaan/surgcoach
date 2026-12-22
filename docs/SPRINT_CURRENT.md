# Current sprint | First independent review

**Start with [S51 #4](https://github.com/YosefShabaan/surgcoach/issues/4) and [S53 #6](https://github.com/YosefShabaan/surgcoach/issues/6).** The repository setup supports the existing data sprints. It does not reset them. Data Sprint 5 is active. Small Sprint 6 checks can run alongside it. [All 32 work items](DATA_PLAN.md#task-register) · [Live issues](https://github.com/YosefShabaan/surgcoach/issues)

## Resume the current work

Read the [active task](../CURRENT_TASK.md) and [last handoff](../SESSION_HANDOFF.md). The public check at `35036aa` was reproduced. Continue the outstanding independent evidence check and S53 arrangements. The public check alone cannot close S51.

## Start in Antigravity

1. Open the repository root. [Set up Carbon High and Helium High](ANTIGRAVITY.md#model-setup), then use the [S51 first prompt](ANTIGRAVITY.md#first-prompt) only if a new public check is needed. Keep this run read-only.
2. Compare the report to the [public baseline](ANTIGRAVITY.md#interpret-the-result). Hand the private checks to the authorized operator. AI3 can arrange S53 in parallel. Do not close S51 on the public report alone.
3. Use [Neon Extra in a fresh conversation](ANTIGRAVITY.md#review-with-neon) for a disputed result or a critical diff. Draft R11 if useful. Its implementation depends on S52, S53 and S54 and confirmation of the candidate tree.

## First ten working days

This is a planning window from team availability. Day ten is a review point. Model training has no start date.

| Window | Data and review owner | Engineering work in parallel | Deliverable |
| --- | --- | --- | --- |
| Day 1 | AI1 checks S51. AI3 arranges S53. | SW1 repeats the candidate and default-branch checks separately. | Evidence by revision, package inventory and reviewer availability. |
| Days 1–3 | AI1 checks [S52 #5](https://github.com/YosefShabaan/surgcoach/issues/5). SW1 reconciles [S54 #7](https://github.com/YosefShabaan/surgcoach/issues/7). | Prepare [S55 #8](https://github.com/YosefShabaan/surgcoach/issues/8) and estimate the one-recording run in [K01 #14](https://github.com/YosefShabaan/surgcoach/issues/14). | Private rights register, reproducible counts, separate integration routes and a costed run card. |
| Days 2–4 | AI1 and AI3 design [R11 #9](https://github.com/YosefShabaan/surgcoach/issues/9). Only after prerequisites, run [R12 #10](https://github.com/YosefShabaan/surgcoach/issues/10). | Use synthetic controls to reject bad decision files. | Versioned protocol, six decisions and revised capacity estimate. |
| Days 4–7 | Review batches for [R13 #11](https://github.com/YosefShabaan/surgcoach/issues/11) when the pilot is stable. | SW1 and AI2 run [K02 #15](https://github.com/YosefShabaan/surgcoach/issues/15) and [K03 #16](https://github.com/YosefShabaan/surgcoach/issues/16) if real access is available. | Adjudication counts, verified cache and parity evidence. |
| Days 8–10 | AI3 leads [R14 #12](https://github.com/YosefShabaan/surgcoach/issues/12). AI1 prepares [R15 #13](https://github.com/YosefShabaan/surgcoach/issues/13) after policy lock. | Recheck provenance, failure behavior and remaining gaps. | Coverage and validation decision with owners and next dates. |
| After gates | AI1 prepares [K04 #17](https://github.com/YosefShabaan/surgcoach/issues/17). AI3 reviews [K05 #18](https://github.com/YosefShabaan/surgcoach/issues/18). | Independently replay two builds before any trial. | Recorded scope for a limited experiment or a hold with remediation. |

After the pilot estimate the remaining reviewer days as (63 × measured mean minutes + expected adjudication and setup minutes) / available reviewer minutes per day. Revisit the pilot if the decision rule changes. If a reviewer is unavailable, continue the READY rows in [the blocker register](BLOCKER_REGISTER.md).

## Roles and handoff

- AI1 owns data and release provenance. AI2 owns preprocessing, ResNet50 and LSTM. AI3 coordinates quality, independent review and TSM.
- SW1 owns the clock, decoding and cache. SW2 owns session events and policy. SW3 owns the interface and end-to-end testing. The qualified reviewer decides visibility and ambiguous limits.
- S52 maps to D01, S53 to Q00, R11–R15 to D02 and D03, K01–K05 to V01b, A00, Q04a and the A01 decision. See [the product map](MASTER_PLAN.md).

Keep blocked tasks open and record them in the register. A completed code review does not imply label approval. Account assignments require a confirmed team mapping.

## Plan 1.8 dependency changes

[M07 #31](https://github.com/YosefShabaan/surgcoach/issues/31) covers real native-source loader parity and precedes [M05 #23](https://github.com/YosefShabaan/surgcoach/issues/23). [X06 #33](https://github.com/YosefShabaan/surgcoach/issues/33) covers the VQA input path and precedes [X03 #26](https://github.com/YosefShabaan/surgcoach/issues/26) and [X07 #34](https://github.com/YosefShabaan/surgcoach/issues/34). [M06 #30](https://github.com/YosefShabaan/surgcoach/issues/30) · [M08 #32](https://github.com/YosefShabaan/surgcoach/issues/32) · [X08 #35](https://github.com/YosefShabaan/surgcoach/issues/35) · [X09 #36](https://github.com/YosefShabaan/surgcoach/issues/36) have independent source-specific deliverables. None changes the first ten working days of V1.
