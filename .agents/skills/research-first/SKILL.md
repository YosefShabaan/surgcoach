---
name: research-first
description: "Conduct primary-source scientific and technical research before escalating a Category B SurgCoach question or blocker."
---

# Research First

Follow [RESEARCH_PROTOCOL.md](../../../docs/RESEARCH_PROTOCOL.md) and [DECISION_POLICY.md](../../../docs/DECISION_POLICY.md) whenever a technical, dataset, annotation, or modeling question cannot be answered from repository files alone.

## Evidence Hierarchy

Investigate sources in strict priority order:

1. Original peer-reviewed papers, methods sections, supplementary tables, and DOIs.
2. Official dataset records, schema tables, licenses, and release notes.
3. Official preprocessing, conversion, and evaluation codebases from the dataset authors.
4. Peer-reviewed follow-on benchmarks and systematic evaluations.
5. Safe, reproducible local synthetic experiments isolating the mechanism under study.
6. Secondary summaries or blog posts for discovery only, never as sole evidence.

## Workflow

1. State the exact research question, the affected task IDs in [DATA_PLAN.md](../../../docs/DATA_PLAN.md), and the assumption being tested.
2. Retrieve and verify primary sources; record exact authors, venue, year, DOI or public URL, license, and protocol facts (e.g., annotator counts, IAA metrics, clock resolution, rubric definitions, official truncation rules).
3. Cross-check repository docs and code against primary sources to catch internal contradictions, self-imposed requirements, or naive projection bugs.
4. Enumerate concrete alternatives (including the current baseline and minimal safe alternatives) rather than presuming a single path.
5. Compare every alternative in a compact matrix covering scientific validity, benchmark alignment, noise/occlusion risk, leakage and causality impact, graduation-project feasibility, and timeline/effort.
6. Clearly separate verified primary-source facts, repository observations, secondary claims, and remaining uncertainty.
7. If the choice resolves cleanly inside `Category A` engineering boundaries, implement and verify it. If it remains a `Category B` recommendation requiring owner policy approval (`Category C`), format the 8-part brief required by [DECISION_POLICY.md](../../../docs/DECISION_POLICY.md) and continue independent `READY` tasks.

## Boundaries

Never invent citations, DOIs, URLs, sample counts, or unrun experiment results. Never access restricted storage, private links, or sealed `test` surgeries during literature or protocol research. Never use literature precedent to silently bypass an active `Category C` owner decision, a `Category D` clinical review requirement, or fail-closed approval guards.
