---
name: causality-check
description: "Review replay, sample windows and retrieval cutoffs for future information and stale session results."
---

# Causality Check

Trace presentation time from the displayed frame through sample selection, preprocessing, prediction and event commit. Compare exact frame or time-base units. Avoid flooring a cutoff to a second.

Use numbered synthetic frames. Cover the first frame, a gap, same-second future frames, seeks, pause, recovery and a case switch. Replace all future content after a chosen anchor. Earlier features, estimates and eligible evidence must be unchanged. Verify missing slots are masked and old generations cannot emit cards.

Report the cutoff, observed maximum evidence time, mutation result and any untested path. Use private footage only in a separately scoped run.
