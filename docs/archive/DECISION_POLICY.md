# Decision policy and escalation authority

> **Archived 25 December 2026.** History, not instructions. See [the status page](../PROJECT_STATUS.md).

[Autonomous execution](AUTONOMOUS_EXECUTION.md) · [Research protocol](RESEARCH_PROTOCOL.md) · [Blocker register](BLOCKER_REGISTER.md) · [Decision log](../DECISIONS.md) · [Data plan](DATA_PLAN_1.8.md)

This document is the single authoritative policy governing what agents may decide autonomously, what requires primary-source research and a structured recommendation, what requires explicit approval from the **Project Owner (Yosef)**, and what requires qualified human clinical/domain expertise.

## Authority and escalation

Every decision in SurgCoach belongs to one of four categories:

| Category | Authority | Wait before continuing unrelated work? | Record location |
| --- | --- | --- | --- |
| **Category A** | Autonomous engineering (agents) | No — execute and verify immediately | PRs, commits, tests, [SESSION_HANDOFF.md](SESSION_HANDOFF.md) |
| **Category B** | Research & recommendation (agents) | No — research first, emit 8-part brief, continue unrelated work | [RESEARCH_PROTOCOL.md](RESEARCH_PROTOCOL.md), this file |
| **Category C** | Project Owner decision (**Yosef**) | Only the gated action waits — unrelated Track 1 work continues | [DECISIONS.md](../DECISIONS.md) + `## Active owner decisions` below |
| **Category D** | Qualified human expertise | Only contested claims/annotations wait — unrelated Track 1 work continues | Restricted adjudication ledger + aggregate summary in [DECISIONS.md](../DECISIONS.md) |

**Escalation rule:** Never escalate a Category A task as if it needed approval, and never self-approve a Category C or Category D decision. When a task crosses categories (for example, `R11` fail-closed validator code vs. real supervision policy lock), split it cleanly: execute Category A immediately and park only the Category C/D decision.

## Category A — Autonomous engineering

