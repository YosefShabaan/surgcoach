---
name: dataset-validation
description: "Verify cache integrity, dataset loading, preprocessing parity and task masks with authorized or synthetic inputs."
---

# Dataset Validation

Identify the active loader and release before testing. Check trusted source digests, tar paths, dimensions, counts, corrupt frames and stale readiness markers in a disposable directory. Preserve any existing cache.

Compare offline and replay at the same frame, timestamp and transform settings. Check class support, whole-surgery holds, explicit-zero provenance, unknown labels, missing history and absent-task denominators. Confirm a requested joint subset fails closed if empty. A successful image decode alone does not prove source identity.

Return synthetic and real results separately. Before a real cache test state notebook or script, dataset, expected read volume and destination. Start with one permitted training recording. Never extract all data by default.
