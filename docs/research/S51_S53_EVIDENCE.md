# S51 and S53 evidence review

22 December 2026 · [S51 #4](https://github.com/YosefShabaan/surgcoach/issues/4) · [S53 #6](https://github.com/YosefShabaan/surgcoach/issues/6) · [CVS guide](../datasets/03_CVS.md) · Proposal. Nothing here approves a label or changes a gate.

## Recommendation

**Use the published annotations as weak, source-labeled supervision with conservative filters (A). Keep human review for conflicting and ambiguous segments (C).** The existing 69-segment full review (D) adds confidence, and the sources do not show it is a scientific precondition for training on this dataset. The project lead must accept this before any row becomes eligible.

For S51, let a script do the digest comparison. Report it as internal automated verification and keep the claim of independent verification open.

## What the original source establishes

| Finding | Evidence | Consequence for SurgCoach |
| --- | --- | --- |
| Clinicians already graded the segments. | Two experienced surgeons, each paired with a trained resident, graded 40 videos per team. Uncertain cases went to all four ([Ríos 2023](https://doi.org/10.1038/s41597-023-02073-7)). | A second full annotation is a quality choice. It is not needed to obtain labels. |
| No agreement statistic was found in the article. | Same article. Teams graded different videos. | Label noise is unknown. Report it as a limitation. |
| Segments are the unit. Each frame inherits its segment grade. | Same article. Brief occlusion and camera motion inside a segment are tolerated. | Frame labels are weak labels. Do not describe them as frame-level ground truth. |
| Grade 0 can mean that a technical problem prevented seeing two structures. | Grading table in the same article. | Grade 0 does not separate "not achieved" from "not assessable". Keep visibility unknown. Do not derive it from the grade. |
| Annotation covers the period before clipping. | The article and the [authors' code](https://github.com/ManuelRios18/CHOLEC80-CVS-PUBLIC) at `19ab5e1`. The code includes the end second's first frame and cuts a longer segment at the last frame before ClippingCutting. | This directly answers the endpoint question in D04. |
| Unlisted time is treated as zero for all criteria. | Article and code. | Preserve this as source semantics. Our policy still keeps it out of confirmed negatives. |
| The code skips all-zero rows. A later overlapping row overwrites an earlier one. The baseline merges grades 1 and 2. | Same code. | Excluding overlaps is safer than copying the code. The published baseline does not validate a three-level model. |

## How reliable would a new reviewer be?

One additional reviewer would supply another opinion, not a reference standard. In Endoscapes, three trained surgeons reached a mean pairwise kappa of 0.33 on Two Structures ([Murali 2023](https://doi.org/10.48550/arXiv.2312.12429)). With the 0/1/2 scale at video level, surgeons and residents agreed better on this criterion, with an intraclass correlation near 0.72, on videos selected for a visible view ([283-video study](https://doi.org/10.1007/s00464-024-10873-0)). The two figures use different scales and units and cannot be compared directly.

Published work trains on imperfect labels and reports it. SwinCVS trains on Endoscapes, not on Cholec80-CVS, and its authors cite annotator disagreement as a possible source of errors ([SwinCVS 2025](https://doi.org/10.1007/s11548-025-03354-9)). A recent preprint uses Cholec80-CVS only as a secondary replication and shows why disputed cases deserve separate reporting ([Xiang 2026](https://doi.org/10.48550/arXiv.2611.23781)).

## Measured on the public workbook

Aggregate counts, computed on 22 December 2026 from the 572-row workbook, the frozen split and the authors' clipping index. Both recording holds, reversed clocks and any row touching another row were removed. No image was viewed. No test grades were tabulated.

| Check | Result |
| --- | --- |
| Usable non-zero segments | 278 across 67 operations. The project ledger reports 282 across 67. The small gap comes from different exclusion rules and still needs reconciliation in S54. |
| Training segments | 175 across 43 operations. The ledger reports 179. |
| Training grades 0/1/2 | 30/104/41 segments from 9/39/22 operations. |
| Training anchors at 1 FPS with the source endpoint | 1,057/5,376/1,316 for grades 0/1/2. |
| Effect of the clipping cut | 165 anchors in 25 training segments are removed. No segment is lost. |
| Rule of at least three seconds | 6 of 216 non-zero training rows, before overlap removal, are shorter. |
| All-zero rows | 241 in the workbook before exclusions, although the article describes only detected segments. |

The 69-segment queue has grade support from 3/19/12 operations. The filtered training pool offers 9/39/22, so grade 0 depends less on a few surgeries. These counts do not apply the project's 14 timing deferrals or prior-exposure exclusions. Apply those before use.

## Options for S53

| Option | Validity | Feasibility and time | Main risk |
| --- | --- | --- | --- |
| A · Published labels, conservative filters | Defensible when described as agreement with published annotations | Can start after acceptance | Unknown label noise |
| B · Segment-level or weak supervision | Matches the way the source was annotated | More modeling work | Fewer independent units, so noisier estimates |
| C · Review only ambiguous and conflicting segments | Targets the least reliable rows | Small queue, needs one reviewer and a tie-break route | Selective review can bias the pool if unreviewed rows are treated as confirmed |
| D · Independent review of all 69 | Strongest support for timing and visibility | Slowest, with no reviewer appointed | Delay, and one reviewer is still one opinion |

Use A with C. Score by segment and surgery as in B, even if training samples frames.

### Proposed rule

1. Mark every label `source_team`. Never call it approved, reviewed or clinically validated.
2. Admit only non-zero rows with valid clocks, at least three seconds, no overlap and no hold. Keep all other time as unknown.
3. Stop at the earlier of the source end second and the last frame before clipping. Phase labels define the offline target only and never enter the model.
4. Apply the same rule to validation. Keep test sealed. Keep visibility unknown, and let the product abstain independently of the grade.
5. Send conflicting, deferred and disputed rows to a qualified reviewer. They stay excluded until resolved.

## Is new human review required?

| Use | Required? | Reason |
| --- | --- | --- |
| Synthetic tests and tooling | No | No real label is used. |
| Training and validation against published labels | Not shown to be required | Clinicians graded the source. Owner acceptance is still required. |
| Admitting conflicting or ambiguous segments | Yes | The source does not resolve them. |
| Claims about visibility or assessability | Yes | The source has no separate visibility label. |
| New or corrected clinical labels | Yes | This is new ground truth. |
| Any clinical performance or safety claim | Yes | Outside the evidence and the project scope. |

## S51

A digest either matches or it does not, so the comparison needs no person. Who ran it still matters for an independence claim. `scripts/verify_digests.py` checks files against a pinned list and prints totals only. Run it in the private workspace on the five inputs and both release outputs.

| Requirement | Needed for engineering progress | Needed for the independence claim |
| --- | --- | --- |
| Inputs and outputs match pinned digests | Yes | Yes |
| Rebuild twice and compare | Yes, before K04 | Yes |
| A different operator runs it in a separate environment | No | Yes |

## Decisions for the project lead

| Question | Options | Recommendation | Consequence |
| --- | --- | --- | --- |
| 1 · Which label policy? | A with C, B, D | A with C | A with C opens a path to training without waiting for a full review. D keeps V1 on hold until someone is appointed. |
| 2 · Where does a segment end (D04)? | Source end, or cut before clipping | Cut before clipping, as in the authors' code | The cut drops the 74 disputed anchors in the 69-segment queue, so they need no visual review. |
| 3 · Is a script enough to finish the technical part of S51? | Yes with a limited claim, or wait for a second operator | Yes with a limited claim | Dependent engineering can continue. The independence item stays open. |
| 4 · Which claim will the project make? | Agreement with published labels, or clinical correctness | Agreement with published labels | The stronger claim would need new expert review. |

If the answers are accepted, record them in [the decision log](../DECISIONS.md), revise R11 to bind this policy and rerun S54. Training stays closed until the remaining gates pass.

## Limits of this review

The Ríos, 283-video, Endoscapes and SwinCVS papers and most of the 2026 preprint were read through an automatic summary of the page, not the text itself. Check exact figures against the papers before quoting them in the thesis. The authors' code was read directly. The Figshare page did not open, so the annotation licence remains to be confirmed under S52.
