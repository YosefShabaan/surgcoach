# 05 · CholeCANE

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../PROJECT_STATUS.md)

**Readiness** · P2 · External-domain inventory only. Evaluation has not run.

**Purpose** · Assess generalization to a separate source after model and policy freeze.

## Inputs and evidence

Keep external clips, native annotation lists, original source partitions and parent operations distinct. The CholeCANE table was carried from the frozen V2.0 data for the candidate reconstruction. The external partition is `ood_test`.

**Evidence trail** · Notebook 05, section 08 media sample, separate V2.1 domain and history summaries. There is no new numbered notebook for this page. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Inventory | 30 operations and 59,996 external rows. | Inventory count only. Do not add these to the internal training sample count. |
| Media sample | 7/7 selected clips from a single source recording decoded, totaling 1,259 frames. | Six clips contained 180 frames and one contained 179. The sample does not establish corpus-wide coverage. |
| Action history | 59,701 complete three-step histories, 60 short starts and 235 incomplete after gaps. 58,113 sixteen-step histories complete. | Historical list membership does not certify clip timing. |

## Checks on the real table, 23 December 2026

The full action table reproduces 59,996 rows, 30 operations and the history counts above. The 1,788 unlisted seconds are classes that the source leaves out of its benchmark. They are not lost labels. The team's download report covers all 61,784 clips, with 300 decoded, so the seven-clip sample is no longer the only media evidence.

Each clip checked so far contains one second after its labelled second. The [protocol](../archive/research/M08_EXTERNAL_PROTOCOL.md) says how to cut it. Only a part of the clip registry could be read, so the pattern still needs a full check.

## Cleaning decisions and open risks

- A historical native training tag does not grant permission to use a clip for the project training split. Exclude this domain from calibration, model selection and tuning.
- Record the previously accessed sample and its impact on evaluation independence. Keep media integrity work distinct from outcome inspection. Do not inspect held-out examples to optimize a model.

## Remaining work and dependencies

- [ ] [M08 #32](https://github.com/YosefShabaan/surgcoach/issues/32) · Verify rights, parent independence and coverage in the intended scope. Audit source clocks and match clips to their annotations. Record the freeze date, model identity, metrics, abstention rule and exclusions.

## Draft protocol

The [M08 protocol](../archive/research/M08_EXTERNAL_PROTOCOL.md) proposes the order of work, measures and freeze form. `surgcoach.research.external_coverage` produces the coverage register from private rows and the causal part of a clip.

## Validation and definition of done

- Reconcile 59,701 + 60 + 235 = 59,996. Verify zero admissions to training and zero use for threshold tuning. Keep native gaps intact.
- Predefine supported action labels, per-operation coverage, eligible-denominator rules and handling of unknowns. Report an unavailable comparison where semantics cannot be aligned.

**Release decision** · External evaluation requires an independently authorized evaluation scope and a frozen model. Incomplete coverage must remain visible. No external score is claimed.

**Next action** · AI3 with SW1 — Draft the coverage register and list the unsampled media without running an evaluation.
