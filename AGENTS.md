# SurgCoach — Agent & Engineering Rules

## Project Context
SurgCoach is a Surgical Video Understanding Platform for recorded laparoscopic cholecystectomy videos evaluated at 1x playback speed with strict causal constraints.
- **V1 Scope (Active Priority):** `Cholec80` + `Cholec80-CVS` -> Two Structures Specialist (`0/1/2`) + deterministic Rule-Based Coach.
- **V2 Scope (Deferred):** `CholecT50`, `Cross-CholeAct`, multi-task Student AI, Teacher VLM, RAG. Do not couple V1 data or training pipelines to V2 datasets.

## Non-Negotiable Invariants
1. **Raw Data Is Read-Only:** Never write to, rename, or modify anything under `MyDrive/cholec`. All generated caches, manifests, and reports go to `MyDrive/SurgCoach` or local ignored cache directories.
2. **Zero Future Leakage (Causal Replay):** Every model, dataset window, and Coach rule must respect `playback_cutoff` (past + current frames only, never future frames).
3. **Surgery-Level Split Integrity:** Splits (`train / val / test`) are strictly by surgery/video ID. Never leak a surgery across splits. Never modify a frozen split file (`splits_v1.json`) without explicit user approval.
4. **Never Touch Sealed Test:** Do not tune thresholds, hyperparameters, or inspect error cases on `test` surgeries. Use `val` only.
5. **Label Semantics:** Keep `explicit_zero`, `background_calot`, `unknown`, and `excluded_overlap` explicitly tagged in manifests. Never silently drop or merge disputed rows without logging counts.
6. **Training Data Performance:** Never decode full 25 FPS MP4 streams inside a PyTorch training `Dataset.__iter__`. Training datasets must be map-style `torch.utils.data.Dataset` reading from the verified `1 FPS` frame cache so `DataLoader(shuffle=True)` mixes surgeries per mini-batch.
7. **Surgical Domain Augmentations:** Do NOT apply `RandomHorizontalFlip` to laparoscopic cholecystectomy frames (it inverts left/right anatomy). Use mild `ColorJitter`, `RandomResizedCrop`, and small `RandomRotation` (`<= 10 deg`).

## Codebase Conventions
- All reusable logic lives in `src/surgcoach/` (Python 3.12+, type hints, English code/docstrings/commits).
- `notebooks/` are thin Colab runners only (mount Drive, `git pull`, call functions from `src/surgcoach/` or `scripts/`).
- Every script that writes an artifact must be deterministic (fixed seed) and emit a `summary.json` with exact row/video counts and SHA-256 hashes.

## Required Agent Workflow
1. **Explore & Plan First:** For any non-trivial change, inspect the relevant files and present a concise plan before editing.
2. **Verify Every Change:** Always add or update unit tests in `tests/` and run `pytest tests/ -q` after edits. Do not consider a task complete until tests pass.
3. **Keep Diffs Focused:** Do not refactor unrelated modules or touch V2 files when working on V1 tasks.
