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
1. **Explore, Plan, Continue:** Inspect the relevant files and record a short plan. Do not wait for approval on category A work. Follow [the execution policy](docs/AUTONOMOUS_EXECUTION.md), [the decision policy](docs/DECISION_POLICY.md) and [the research protocol](docs/RESEARCH_PROTOCOL.md) for research, escalation and choosing the next task.
2. **Verify changes:** Test affected behavior and run the project checks (including `scripts/verify_reproducibility.py`, which complements PR `#41`'s `scripts/verify_digests.py` for public manifest parity and synthetic V1/V2 determinism). Compare failures with the same base environment. Record inherited failures separately. Fix new regressions before integration.
3. **Keep Diffs Focused:** Do not refactor unrelated modules or touch V2 files when working on V1 tasks.

## Start every SurgCoach session

1. Read [CURRENT_TASK.md](CURRENT_TASK.md) and [SESSION_HANDOFF.md](SESSION_HANDOFF.md) from this checkout first. Compare their active task, branch and evidence revision with the actual working tree. Read [status](docs/PROJECT_STATUS.md), [the sprint](docs/SPRINT_CURRENT.md) and the selected issue. Confirm the branch, revision, working tree and task dependencies. Treat release candidates, the default branch and PR 3 as separate trees.
2. Follow [the blocker register](docs/BLOCKER_REGISTER.md) for the next eligible data task. Continue independent work while reviews or decisions are pending. Coordinate edits to shared files.
3. Separate source observations from authorization. A segment grade is not a frame label. Never infer a negative from missing, contested, invisible or skipped data. Never approve real labels, clear a hold or open training on the basis of tests alone.
4. Keep raw data, per-case review queues, private links, user identifiers, secrets, media and local paths out of public changes, issues and logs. Check staged additions and notebook outputs. Report only aggregates. Default verification uses local synthetic inputs.
5. Before any real-data run, state the dataset and task, notebook or script, permission scope, estimated read and storage volume and a new output destination. Check the agreed scope. Never overwrite a frozen release.
6. Record measured results separately from earlier reports, proposals, skips and blockers. Update only the affected public status and decision entries. Follow [contribution guidance](CONTRIBUTING.md). Publish within the user’s authorization. Merges need explicit owner authorization.
7. Use English for engineering artifacts and Egyptian Arabic for explanations to the project lead when requested. Assist a human reviewer. Never present output as operative advice or clearance.

## Resume and save progress

- Inspect `git status --short --branch`, `git rev-parse HEAD` and local changes before editing. Check the current user request, tracker and checkpoint together. If state is inconsistent, reconcile it before acting on the affected task. Preserve existing edits. Do not reset the checkout, overwrite someone else's changes or replay completed work to recreate context.
- After each meaningful milestone, new blocker or change of direction, and before switching tools or running low on context, update [the active task](CURRENT_TASK.md) and [the handoff](SESSION_HANDOFF.md) together when in scope. Follow [the handoff checklist](.agents/skills/session-handoff/SKILL.md). Refresh while work is in progress because a sudden quota stop can prevent a final write.
- In read-only sessions, return the proposed updates in chat without editing. Report what is saved locally, committed, pushed or merged. A different machine sees only changes available on its checked-out branch. Publish only authorized, reviewed changes. Keep private evidence outside Git.
- If automatic discovery fails, open the relevant `.agents/skills/<name>/SKILL.md` from the actual repository root. Never assume another agent's chat, permissions, environment or uncommitted files are available.
