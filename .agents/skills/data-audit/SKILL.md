---
name: data-audit
description: "Audit one SurgCoach data source or reviewed release and distinguish measurements from missing evidence."
---

# Data Audit

Identify the source, intended task, revision, split and authorization. Read docs/DATA_PLAN.md and the matching contract. Start with a synthetic example and an invalid example. Do not fetch private data from links or execute a notebook for this check.

When permitted inputs are available, reconcile inventory totals by unit, source version, missingness, valid bounds, grade origin, holds and eligibility. Check derived rows against immutable inputs. Separate unavailable, skipped and unknown observations from negatives. Keep all row-level work private.

Return a compact table of expected and observed aggregates, evidence scope, discrepancies and issue IDs. If provenance or rights are absent, research the original publication and official documentation first. If the gap remains, record it in docs/BLOCKER_REGISTER.md and continue the other checks. Never grant a label or training approval.
