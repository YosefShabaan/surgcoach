# Rules for people and agents

SurgCoach reviews recorded laparoscopic cholecystectomy at 1× speed. V1 is Two Structures (Cholec80 and Cholec80-CVS). V2 adds phase, tools, action and triplets. Start with [the status page](docs/PROJECT_STATUS.md), then the linked issue.

## Never

1. **Change raw data.** Source folders are read-only. A finished release is never overwritten. New output goes to a new folder.
2. **Use the future.** Every window, model and rule sees only the current and earlier frames. A missing frame is masked, never replaced.
3. **Change the split.** `manifests/v1.0/splits_v1.json` is by operation and frozen. Held recordings (video15, video37) and VID56 stay out.
4. **Open the test split.** No tuning, error analysis or statistics on it. Log any opening in [the exposure log](docs/EXPOSURE_LOG.md).
5. **Invent or accept a label.** A segment grade is not a frame label. Missing, skipped, contested or invisible is not a negative. Tests, scripts and AI reviews approve nothing. Only the project lead activates labels or starts training.
6. **Publish private material.** This repository is public. Keep data, images, private links, per-case rows, user names, secrets and local paths out of commits, issues and notebook outputs. Report totals only.
7. **Mix sources by time shift.** Triplets stay on their own images until [OD-02](docs/DECISIONS.md#od-02-joint-training) is decided.
8. **Merge, close or delete on GitHub** without the project lead's clear yes.

## Always

- Continue without asking on code, tests, research and documents. Ask for what needs the lead, a clinician, private access or a destructive step. When one task waits, take the next.
- Put logic in `src/surgcoach/`. Notebooks only call it. Scripts give the same output for the same input.
- Train from the 1 per second cache with a map-style dataset. Never decode whole videos inside a loader. Never flip images left to right: it changes the anatomy.
- Run `python -m pytest`. Never disable or loosen a test to get a pass. Test on made-up data first.
- Separate what you measured from what was reported, skipped or not run.
- Before a run on real data, say which data, how much storage and which new folder.
- When a result or the next step changes, update [the status page](docs/PROJECT_STATUS.md). Put decisions in [the log](docs/DECISIONS.md). Do not add another status page.
- Write code and documents in English. Explain to the team in simple Arabic when asked.

Checklists in `.agents/skills/`: resume, handoff, leakage, dataset validation and pull request review.
