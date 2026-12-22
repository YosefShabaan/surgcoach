---
name: leakage-check
description: "Check surgery splits, temporal joins, overlap exclusions or reference-answer leakage before a SurgCoach data or evaluation change."
---

# Leakage Check

Use the relevant contract and docs/DECISIONS.md. Check frozen membership and grouping by parent operation including all derivatives. Verify disjointness without opening held-out content. Confirm exposure exclusions are applied at whole-recording level.

Use synthetic intervals that touch, nest, reverse and conflict. Build exclusion coverage before filtering eligible rows. Ensure no contested second returns as background. For retrieval, exclude disallowed origins, self, same-frame siblings and normalized duplicates before tokenization, IDF and top-k. Mutate hidden answers and check ranking invariance.

Return counts or a minimal synthetic counterexample for each applicable check. Describe unavailable evidence explicitly and block only the affected use. Never publish real identifiers, offsets or questions.
