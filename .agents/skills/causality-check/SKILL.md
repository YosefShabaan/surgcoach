---
name: causality-check
description: "Verify replay clocks, sample windows, and retrieval cutoffs for future leakage, missing-history masks, and stale session results."
---

# Causality Check

Trace presentation time from the displayed frame through sample selection, preprocessing, prediction, and event commit against [ARCHITECTURE.md](../../../docs/ARCHITECTURE.md). Compare exact frame or time-base units (`PTS` / exact frame index); never floor a subsecond cutoff to a whole second in a way that admits same-second future frames.

Use numbered synthetic frames covering the first frame, warm-up, a gap, same-second future frames, seeks, pause clock freeze, recovery, and a case switch. Replace all future content after a chosen anchor and assert earlier features, estimates, and eligible evidence remain unchanged. Verify missing slots stay explicitly masked and incremented session generations reject stale cards and reset windows.

Report the cutoff, observed maximum evidence time, mutation result, and any untested path. Use private footage only in a separately authorized run; keep synthetic causal verification independent of real media gates.
