---
name: leakage-check
description: "Verify surgery-level splits, temporal joins, overlap exclusions, and reference-answer isolation before SurgCoach data or eval changes."
---

# Leakage Check

Use the relevant contract, [DECISIONS.md](../../../docs/DECISIONS.md), and [DATA_PLAN.md](../../../docs/DATA_PLAN.md). Check frozen split membership (`splits_v1.json`) and grouping by parent operation including all derivatives. Verify strict disjointness across `train`, `val`, and sealed `test` (and `ood_test` separation) without opening held-out content. Confirm exposure exclusions are applied at the whole-recording level and that sealed `test` is never tuned on, inspected for errors, or used to fit statistics.

Use synthetic intervals that touch, nest, reverse, and conflict. Build exclusion coverage before filtering eligible rows so no contested or overlapping second ever returns as `background_calot`. For retrieval (`D06`), filter case, domain, split, allowed origin, `timestamp <= cutoff`, self-hits, same-frame siblings, and normalized/variant duplicates **before** tokenization, IDF calculation, and top-k ranking. Mutate hidden reference answers and assert ranking invariance.

Return exact counts or a minimal synthetic counterexample for each applicable check. Describe unavailable evidence explicitly and block only the affected use (continuing independent synthetic validation). Never publish real identifiers, offsets, or raw questions.
