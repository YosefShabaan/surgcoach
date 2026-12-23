---
name: dataset-validation
description: "Verify cache integrity, dataset loading, preprocessing parity, and task masks using synthetic or authorized inputs."
---

# Dataset Validation

Identify the active loader, release, and [DATA_PLAN.md](../../../docs/DATA_PLAN.md) task before testing. Check trusted source digests, tar paths, dimensions, frame counts, RGB decode, corrupt frames, and stale readiness markers in a disposable directory. Preserve any existing cache.

Compare offline and replay preprocessing at the exact same frame, timestamp, and transform settings (including `854x480` and `1920x1080` aspect/resize paths; never use `RandomHorizontalFlip`). Check class support, whole-surgery holds, explicit-zero provenance, unknown labels, missing history, absent-task zero-denominator loss safety, and fail-closed empty joint subsets. A successful image decode alone never proves source identity.

Report synthetic and real results separately; synthetic cache, tar, and parity tests remain `READY` even when real media is gated. Before a real cache test, state the script or notebook, dataset, expected read/storage volume, and destination; start with one permitted training recording and never extract all data by default.
