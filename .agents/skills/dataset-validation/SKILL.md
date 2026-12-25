---
name: dataset-validation
description: "Audit a SurgCoach source, cache or loader on made-up or authorized data."
---

**Before** · Name the source, version, task, split and permission. Read docs/DATA_CONTRACT_v1.md or v2 and the guide in docs/datasets/. Start with one valid and one broken made-up example.

**Source** · Compare totals, missing values, bounds, label origin and holds with the original files. Missing, skipped and unknown are not negatives.

**Cache and loader** · Check digests, paths, sizes, frame counts and decoding in a temporary folder. A decoded image does not prove which recording it is. Check window order, masks, holds, class support and tasks without labels. Preprocessing must be equal in training and replay.

Report made-up and real results apart, and samples as samples. Never approve a label or training.
