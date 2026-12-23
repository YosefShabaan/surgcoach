# Data integration and release gates

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../SPRINT_CURRENT.md)

**Readiness** · P0 for V1 alone. P1 joint alignment remains blocked. V3 retrieval is a separate decision.

**Purpose** · Make one defensible determination for each parent, timestamp, target and intended use. No candidate match alone activates a loss.

## Inputs and evidence

A source key includes release, native recording, time base and native frame or second. Map it to a verified parent, frozen split and earliest available presentation time. Maintain independent observation, visibility, history and task eligibility fields.

**Evidence trail** · Notebook 05 sections 08–09, notebook 02 section 12, notebook 04 section 09 and the release summaries. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Historical candidate timeline | 184,498 reference keys, 90,442 T50 hits, 72,686 action hits and 36,587 hits from both. | These diagnostics predate final quarantines. Do not treat them as supervised rows. |
| Partition conflicts | 53 of 80 candidate parent groups differ from the historical Cholec80 reference. 28 Cross alone, 11 T50 alone and 14 both. | Naive native training unions could expose 22/32 historical test and 8/8 validation groups. |
| Prior imaging | 60 thumbnail probes on 12 recordings and 3,060 dense timing comparisons. A subsequent 36 full-resolution RGB checks agreed with the observed differences. | Two distinct offsets were seen. No global shift or stored correction is approved. |
| Calibration eligibility | 80 candidates → 40 reference training → 30 with Cross agreement → 12 with T50 agreement → 7 frozen V1 training → 0 independent. | The 12 previously probed operations now map to 7 training, 3 validation and 2 test. Exclude them as complete recordings from policy selection. |
| V1.1 candidate | 81,659 rows. No eligible real targets. | Prior local reconstruction only. The public baseline remains distinct. |
| V2.1 candidate | 184,578 Cholec80 grid rows + 7,815 extra unverified T50 rows + 59,996 external rows = 252,389 across 115 identifiers. | 181,286 phase, 181,208 tool, 86,382 triplet and 131,687 action masks. Zero active CVS and zero joint eligibility. |
| V3.0 manifest | 86,364 Cholec80-VQA + 1,002,127 SSG-VQA + 10,400 SurgViVQA = 1,098,891 pairs across 68 identifiers. | 724,854 train, 178,506 validation, 185,131 test and 10,400 external records. This is an inventory. |

## Cleaning decisions and open risks

- Use the frozen V1 split of 50/14/16 by parent for project development. Keep native partition references and the exposure ledger. The historical 38/8/32 plus two holds and the current 50/14/16 refer to different scopes.
- The 184,498 observed tools and the 184,578 V2 grid rows differ by 80. Do not extrapolate the final tool label. Two held recordings account for 3,290 observed rows versus 3,292 grid rows with five masks off.
- For each authorized source use evidence at or before the displayed frame. Preserve unknowns, unlisted seconds and quarantine. Keep unverified identities isolated. Skip tasks with no eligible targets. Masked counts overlap.
- V3.0 historically returned the query itself in the top five for 298 of 300 training questions. V3.1 evaluation abstained on all 300 due to the origin gate. This is a reported isolation outcome. No real benefit or answer quality was measured.

### Prepared for M04

Synthetic batches only. No joint training is enabled and M04 stays open for review.

- `task_masks` turns off all five masks for a held operation or an unusable image, and marks action history by listed second. A gap is never bridged by a list neighbour.
- `masked_loss` averages each task over its own active rows. An absent task is left out. A fully inactive batch returns no total, so the training step must be skipped. An active sentinel is an error.
- **Contract conflict** · The V2.0 validator rejects a row with no active mask. A held row therefore cannot stay in a V2.0 manifest with all masks off, as M04 requires. Proposed resolution for a new candidate: `supervised_rows` selects the manifest rows, and the others go to a separate exclusion ledger with a reason. The V2.0 validator and release stay unchanged. AI1 decides, because the private V2.1 grid keeps fully masked rows and has its own rules.

## Remaining work and dependencies

