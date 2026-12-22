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
