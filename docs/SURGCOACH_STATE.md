# SurgCoach | Public checkpoint

Updated 22 December 2026. This page is safe to share with the engineering team. The detailed operating log, access records, case-level decisions and review queues stay in controlled project storage.

## Scope and current decision

The first application is human review of recorded laparoscopic cholecystectomy at 1× playback. A causal Two Structures specialist estimates a segment-level grade. A deterministic policy can propose review moments. The application does not provide clinical clearance.

- The first four data sprints completed their inventory and audit scope. Sprint 5 is in progress. Only synthetic parts of Sprint 6 have run.
- The baseline on the default branch includes V1.0 and V2.0 artifacts. The separately tested V1.1, V2.1 and V3.1 candidates are local review work. The V3.0 change is tracked in [PR 3](https://github.com/YosefShabaan/surgcoach/pull/3).
- The local combined candidate passed 50 engineering tests. Current real V1 supervision and joint V2 eligibility are both zero. Training and evaluation remain blocked.
- Preserve the surgery-level split, holds and unknown labels. During replay only past and current evidence may be used. Keep the final test set sealed.

## Next work

Reproduce the candidate in isolation, verify provenance, arrange independent review of segment boundaries and visibility, and check a permitted training recording for cache and replay parity. Keep the integration, retrieval and model work behind their own readiness checks.

Public changes should include aggregate evidence only. Keep links to personal storage, raw media, clinical records and private paths outside the repository.