- [ ] [S51 #4](https://github.com/YosefShabaan/surgcoach/issues/4) · Reproduce the separate private release digests on authorized inputs. Keep prior results distinct from the public tests.
- [ ] [S55 #8](https://github.com/YosefShabaan/surgcoach/issues/8) · Stage A first, B above A and C with the separate V3 base. Replay the approved fixes once. Preserve current planning files.
- [ ] [S52 #5](https://github.com/YosefShabaan/surgcoach/issues/5) · Verify one parent and one split per accepted derivative. Freeze the usage and prior-exposure register.
- [ ] [K03 #16](https://github.com/YosefShabaan/surgcoach/issues/16) · Prove deterministic image and frame parity offline and in replay.
- [ ] [K04 #17](https://github.com/YosefShabaan/surgcoach/issues/17) · Freeze two matching builds with zero excluded seconds in background.
- [ ] [K05 #18](https://github.com/YosefShabaan/surgcoach/issues/18) · Record the scope of any V1 trial independently of other data sources.
- [ ] [M01 #19](https://github.com/YosefShabaan/surgcoach/issues/19) · Verify parent mapping, conflict exclusions and external domain isolation.
- [ ] [M02 #20](https://github.com/YosefShabaan/surgcoach/issues/20) · Obtain independent training evidence without relaxing exclusions.
- [ ] [M03 #21](https://github.com/YosefShabaan/surgcoach/issues/21) · Verify frame-precise availability per recording, including drift and ambiguous matches.
- [ ] [M04 #22](https://github.com/YosefShabaan/surgcoach/issues/22) · Test independent masks, empty denominators and past-only histories.
- [ ] [M07 #31](https://github.com/YosefShabaan/surgcoach/issues/31) · Demonstrate real permitted batches for each native source.
- [ ] [M05 #23](https://github.com/YosefShabaan/surgcoach/issues/23) · Reconcile the joint allowlist or explicitly preserve a hold.
- [ ] [X02 #25](https://github.com/YosefShabaan/surgcoach/issues/25) · Filter case, domain, split, origin, time and duplicates before tokenization and ranking. Check mutation invariance.
- [ ] [X03 #26](https://github.com/YosefShabaan/surgcoach/issues/26) · Use matched validation questions, independent evidence and a verified loader before the retrieval comparison.

## Validation and definition of done

- Require zero admitted parent overlap across splits, zero future evidence, zero supervised holds and zero unauthorized targets. Verify counts before and after each filter. Use versioned destinations and compare build digests.
- For evaluation retrieval, reject answers, self hits, same-frame siblings, duplicate variants and disallowed origins. If allowed evidence is absent, report abstention and keep utility unmeasured.

**Release decision** · Each stream requires a separate signed scope and an independent evidence check. V1 can advance without M05. A hold decision can complete an investigation while keeping a release blocked.

**Next action** · AI1 with AI3 and SW1 — Complete the S51 reproduction and S53 review arrangements in parallel. Continue the independent source checks without admitting new joins.

## Cross-source mapping matrix

| Inputs | Native key and intended use | Condition before admitting a row |
| --- | --- | --- |
| [Cholec80](01_Cholec80.md) + [CVS](03_CVS.md) | Parent and reviewed half-open frame interval | Verified grade origin, usable visibility, reviewed bounds and scoped authorization. No background from source coverage. |
| Cholec80 + [T50](02_CholecT50.md) | Confirmed parent and actual available image frame | Verified timing and identity, nonblack content, observed labels and no quarantine. No nearest-future substitution. |
| Cholec80 + [Cross](04_CrossCholeAct.md) | Explicit action second with known frame availability | Known parent, native list membership and an independent history mask. |
| [CholeCANE](05_CholeCANE.md) | Separate external operation and clip clock | External only, never a surrogate for the internal action timeline. |
| [Cholec80-VQA](06_Cholec80_VQA.md) + [SSG-VQA](07_SSG_VQA.md) | Native frame, occurrences and question family | Independent answer target, no duplicate family crossing splits or retrieval boundaries. |
| [Instance masks](08_CholecInstanceSeg.md) | Matched image canvas and instance | Verified dimensions, parent identity and paired transform. |
| [SLAM](09_SLAM.md) | Native parent and temporal clip | Separate grouped study. No automatic join to the replay clock. |
| [SurgViVQA](10_SurgViVQA.md) | Native colonoscopy window and variant | Separate external protocol and locked metrics. |
