# 09 · SLAM / LaparoMotion

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../SPRINT_CURRENT.md)

**Readiness** · P3 · Archive indexing complete. Limited media sample. Group-independent evaluation blocked.

**Purpose** · Investigate motion and tracking only after defining a measurable task and verifying that the required reference signals are available.

## Inputs and evidence

Retain archive, path, parent group, clip ID, native split, loop and artifact flags. Record timing, motion targets and camera metadata only when supported by the source.

**Evidence trail** · Notebook 09, section 01 archive audit and section 02 media sample. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Paths | 4,097 paths matched the archive inventory. | A path match does not prove successful decode. |
| Groups | All 34 parent groups occur in each of the three native partitions. | Native partitions cannot support a claim of unseen-parent generalization. |
| Flags | 199 loop flags and 27 positive artifact flags. | Flags need a task-specific inclusion decision. |
| Media | Nine clips decoded completely, covering 272 frames in the smallest RAR archive. | No conclusion about the other archives. |

### Grouped split proposal for X05

`grouped_split` assigns whole parents, never clips. It ran on the project's clip registry on 22 December 2026. The registry covers all 4,097 clips. Folder and table parent IDs agreed for each one, and no two clips had identical bytes. This is a proposal for AI3 to review. It leaves the native and frozen V1 splits unchanged and links no clip to a V1 surgery.

- **Rule** · 22, 6 and 6 parents. Each class needs at least two parents in every partition. Seed 20261222, 20,000 seeded trials, lowest squared error in class share. No image or model output was used.
- **Limit** · Three parents per class was not reached, because only eight parents contain the rarest class. One parent holds 943 clips and sits in training. Report results per parent as well as per clip.
- **Assignment** · Kept outside this repository with the restricted project files. The code reproduces it from the registry.

| Class | Train clips (parents) | Validation clips (parents) | Test clips (parents) |
| --- | --- | --- | --- |
| AbdominalEntry | 164 (13) | 29 (4) | 58 (3) |
| HookCut | 508 (16) | 119 (4) | 171 (3) |
| LocPanoView | 276 (12) | 54 (2) | 66 (4) |
| Needle | 268 (4) | 134 (2) | 69 (2) |
| PanoView | 115 (14) | 31 (3) | 34 (2) |
| Suction | 647 (17) | 144 (5) | 242 (5) |
| UseClipper | 770 (16) | 105 (4) | 93 (4) |
| All | 2,748 (22) | 616 (6) | 733 (6) |

No parent is shared. In the native split, all 34 parents appear in all three partitions.

## Cleaning decisions and open risks

- Preserve the original partitions as provenance. Do not randomly split neighboring clips, mutate the frozen V1 split or link unrelated cases automatically.
- Do not assume pose ground truth, motion units or camera calibration. Choose the task after checking the available signals. A documented feasibility hold is a valid outcome.

## Remaining work and dependencies

- [ ] [X05 #28](https://github.com/YosefShabaan/surgcoach/issues/28) · Create a separate grouped proposal and verify that no parent appears in multiple partitions. Quarantine unresolved paths or parent relationships.
- [ ] [X09 #36](https://github.com/YosefShabaan/surgcoach/issues/36) · Verify remaining archives in bounded reads. Record media and timestamp integrity, available camera and motion metadata, loop policy and missing targets. Define a task and build a loader only when justified.

## Validation and definition of done

- Reconcile every indexed path as validated, excluded or pending with counts per archive. Verify split disjointness and temporal order through a gap, a loop and an artifact case.
- For a feasible task, demonstrate a batch with traceable targets and fixed units. Otherwise record the missing prerequisite without fabricating supervision.

**Release decision** · No claim of full media coverage or independent motion performance until the intended scope is verified.

**Next action** · AI1 with AI3 — Design the grouped split proposal before selecting clips for a task.
