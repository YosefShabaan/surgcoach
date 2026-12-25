# X06 and X07: question input and external scoring

> **Archived 25 December 2026.** A study, not an approved rule. See [the status page](../../PROJECT_STATUS.md).

23 December 2026 · [X06 #33](https://github.com/YosefShabaan/surgcoach/issues/33) · [X07 #34](https://github.com/YosefShabaan/surgcoach/issues/34) · [Source guide](../../datasets/10_SurgViVQA.md) · Draft. No model has run and this file authorizes no evaluation.

## X06: question input

`surgcoach.data.vqa_protocol.encode_questions` accepts any tokenizer as a function. It pads, returns a mask and refuses a question that is too long. It has no parameter for an answer.

**Proposal for AI2** · Use the tokenizer that belongs to the chosen text encoder, with a limit of 64 tokens. The longest question in the two public SurgViVQA files has 14 words, and the authors also use a length of 64. Do not add a separate vocabulary. Fitting one on evaluation questions would leak them.

Still open: the text encoder, the image and question join on authorized rows, and the token count of the other two question sets.

## X07: what the external set can measure

SurgViVQA covers colonoscopy. It can show how a model behaves outside its field. It cannot show quality on gallbladder surgery.

| Topic | Proposal | Reason |
| --- | --- | --- |
| Main score | Mean over informative question types, counting an abstention as wrong | Refusing hard questions must not raise it |
| Second score | Score on answered questions, always next to the answered share | Shows quality when the model commits |
| Informative types | Name them before the run. Leave out `lighting_mode`, `blue_dye_presence` and `lesion_size_range` | Each has one answer in the whole set |
| Baseline | Always the commonest answer of the type. It scores 59.6% on average over all 20 types | A score below or near it shows no visual skill |
| Uncertainty | Give a result per video. Do not publish an interval from 5,200 rows | There are six independent videos and windows overlap |
| Wordings | Score the two files separately and report the difference | They ask the same questions with other words |
| Justified abstention | Not available | No row is marked unanswerable. A person must review answerability first |

`answer_support` finds types with one answer and gives the baseline share. `selective_report` gives the scores. It returns nothing for justified abstention when no review exists, and never zero.

The baseline uses the external answers only to describe the test set. Never use it to tune a model.

## Order of work

1. Freeze the model and choose the types.
2. A person authorizes one run in writing.
3. Run once, report both files, every type and every video.

## Decisions

1. **AI2** · Text encoder and its tokenizer.
2. **AI3** · Main score and list of informative types.
3. **AI3** · Whether a person should review answerability. Without it, only wrong and correct answers can be measured.
