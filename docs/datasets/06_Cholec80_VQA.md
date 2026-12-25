# 06 · Cholec80-VQA

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../PROJECT_STATUS.md)

**Readiness** · P2 · Both forms indexed. Equivalence and visual grounding remain under review.

**Purpose** · Build question answering examples for surgical scenes and avoid duplicate or answer-bearing evidence.

## Inputs and evidence

Keep the native recording, frame, question, answer, formulation, question type and occurrence. Classification and Sentence are distinct source representations.

**Evidence trail** · Notebook 06, section 01, the V3.0 aggregate and source-specific QA checks. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Inventory | 43,182 classification and 43,182 sentence records from 40 operations. 86,364 combined rows. | The row count does not give the number of independent questions. |
| Naive pairing | 38,408 positions differed in the line-order comparison. | Line order is unsuitable as a join key. |
| Candidate pairing | 8,571 frame-and-text matches including multiplicity, of which 7,538 keys are one-to-one. | Keep ambiguous groups. Do not match by position or collapse answers automatically. |
| V3.0 inventory | Each form has 28,044 train, 6,062 validation and 9,076 test rows. | These are release counts, not an assessment of suitability. |

## Cleaning decisions and open risks

- Preserve source variants and their intended tasks. Confirm the frame index and allowed image cutoff before treating a question as grounded.
- Keep query records, reference answers and variations of the same question out of evaluation evidence. The same exclusion applies across corpora.

## Remaining work and dependencies

- [ ] [X01 #24](https://github.com/YosefShabaan/surgcoach/issues/24) · Classify paired, unmatched, repeated and conflicting records. Analyze question types and answer frequency on permitted development data. Check duplicates against SSG-VQA.
- [ ] [X06 #33](https://github.com/YosefShabaan/surgcoach/issues/33) · Validate real frame lookup, tokenizer, masks and prompt/target isolation on permitted examples. Define how a class answer and a sentence are scored.
- [ ] [X02 #25](https://github.com/YosefShabaan/surgcoach/issues/25) · Create an independent, timestamped evidence pool before testing retrieval.
- [ ] [X03 #26](https://github.com/YosefShabaan/surgcoach/issues/26) · Compare retrieval on versus off using identical eligible validation questions.

## Prepared tools

Tested on synthetic rows. The audit also ran on all 86,364 source rows on 23 December 2026. It gave 7,538 one-to-one keys, 997 ambiguous keys and no blank or conflicting answer. See [Data readiness](../archive/DATA_READINESS.md#new-findings). The two held operations supply 3,292 training rows, which must be excluded.

- `surgcoach.research.question_audit` groups rows by verified parent, frame and normalized question. `pair_forms` counts one-to-one, ambiguous and unmatched families between the class and sentence forms. Line order is never used.
- `audit_summary` returns aggregate counts only. Rows with a wrong split, unknown parent or blank text are set aside first. Two different answers among the remaining rows of one form exclude every row of that family. A class answer and a sentence answer are never compared.
- `surgcoach.research.evidence_pool` accepts only origins on a closed list, checked before indexing, and filters before ranking. The two listed names are placeholders for synthetic tests. No real evidence source is approved under D06. An empty result means abstain.

**Run order** · Verify the parent map and the frame clock first. Then run the audit on training rows. The recorded 8,571 matches and 7,538 one-to-one keys used an earlier text rule, so explain any difference before replacing them.

## Validation and definition of done

- Reconcile 28,044 + 6,062 + 9,076 per form. No parent operation or equivalent question family may cross partitions in the accepted sample.
- Verify one authorized example per form against its native frame and one synthetic missing or future frame rejection. Mutating reference answers must not change the retrieved evidence.

**Release decision** · Require a verified mapping policy, sample parity, separate target handling and independent evidence before claiming retrieval benefit.

**Next action** · AI3 with AI1 — Build a variant reconciliation report with separate denominators for rows, keys and operations.
