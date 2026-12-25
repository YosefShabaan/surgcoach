# 07 · SSG-VQA

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../PROJECT_STATUS.md)

**Readiness** · P2 · Blank-answer exclusion is complete for V3.0. Variant and image validation remain open.

**Purpose** · Use scene-graph questions for surgical scene understanding and test how robustly the model handles different formulations.

## Inputs and evidence

Preserve native question files, variant name, answer, frame identity and candidate parent mapping. Keep the original and filtered inventories separately versioned.

**Evidence trail** · Notebook 07, section 01 and V3.0 summary fields `per_dataset_counts` and `dropped_invalid_rows`. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Source | 1,004,907 input rows under 50 native video identifiers. | The five variant pairs map to 45 candidate parent groups. Retain the source names privately. |
| Completed filter | 2,780 blank answers excluded from V3.0, leaving 1,002,127 rows. | The blank count belongs to the original inventory. It is not a second exclusion from the release. |
| Release distribution | 668,766 training, 166,382 validation and 166,979 test rows. | One operation can also occur in another VQA source. Do not add operation counts across datasets. |

## Cleaning decisions and open risks

- Retain the reason for each exclusion. Preserve multiple formulations and flag conflicting answers rather than choosing the last variant.
- The reported parent grouping is a candidate identity map. Verify equivalence, original frame identity and cross-source exposure before admission.

## Remaining work and dependencies

- [ ] [X01 #24](https://github.com/YosefShabaan/surgcoach/issues/24) · Reconcile the five variant pairs, count same-frame duplicates and conflicts, inspect permitted answer/type distributions and verify blank handling. Check cross-source duplicates with Cholec80-VQA.
- [ ] [X06 #33](https://github.com/YosefShabaan/surgcoach/issues/33) · Specify tokenizer and vocabulary origin, truncation and padding behavior, target isolation, image matching and batches for accepted examples.
- [ ] [X02 #25](https://github.com/YosefShabaan/surgcoach/issues/25) · Prevent old or clean variants from serving as evidence for one another.
- [ ] [X03 #26](https://github.com/YosefShabaan/surgcoach/issues/26) · Report answer quality separately from evidence coverage and abstention.

## Prepared tools

`surgcoach.research.question_audit` is tested on synthetic rows and was not run on the source files. Give each of the five pairs one parent and two variant names. The summary then counts conflicts, repeats and families shared with Cholec80-VQA. A shared family is found only when both sources use one verified frame clock. Different wording of one question stays in separate families and needs a manual sample.

## Validation and definition of done

- Check 1,004,907 − 2,780 = 1,002,127. Require zero empty answers in accepted targets. The three split counts must sum to the release inventory.
- Verify native image mapping, no future evidence, no reference text in prompts, and consistent grouping for derivatives. Compare answer and question types on permitted records.

**Release decision** · Require traceable parent and variant decisions plus a tested input path. Successful blank filtering alone cannot authorize training.

**Next action** · AI3 with AI1 — Verify the existing filter by count and start the five-pair conflict review.
