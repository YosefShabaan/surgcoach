---
name: pr-review
description: "Review a SurgCoach pull request against its real base and report evidence, regressions and privacy risks."
---

# Pr Review

Check base and head revisions, intended issue and allowed paths. Review the full diff including removals, notebook outputs, new binary files and public text. Do not quote sensitive removed lines. Check stacked changes against docs/REVIEW_BASELINE.md.

Run the smallest relevant tests first, then the agreed suite on the head. Compare failures with the same interpreter on the base. Check split, causal and eligibility invariants. Distinguish introduced failures from inherited failures and missing dependencies.

Return findings ordered by impact, file and line, reproduction, result and rollback. No finding is also a valid result. Note untested areas. Identify self-checks accurately. Require a separate reviewer when the issue calls for independent evidence. Do not post, approve or merge unless the user explicitly requests that action.
