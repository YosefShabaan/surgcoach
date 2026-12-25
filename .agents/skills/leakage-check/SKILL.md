---
name: leakage-check
description: "Check the operation split, future frames, joins and answer leaks before a SurgCoach data or evaluation change."
---

**Split** · Group by operation, with every derived file. Train, validation and test must not share one. Use the frozen split. Do not open test content to check it.

**Time** · Compare exact frame numbers or times. Never round a cutoff up to a whole second. Replace everything after a chosen moment and assert that earlier outputs stay the same. Cover the first frame, a gap, a pause, a seek and a change of recording. A missing slot stays masked.

**Labels** · Build the exclusion map before filtering, so that a contested second never returns as background. Test intervals that touch, nest, reverse and conflict.

**Retrieval** · Filter by case, split, origin and time, and remove the question itself and its variants, before any ranking. Change the hidden answers and assert the same ranking.

Report totals or a small made-up counterexample. Say what you could not check.
