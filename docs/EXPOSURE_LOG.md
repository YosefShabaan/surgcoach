# Exposure log for validation and test media

24 December 2026 · Append only. Record every time a person or an agent opens held-out media or labels outside the final evaluation.

## E1. CholecT50 timing probe

**When** · Night of 23 to 24 December 2026, in the private Colab session. An AI agent ran it.

| Recording | Frozen split | CholecT50 images opened | Video read | Result |
| --- | --- | ---: | --- | --- |
| VID01 | Validation | 12 | About four seconds around each key | One shift value, kept private |
| VID04 | Test | 11 | About four seconds around each key | One shift value, kept private |

**What was read** · Pixels only, as 107×60 grey copies inside the script. No picture was shown to a person or an agent. No phase, tool, triplet, action or CVS label was read.

**Cause** · The first version of `calibrate_t50_timing.py` took every shared recording. The training-only choice was an optional `--only` argument.

**Where the numbers went** · The two rows are still in the private file `t50_timing.json`. That file is kept as evidence. Published figures use the 28 training recordings only: +2 frames in 26 and −1 in 2.

**What depends on them** · Nothing. No shift is applied anywhere, no threshold was set from them, and no label, view, split or cache changed. The rebuilt release files are byte for byte the same.

**Earlier text of this page** · The first version of this page printed the two values. They were taken out on 25 December and remain in the history of the branch.

**Prior use** · VID01 was already on the list of 12 recordings probed in an earlier audit. VID04 was not.

**Effect on evaluation** · No sign that any test result would change, because no model, label or parameter used them. The test split stays in use. Two precautions apply:

- Do not use VID04 to check a cross-dataset timing rule. It has been seen for that purpose.
- If joint training with shifted triplets is ever approved, report test results with and without VID04.

**Fix** · The script now reads the frozen split first and refuses validation, test, held and quarantined recordings before it opens any media. A report that already names one is refused, not cleaned. Tests cover both.

## Earlier exposure

Twelve recordings were probed in an audit before this log: 7 training, 3 validation and 2 test. They are listed in `src/surgcoach/data/alignment_policy.py`.
