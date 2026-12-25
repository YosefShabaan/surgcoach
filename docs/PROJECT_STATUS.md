# Project status

25 December 2026 · This is the only status page. Change it when a result or the next step changes. History: [archive](archive/README.md).

**In one line** · The data for phase, tools, action and triplets is ready for the model team. No training is authorized yet. Two Structures is built and waits for one decision. No model has been trained.

## Now

| Data | State | Next step | Who |
| --- | --- | --- | --- |
| V2.1 phase, tools, action | Ready | Run card K02, then the first baseline | SW1, then the lead |
| V2.1 triplets | Ready, with 36 rare classes | Same, and report rare classes apart | SW1 |
| V1.1 Two Structures | Built and checked, inactive | Accept or reject the weak labels (S53) | Yosef |
| V2.1 CVS task | Empty on purpose | Follows S53 | Yosef |
| Joint training | Closed | Choose the scope (OD-02) | Yosef |
| V3 questions, retrieval, masks | Tools and studies only | Not part of this release | |

[What each decision means and how to answer it](DECISIONS.md#open-now) · [Verdict per task](DATA_RELEASE.md#can-we-train)

## Checked on the real files

- Every one of 411,618 training and validation labels equals the original annotation file.
- Every one of the 210,917 images that the tables name was decoded and equals its recorded digest.
- V1.0, V2.0, V1.1 and V2.1 rebuild byte for byte from the source files.
- **Sample only**: 528 seconds from 11 training recordings equal the source video, 48 seconds each. The other 69 recordings were not compared this way.
- A clean-room run used only the README and the package: install, copy, all four tasks, the steps of the notebook and all tests passed. The defects of the last review were refused.
- The checks were done by scripts and AI agents. **No person has repeated them yet** (S51).

## Open limits

- One validation and one test recording were opened by mistake during timing work. Nothing used them. They are [logged](EXPOSURE_LOG.md).
- Label correctness was not judged by a clinician.
- V3.0 and V3.1 were not rebuilt.
- Known gaps of the V3.1 retrieval candidate: a described future frame, a reference answer and question text could be used as evidence. `research/evidence_pool.py` has the checks to port.

## To continue the work

1. Read [the rules](../AGENTS.md) and this page. Check `git status` and the linked issue.
2. Take an open row above, or a row marked "can start" in [the task register](DATA_PLAN.md).
3. Update this page when you stop.
