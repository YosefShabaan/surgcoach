# 10 · SurgViVQA

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../SPRINT_CURRENT.md)

**Readiness** · P3 · External colonoscopy inventory indexed. External study deferred.

**Purpose** · Measure out-of-domain behavior and appropriate abstention independently of the gallbladder task.

## Inputs and evidence

Keep in and out resources separate by native video, question type, ID, time window and occurrence. The source covers colonoscopy. Both variants belong to `ood_test` only.

**Evidence trail** · Notebook 10, section 01 and V3.0 external-domain summary. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Per file | 5,200 rows and 3,750 unique native IDs. | Repeated IDs require an occurrence-aware check. They are not automatically duplicate rows. |
| Joint inventory | 10,400 records, six videos and 20 question types. | The two resources are variants, not separate groups of six independent videos. |

## Cleaning decisions and open risks

- Verify how in and out relate to each window and the available frames. Preserve each variant and flag unresolvable ID collisions. Do not use external questions to tune thresholds or choose a model.
- Out-of-domain status alone does not make every question unanswerable. Require independent answerability evidence for a justified abstention score.

## Remaining work and dependencies

- [ ] [X01 #24](https://github.com/YosefShabaan/surgcoach/issues/24) · Reconcile repeated IDs and question families, review empty or contradictory answers and verify source provenance.
- [ ] [X06 #33](https://github.com/YosefShabaan/surgcoach/issues/33) · Reuse only the validated input interface. Bind images and questions by the native time window.
- [ ] [X07 #34](https://github.com/YosefShabaan/surgcoach/issues/34) · Lock the independent external evaluation protocol after model freeze. Define attempted-answer quality, coverage and justified abstention by question type.

## Prepared tools

`surgcoach.data.question_audit` can count repeats and conflicts between the two resources once each window has a verified start frame. It does not compare window ends. Keep these rows in a separate run with the `ood_test` split.

## Validation and definition of done

- Require the two file counts to reconcile, zero inclusion in in-domain development and no reference answers in evidence. Check an authorized window and an artificial future-frame rejection.
- Report available denominators by variant. If evidence for answerability is absent, mark that metric unavailable.

**Release decision** · Evaluation only after separate authorization, model freeze, input verification and preregistration of the metrics.

**Next action** · AI3 with AI1 — Define the occurrence-aware join and answerability review before any external scoring.
