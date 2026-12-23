---
name: experiment-review
description: "Review experiment eligibility, approval gates, and fair comparison of SurgCoach frame and causal temporal baselines."
---

# Experiment Review

Check `K05`, active owner policy in [DECISIONS.md](../../../docs/DECISIONS.md), release digests, train and validation permissions, parent separation, and class support per surgery first. If real execution is gated, document the missing evidence in [BLOCKER_REGISTER.md](../../../docs/BLOCKER_REGISTER.md), do not launch training or evaluation, and complete the design and synthetic comparability review anyway.

For `A01`, `A02`, and `A03`, compare decision anchors, warm-up windows, preprocessing, random seeds, training budget, sampling, loss masking, temporal direction, and aggregation. Confirm future-mutation invariance tests and validation-only selection. Keep sealed `test` strictly unopened.

Report comparability risks and the minimum correction per variant. Specify segment- and surgery-level metrics (`macro-F1`, ordinal `MAE`, grade `0-vs-2` confusion, false-alert rate on grade `0/1` windows), coverage, latency, and review-card outcomes. Clearly label proposals and distinguish abstention from accuracy.