Agents decide, implement, verify, and document Category A work **without waiting for user confirmation**, provided all non-negotiable invariants in [AGENTS.md](../../AGENTS.md#non-negotiable-invariants) and release gates in [DATA_PLAN.md](DATA_PLAN_1.8.md#release-gates) are preserved.

Examples:
- Writing and running automated reproducibility, digest, manifest, and setup verification tools (`S51a`, e.g., `scripts/verify_reproducibility.py`, which complements PR `#41`'s `scripts/verify_digests.py` by adding public V1.0/V2.0 manifest parity, 80-surgery synthetic double-build determinism, and 5-part OOXML dual-path checks).
- Fixing broken synthetic unit-test fixtures (such as the incomplete OOXML `.xlsx` fixture in `tests/test_v1_scripts.py`), removing tracked `.pyc` bytecode, and keeping documentation consistent.
- Implementing fail-closed approval schema validators and synthetic rejection/control matrices (`R11` Track 1).
- Adding `--dry-run` preflight estimators, cache tar integrity checks, and synthetic offline-vs-replay parity/causality tests (`K01`–`K03` Track 1).
- Adding multi-task independent mask checks, zero-denominator safe loss guards, and action-gap history tests (`M04`, `M07` Track 1).
- Implementing synthetic `G0` causal replay fixtures, presentation clocks, Rule-Based Coach state machines, and idempotent event persistence (`P01`, `P02`, `V01a`, `V02a`, `B01a`, `B03a`, `B04a`, `F01`, `F02`, `V03a`, `Q02a`).
- Building deterministic audit scripts for parent-ID mapping, boundary comparison, polygon geometry, retrieval isolation, and parent-grouped splits (`S52`, `S54`, `M01`, `M06`, `M08`, `X01`, `X02`, `X04`–`X07` Track 1).
- Running read-only code reviews, leakage checks, causality checks, and doc hygiene checks.

## Category B — Research and recommendation

When an engineering or scientific question involves genuine uncertainty, competing published protocols, or policy trade-offs affecting scope or claims, agents MUST investigate primary sources first under [RESEARCH_PROTOCOL.md](RESEARCH_PROTOCOL.md) and present a structured **8-part decision brief** before requesting a Category C decision:

1. **Problem** — Exact decision question, affected task/issue IDs, and why it matters.
2. **Verified evidence** — Measured repository counts, test results, and reproducible facts (clearly separating verified vs. reported-only).
3. **Sources** — Primary-source citations (peer-reviewed papers, DOIs, official dataset records, official repositories).
4. **Available options** — All viable alternatives, including conservative hold options where applicable.
5. **Advantages and disadvantages** — Concrete trade-offs across scientific validity, benchmark comparability, leakage/causal risk, occlusion handling, feasibility, and timeline.
6. **Recommended solution** — Single defensible recommendation with justification.
7. **Confidence and remaining uncertainty** — Explicit confidence level and what remains unproven or unmeasured.
8. **Exact decision required from Yosef** — Concrete approve/reject/choose prompt that can be recorded directly in [DECISIONS.md](../DECISIONS.md).

**Non-blocking rule:** Submitting a Category B brief transitions only the affected gated action to `WAITING_FOR_OWNER_DECISION`. Agents **must** continue all independent Category A/B work while waiting.

## Category C — Project owner decision

Only **Yosef (Project Owner)** may approve Category C decisions. Agents keep the affected action fail-closed until Yosef records an explicit decision (then log it in [DECISIONS.md](../DECISIONS.md) with date, evidence, reopening condition, and impact).

Category C decisions include:
- Selecting or changing V1/V2/V3 supervision protocols and label-provenance policies (e.g., `OD-01` for `S53 #6` / `R11–R15`).
- Modifying frozen surgery splits (`manifests/v1.0/splits_v1.json`) or lifting whole-operation holds (`D01`).
- Authorizing activation of real supervision inputs in training or evaluation (`D03`, `K05`).
- Keeping, lifting, or redefining cross-source timing alignment holds (`OD-02` for `M02 #20` / `D05`) or joint V2 release allowlists (`M05 #23`).
- Approving dataset licensing/rights/publication-scope expansions (`S52 #5`, `D07`; public summary in PR `#43`'s `docs/research/S52_SOURCE_PERMISSIONS.md`).
- Granting final release sign-off, Go/Hold training authorization (`K05 #18`), or changing graduation-project scope/claims.

## Category D — Qualified human expertise

Category D covers judgments that **neither AI agents nor non-clinical engineering review** may fabricate or substitute. A second AI model (Gemini Neon, Claude, Codex) provides technical review only and **never** satisfies Category D.

Category D decisions include:
- Blinded surgical/anatomical annotation or frame-level visibility adjudication on real laparoscopic videos (`R12`, `R13`, if Option C or Option D is selected under `OD-01`).
- Clinical adjudication of conflicting overlapping interval grades (`76` overlaps / `561` grade-disagreement seconds) if attempting to rescue/unmask contested rows rather than quarantining them.
- Any clinical validation, surgical-safety claim, or spot-audit of Coach review cards claiming anatomical accuracy.
- External independent human-operator co-signing of restricted input/output digests when claiming multi-operator release verification (`S51b`).

## Active owner decisions

### OD-01 — V1 `Cholec80-CVS` supervision protocol (`S53 #6` / `R11–R15`)

- **State:** `WAITING_FOR_OWNER_DECISION` (fail-closed; **zero** real CVS rows are active for training or evaluation until Yosef decides).
- **Primary evidence:** [RESEARCH_PROTOCOL.md](RESEARCH_PROTOCOL.md) · [03_CVS.md](../datasets/03_CVS.md) · [REVIEW_BASELINE.md](REVIEW_BASELINE.md).

1. **Problem**
   How should V1 supervise the `Two Structures (0/1/2)` model and Rule-Based Coach on `Cholec80-CVS`? Specifically, should V1 remain blocked on full blinded human re-annotation of 69 training segments plus a validation queue (`Option D`), or adopt published peer-reviewed interval supervision (`Option A`) paired with causal interval/weakly supervised temporal modeling (`Option B`) and an optional non-blocking targeted audit (`Option C`)?

2. **Verified evidence**
   - `cholec80-CVS.xlsx` contains `572` rows: `5` invalid clocks + `76` overlaps + `3` surgery holds (`84` held) + `206` all-zero skipped rows + `42` explicit criterion zeros + `240` positive criterion grades (`282` pending across `67` operations; [03_CVS.md](../datasets/03_CVS.md)).
   - The legacy intersection yields only `69` training segments across `20` surgeries (`6/46/17` segments for grades `0/1/2`, with only `3` grade-`0` surgeries), leaving `96` clean frozen-training candidates unexamined (`179` total clean frozen-training candidates).
   - Historical `v1.0` leaked `601` overlap-contaminated background seconds (including `200` inside positive segments) and converted `38,099 / 40,057` skipped all-zero frames into explicit zeros.
   - The `D04` discrepancy (`2,732` vs `2,658` anchors = `74` anchors across `12` segments) arises from 1-second `MM:SS` rounding overlapping `ClippingCutting`, which Ríos et al.'s official `get_valid_frames.py` deterministically truncates before the first `ClippingCutting` frame.
   - In the candidate `R11` reader, `_load_approved_segment_ids` accepted boolean-only, conflicting, and stale-source synthetic decisions with unknown visibility ([REVIEW_BASELINE.md](REVIEW_BASELINE.md)).
   - PR `#41` (`docs/research/S51_S53_EVIDENCE.md`, separate unmerged PR) independently reconciles the `572/5/76/3/206/282/179` ledger totals and adds a Cross-CholeAct 50-train agreement comparison (`Two Structures κ = 0.41 [1|2] / 0.52 [2 only]`, `HT κ = 0.46`, `CP κ = 0.20`), while flagging unverified rater independence and license checks.

3. **Sources**
   - Ríos et al. (2023), *Nature Scientific Data* 10(1):194, DOI `10.1038/s41597-023-02073-7` (`PMC10082817`); Figshare record DOI `10.6084/m9.figshare.22183885.v1` (**CC0**, `value: 2`, `cholec80-CVS.xlsx` `24,816 B`, posted `2023-04-05`, `is_public: true` — **directly verified live** via HTML + Figshare API v2); official repository `https://github.com/ManuelRios18/CHOLEC80-CVS-PUBLIC` (MIT).
   - Sanford & Strasberg (2014), *JACS*, DOI `10.1016/j.jamcollsurg.2013.11.003`.
   - Mascagni et al. (2025), *Endoscapes2023*, *Nature Scientific Data*, DOI `10.1038/s41597-025-04642-4` (`κ = 0.33` on C1 Two Structures across 3 surgeons); Grüter et al. (2024), *Surg Endosc* 2024 Jul;38(7):3609–3614, DOI `10.1007/s00464-024-10873-0` (`PubMed 38769182`, `PMC11219398`; 283 videos, 19 surgeons + 31 residents, ICC `0.628` overall / `0.504` HT / `0.639` CP / `0.719` two structures; `71%` agreement on `0–4` vs `5–6` bucket — abstract verified live).
   - Colbeci et al. (2022), *PMLR* 182:1–14; Nowak et al. (2025), *SwinCVS*, DOI `10.1007/s11548-025-03354-9`; Wang et al. (2026), *SMIL*, DOI `10.1007/s11548-026-03580-9`; Alapatt et al. (2026), *SAGES CVS Challenge*, `arXiv:2509.17100` (72.6% clinician dropout); Saab et al. (2024), *Med-Gemini*, `arXiv:2404.18416`; Xiang et al. (2026), `arXiv:2611.23781`.
   - Companion unmerged PR drafts (referenced in inline code only): PR `#41` `docs/research/S51_S53_EVIDENCE.md` (S53 evidence + Cross-CholeAct agreement) and PR `#43` `docs/research/S52_SOURCE_PERMISSIONS.md` (S52 source permissions and license gaps).

4. **Available options**
   - **Option A — Clean Published Intervals + Deterministic Filtering (`published_expert_interval`):** Use published CC0 surgeon-authored intervals after deterministic defect quarantine (`5` bad clocks, `76` overlaps, `3` holds, `206` `0/0/0` rows, `601` contested background seconds) and `get_valid_frames.py` pre-clipping truncation.
   - **Option B — Segment/Clip/Weakly Supervised Causal Learning (MIL / Temporal Pooling):** Train and evaluate at the native `>= 3 s` segment/window unit (`A01` frame baseline vs `A02` causal LSTM vs `A03` causal TSM / attention-MIL) with `>= 3 s` causal score persistence + cooldown in the Rule-Based Coach.
   - **Option C — Targeted Human Review of Ambiguous/Boundary Cases Only:** Focus human review on conflicts, ambiguities, the 12 clipping boundaries, or selected `val` Coach cards, tagged with distinct provenance (`targeted_human_audit`). PR `#41` treats Option C as part of its `Option A + C` recommendation (gating conflicts/ambiguities); this brief treats Option C as optional and non-blocking when decoupled from primary training.
   - **Option D — Full Blinded Human Re-Review of All 69 Train Segments + Val Queue (Current Blocking `S53`):** Gate all V1 supervision on manual re-labeling of published `Cholec80-CVS` segments and dense per-frame visibility tags.

5. **Advantages and disadvantages**
   - **Option A:** Immediate, high benchmark comparability, zero clinician bottleneck; alone, naive per-frame `A01` projection still suffers mid-interval occlusion noise.
   - **Option B:** Directly matches Ríos et al.'s `>= 3 s` interval semantics, bridges transient occlusions, strengthens thesis novelty (`A01` vs `A02`/`A03`); still requires honest wording (clip-review prompts, not single-frame ground truth).
   - **Option C:** Adds targeted clinical sanity checking with minimal burden (~1–2 hours); if required *before* using contested cases, those cases remain quarantined until reviewed (matching PR `#41`'s `Option A + C`), while clean segments remain non-blocking.
   - **Option D:** Only scientifically valid with `>= 3` exam-certified surgeons creating a new dataset; as a single-reviewer gate it risks drift below `κ = 0.33`, forks away from public benchmarks, starves training to `3` grade-`0` surgeries, and carries severe schedule risk (72.6% clinician dropout observed in SAGES).
   - Full side-by-side matrix: [RESEARCH_PROTOCOL.md#s53-protocol-options-comparison](RESEARCH_PROTOCOL.md#s53-protocol-options-comparison).

6. **Recommended solution (two complementary open proposals for Yosef to reconcile)**
   - **This branch's primary-source recommendation:** Approve **`Option A + Option B` as the primary V1 supervision protocol**, demote **`Option C` to an optional non-blocking validation audit**, and **retire `Option D` as a blocking gate**.
   - **PR `#41`'s `docs/research/S51_S53_EVIDENCE.md` proposal:** Recommends **`Option A + C`** (weak `source_team` labels with conservative filters + human review for conflicts/ambiguities, scored by segment/surgery as in `Option B`), and highlights Cross-CholeAct agreement plus unresolved verification gaps.
   - **Shared invariant across both proposals:** Decouple `R11` fail-closed schema validation immediately as Category A, deterministically resolve `D04` offline using `get_valid_frames.py` (with a `val`-only sensitivity ablation masking those 74 boundary anchors), audit prior exposure (`S54`) across the remaining `96` clean frozen-train segments, and **keep real supervision strictly fail-closed until Yosef records an explicit decision**.

7. **Confidence and remaining uncertainty**
   - **Confidence:** **High** for retiring Option D as a benchmark/segment-level gate and scoring at the segment/surgery level (`Option B`). *(The `Cholec80-CVS` Figshare `CC0` license item previously flagged by PR `#41`/`#43` is now **closed / verified live** via HTML + Figshare API v2.)*
   - **Remaining uncertainty:** (a) Cross-CholeAct paper full text remains unverified (rater count, experience, and independence from `Cholec80-CVS` must not be cited as verified yet), and Cross-CholeAct carries a multi-way license discrepancy (`CC BY 4.0` Figshare HTML / `null` Figshare API v2 / `CC BY-NC 4.0` GitHub `LICENSE` / `CC BY-NC-ND 4.0` article cited in `#43`); similarly, SLAM Figshare API returns `null` while `PMC12103523` verifies `CC BY-NC-ND 4.0` (stricter-license rule confirmed); (b) full-text checks beyond abstracts/summaries flagged by PR `#41` (Ríos 2023 full-text check, Grüter et al. 2024 tables beyond PubMed abstract, Endoscapes `arXiv:2312.12429`, SwinCVS 2025, Xiang 2026 `arXiv:2611.23781`); (c) missing annotation `LICENSE` files / README license statements confirmed live on `Cholec80-VQA` and `SurgViVQA` (parent `REAL-Colon` `10.25452/figshare.plus.22202866.v2` is `CC BY 4.0`); (d) exact exposure status of the `96` non-legacy clean frozen-training segments pending restricted `S54` execution; (e) empirical sensitivity of `val` metrics to the `74` clipping-boundary anchors; and (f) actual `0/1/2` class balance after `R14` leave-one-surgery-out analysis.

8. **Exact decision required from Yosef**
   Choose one and record in [DECISIONS.md](../DECISIONS.md) (real supervision remains fail-closed until recorded):
   - **Approve `Option A + Option B` primary, optional non-blocking `Option C`, retire `Option D` gate (this branch's recommendation)** — authorizes locking `R11`'s `label_provenance` enum to allow `published_expert_interval` (after `S52`/`S54` restricted verification and `K04`/`K05` checks).
   - **Approve `Option A + C` (PR `#41`'s proposal)** — weak `source_team` labels with conservative filters, human review required for conflicts/ambiguities, and segment/surgery scoring as in `Option B`.
   - **Approve `Option A` only** (clean intervals with baseline `A01` only).
   - **Keep `Option D` (full blinded human re-review)** — specify who will serve as qualified reviewers (`>= 1` primary + adjudicator) and revised project timeline.

---

### OD-02 — V2 cross-source timing alignment policy (`M02 #20` / `D05`)

- **State:** `WAITING_FOR_OWNER_DECISION` (fail-closed; `D05` global timing shift remains **disabled**).
- **Primary evidence:** [DECISIONS.md](../DECISIONS.md) (`D05`) · [DATA_INTEGRATION.md](../datasets/DATA_INTEGRATION.md) · [02_CholecT50.md](../datasets/02_CholecT50.md) · [04_CrossCholeAct.md](../datasets/04_CrossCholeAct.md).

1. **Problem**
   After exposure exclusions remove previously probed videos, the independent training cohort eligible to calibrate a cross-source global timing shift between `Cholec80`, `CholecT50`, and `Cross-CholeAct` collapses to zero (`80 -> 40 -> 30 -> 12 -> 7 -> 0`). Should V2 keep joint cross-source calibration strictly on hold (`D05`) while authorizing single-source native-clock data readiness (`M04`, `M06`, `M07`, `M08`)?

2. **Verified evidence**
   - Cross-dataset native splits conflict on `53/80` surgeries (`Cholec80` vs `CholecT50`/`Cross-CholeAct`), forcing alignment to the frozen `50/14/16` parent split (`D01`).
   - Deterministic exposure-filter accounting leaves `0` unexposed independent training surgeries (`80 -> 40 -> 30 -> 12 -> 7 -> 0`) for fitting a global cross-source timing shift without test/val leakage or circular probing.
   - `CholecT50` `VID56` has a 50-frame mismatch (`1,837` vs `1,835` alignment artifact) and remains quarantined; `cholect50_extra` remains isolated.
   - Single-source native-clock readiness (`M04` mask/loss safety, `M06` Full-vs-Challenge set relations, `M07` single-source T50 & Cross-CholeAct parity, `M08` `CholeCANE` `ood_test` protocol) requires **zero** cross-source timing shift.

3. **Sources**
   - Repository decision record `D05` in [DECISIONS.md](../DECISIONS.md).
   - Cross-dataset audit in [DATA_INTEGRATION.md](../datasets/DATA_INTEGRATION.md) and [DATA_PLAN.md](DATA_PLAN_1.8.md).

4. **Available options**
   - **Option 1 — Maintain `D05` joint timing hold + authorize single-source native-clock readiness (`M04`, `M06`, `M07`, `M08`):** Refuse any global cross-source shift until an unexposed cohort or authoritative frame map exists; complete V2 single-source tooling and `M02` proof audit.
   - **Option 2 — Defer all V2 work entirely (including `M04`, `M06`, `M07`, `M08`):** Freeze even pure synthetic mask tests and single-source checks behind `M02`.
   - **Option 3 — Override `D05` and fit a global shift from exposed surgeries:** Violates leakage hygiene and risks silent temporal misalignment across datasets.

5. **Advantages and disadvantages**
   - **Option 1:** Preserves strict zero-leakage science, keeps `M03`/`M05` honest and fail-closed, yet delivers full reusable multi-task mask safety (`M04`), dataset hygiene (`M06`), single-source parity (`M07`), and external `ood_test` protocol (`M08`).
   - **Option 2:** Unnecessarily stalls zero-risk synthetic and single-source engineering work.
   - **Option 3:** Unacceptable leakage and scientific integrity risk; rejected.

6. **Recommended solution**
   Approve **Option 1**: formally confirm `D05` keeps **joint cross-source timing calibration (`M03`, joint `M05`) ON HOLD**, while authorizing **single-source native-clock data readiness (`M04`, `M06`, `M07`, `M08`)** to proceed on Track 1 and (when restricted mounts are available) native-clock Track 2 validation.

7. **Confidence and remaining uncertainty**
   - **Confidence:** **High** that Option 3 is scientifically invalid and Option 1 preserves integrity while keeping engineering productive.
   - **Remaining uncertainty:** Whether an external authoritative frame-index map or genuinely unexposed training cohort will ever become available to reopen `D05` (`M03` / joint `M05`).

8. **Exact decision required from Yosef**
   Confirm whether to:
   - **Approve Option 1 (Recommended):** Keep `D05` joint cross-source calibration on hold; authorize single-source native-clock readiness (`M04`, `M06`, `M07`, `M08`).
   - **Choose Option 2:** Freeze all V2 tasks (including single-source Track 1 prep) until V1 completes.
