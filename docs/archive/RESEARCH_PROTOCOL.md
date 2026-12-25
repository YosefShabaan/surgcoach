# Research protocol and Cholec80-CVS primary-source audit

> **Archived 25 December 2026.** History, not instructions. See [the status page](../PROJECT_STATUS.md).

[Autonomous execution](AUTONOMOUS_EXECUTION.md) · [Decision policy](DECISION_POLICY.md) · [Blocker register](BLOCKER_REGISTER.md) · [03_CVS.md](../datasets/03_CVS.md) · [REVIEW_BASELINE.md](REVIEW_BASELINE.md)

This document defines SurgCoach's research evidence hierarchy and preserves the complete primary-source scientific investigation of `Cholec80-CVS` and `S53 #6` supporting owner decision `OD-01` in [DECISION_POLICY.md](DECISION_POLICY.md#active-owner-decisions).

## Evidence hierarchy

When researching dataset semantics, supervision protocols, evaluation metrics, or modeling practices, agents rank sources strictly from highest to lowest authority:

1. **Original peer-reviewed dataset/protocol papers & supplementary tables** (e.g., *Nature Scientific Data*, *Annals of Surgery*, *Medical Image Analysis*, *IJCARS*, *JACS*).
2. **Official dataset records, DOIs, licenses, and author preprocessing repositories** (e.g., `Cholec80-CVS` Figshare `CC0` record verified live via HTML + API v2, and author GitHub repositories such as `COLENET`).
3. **Peer-reviewed benchmark papers & strong reproducible preprints** directly evaluating the dataset or closely related surgical CVS tasks (explicitly labeling preprints as preprints).
4. **Measured repository artifacts & deterministic synthetic tests** (`summary.json`, `summary_v2.json`, `tests/`).
5. **Secondary docs, summaries, or prior agent notes** — useful only as leads; never treated as proof when they conflict with tiers 1–4.

**Rule:** Always record DOIs or public URLs, distinguish published facts from preprint claims, note whether an evaluation used `Cholec80-CVS` vs. another dataset (such as `Endoscapes2023`), and never generalize a finding beyond its actual supervision unit (frame vs. segment vs. surgery).

## Cholec80-CVS primary-source audit

### Verified primary sources

| Source | Bibliographic detail & license | Public identifier / URL |
| --- | --- | --- |
| **Dataset paper** | Ríos, M. S., Molina-Rodriguez, M. A., Londoño, D., Guillén, C. A., Sierra, S., Zapata, F., & Giraldo, L. F. (2023). *Cholec80-CVS: An open dataset with an evaluation of Strasberg's critical view of safety for AI.* **Nature Scientific Data**, 10(1), 194. (CC BY 4.0) | DOI `10.1038/s41597-023-02073-7` · https://www.nature.com/articles/s41597-023-02073-7 · `PMC10082817` (`PMID: 37031247`) · https://pmc.ncbi.nlm.nih.gov/articles/PMC10082817/ |
| **Dataset record** | Ríos et al. (2023), **Figshare** (`cholec80-CVS.xlsx`, 24,816 B / 24.23 kB, **`CC0`** public-domain license, `value: 2`, posted `2023-04-05`, **directly verified live** via HTML + Figshare API v2, 572 rows). | DOI `10.6084/m9.figshare.22183885.v1` · https://doi.org/10.6084/m9.figshare.22183885 |
| **Official code (`COLENET`)** | Author preprocessing and 2D CNN baseline repository (MIT License). | https://github.com/ManuelRios18/CHOLEC80-CVS-PUBLIC |
| **Rubric origin** | Sanford & Strasberg (2014). *A simple effective method for generation of a permanent record of the Critical View of Safety during laparoscopic cholecystectomy by intraoperative "doublet" photography.* **J. Am. Coll. Surg.** | DOI `10.1016/j.jamcollsurg.2013.11.003` |

### Verified annotation protocol and schema facts

1. **Annotator count and qualifications.** **4 clinical annotators** total (Department of General Surgery, Universidad CES, Medellín & Proelium SAS), organized into **two 2-clinician pairs**:
   - **2 senior attending general surgeons** (approximately **700** and **470** successful laparoscopic cholecystectomies performed, respectively).
   - **2 surgical residents** with prior laparoscopic cholecystectomy experience, paired 1:1 with an attending surgeon after weekly pre-annotation calibration sessions on Sanford & Strasberg's (2014) doublet scoring rubric.
2. **Partitioning and adjudication methodology.** **Disjoint 40/40 partitioning — NOT multi-rater replication.** Each surgeon–resident pair independently annotated **40 of the 80 Cholec80 videos**. Only when a team self-flagged an annotation as unreliable did all 4 clinicians adjudicate the final score via group discussion. Rater/team IDs are not stored in `cholec80-CVS.xlsx`, which explains why unmerged passes left `76` overlapping rows and `5` reversed clocks in the raw workbook.
3. **Inter-annotator agreement (IAA).** **None reported (`0` quantitative IAA metrics — no Cohen's `κ`, ICC, or Krippendorff's `α`)** because videos were partitioned 40/40 rather than double-scored. By contrast, when CAMMA's **Endoscapes2023** (Mascagni et al., 2025, `10.1038/s41597-025-04642-4`) had **3 trained surgeons blindly and independently** score `11,090` frames (every 5 s across `201` videos), pairwise-averaged **Cohen's `κ` was `0.33` for C1 (Two Structures)**, `0.53` for C2 (Hepatocystic Triangle), `0.44` for C3 (Cystic Plate), and `0.38` for overall CVS—confirming substantial intrinsic subjectivity in single-frame Two Structures grading.
4. **Exact time-interval schema (`Table 4`).** 10 columns: `Video [1–80]`, `Critical View [0/1]`, `Initial Minute`, `Initial Second`, `Final Minute`, `Final Second`, `Two Structures [0/1/2]`, `Cystic Plate [0/1/2]`, `Hepatocystic Triangle [0/1/2]`, and `Total [0–6]` (CVS achieved when `Total >= 5`).
   - **Temporal resolution & minimum consistency rule.** Timestamps are **1-second integer clocks (`MM:SS`)**, not 25-FPS frame indices. Annotators examined the **Preparation** and **Calot's Triangle Dissection** phases (everything prior to `ClippingCutting`) and **only annotated intervals where criteria remained consistent for `>= 3` seconds**, explicitly tolerating brief mid-interval occlusions or abrupt camera motion.
5. **All-zero rows vs. unlisted non-CVS rows.** The paper states annotators selected segments where *at least one non-zero criterion* was met and that *"all video segments that are not in the provided dataset are considered to have a 0 score for all criteria."* However, the published workbook contains **206 unexplained `0/0/0` rows** (which historically generated `38,099 / 40,057` v1.0 train "explicit zeros") alongside **42 true `explicit_zero` rows** for Two Structures where another criterion was `> 0`. Keeping `explicit_zero (42)`, `all_zero_skipped (206)`, `background_calot`, and `excluded_overlap (76)` distinct (`D02`) is scientifically essential.
6. **Official interval-to-frame conversion (`COLENET`) and documented noise.**
   - `data_preprocessing/get_valid_frames.py` truncates each video strictly at **the last frame before Cholec80's `ClippingCutting` phase** — deterministically resolving `D04`'s 12-segment / 74-anchor boundary artifact (`2,732` workbook end-inclusive anchors vs. `2,658` pre-clipping anchors).
   - `video_2_frames.py` extracts pre-clipping frames; `annotation_2_labels.py` projects segment scores onto every frame in `[start, end]` and assigns `0` elsewhere for 2D CNN baselines (`train.py` / `train_folds.py` with `data/folds.json`).
   - In *Limitations*, Ríos et al. explicitly warn that naive frame projection labels blurry or briefly occluded frames as positive and specifically recommend **temporal/multi-frame video modeling** to mitigate transient occlusions.

### Exact `0 / 1 / 2` scoring definitions (`Tables 1–3`)

Entries marked `*` are additions by Ríos et al. (2023) beyond Sanford & Strasberg (2014):

| Criterion | Grade `2` | Grade `1` | Grade `0` | Key implication for SurgCoach |
| --- | --- | --- | --- | --- |
| **Two Structures (`Table 1`)** | Immediately/clearly seen connecting to gallbladder; *clearly visible despite partial instrument occlusions\**; *clearly present even if not seen entirely due to camera zoom\**. | Seen connecting to gallbladder, but duct/artery overlap or poor lighting/contrast requires study; *dirty lens or slight blur\**; *abundant adipose tissue or needs more dissection\**. | Overlap or technical issues prevent seeing 2 separated cystic structures; *more or less than 2 structures\**; *artery already cut and only cystic duct visible\**. | Grade `2` **permits partial tool occlusion and tight zoom**; Grade `0` **conflates anatomical non-achievement with visual/technical obstruction**. |
| **Cystic Plate (`Table 2`)** | Bottom ~1/3 clearly visible + *excellent traction & liver visible throughout\**. | Overlapped/insufficiently shown or *camera axis needs calibration\**. | Not visible (positioning, light, tool obstruction, clot) or *needs more dissection\**. | Preserved as auxiliary observation in V1; not collapsed into Two Structures. |
| **Hepatocystic Triangle (`Table 3`)** | Cleared of tissue, unimpeded certainty of no other structures + *2 structures, gallbladder part & dissected plate visible, liver seen throughout\**. | Partial view/technical issue, *plate or structures scored 1\**, *needs dissection\**, or *camera axis\**. | Tissue/technical issue obscures triangle or *both triangle and plate need dissection\**. | Note explicit **cross-criterion coupling** with Two Structures and Cystic Plate. |

## Peer-reviewed CVS supervision literature

### 1. Benchmarks directly using `Cholec80-CVS`

| Study | Dataset / unit | Key verified finding |
| --- | --- | --- |
| **Mugnier & Giraldo (Dec 2023)**, Univ. de Los Andes (`Cholec80-CVS` creator lab), https://www.researchgate.net/figure/Confusion-matrices-ViT-models-for-a-two-structures-b-cystic-plate-and-c_fig1_383564570 | `Cholec80-CVS`, frame-projected ViTs | Severe Two Structures class-`0` confusion in late dissection; explicitly recommended pre-training data filtering strategies. |
| **Med-Gemini — Saab et al. (2024)**, Google Research & DeepMind, `arXiv:2404.18416` (https://arxiv.org/abs/2404.18416) | `Cholec80-CVS`, **native video-clip / segment level** | Evaluated published `Cholec80-CVS` directly using Gemini 1.5 Pro long context — **without** human re-annotation. **MedGemma 2** (Sellergren et al., *Nature Medicine* 2026; https://huggingface.co/google/medgemma-2-E4B-it) similarly ingests published `Cholec80-CVS` directly. |
| **Xiang, Yu & Xu (Nov 2026, preprint)**, Vanderbilt, `arXiv:2611.23781` (https://arxiv.org/abs/2611.23781) | `Cholec80-CVS`, **56 deterministically filtered valid dev surgeries** (14 sufficient, 19 disputed partial-score `>= 3/6`, 23 clear) | No clinical re-labeling. Used causal 1-FPS DINOv3 + causal GRU scorers with a **3-second causal rolling minimum** (`w_{i,t} = min_{t-3 < u <= t} z_{i,u}`) to suppress single-frame occlusion spikes. Standard threshold calibration concentrated false confirmations (`21%` vs. `10%` nominal) on disputed/partial-grade cases (especially missing Two Structures). |
| **Sum-of-Checks (Apr 2026, preprint)**, `arXiv:2604.22156` (https://arxiv.org/abs/2604.22156) | Declined `Cholec80-CVS` for single-keyframe verification | Cited interval granularity mismatch as the reason for choosing `Endoscapes2023` for *single-keyframe* claims — validating why SurgCoach should not claim single-frame ground truth from `Cholec80-CVS` intervals. |

### 2. Frame-sampled and spatiotemporal CVS benchmarks

| Study | Public identifier / URL | Key verified finding |
| --- | --- | --- |
| **Mascagni et al. (2020, 2021, 2022 `DeepCVS`)** | `10.1007/s00464-019-07149-3` · `arXiv:2106.10916` · *Ann. Surg.* `10.1097/SLA.0000000000004351` | Established the pre-clipping evaluable window (`"Criterion x evaluable"` to `"first clip applied"`). Later shown to exhibit selection bias from manual cherry-picking (`2,854` still frames). |
| **Endoscapes2023 — Mascagni et al. (2025)** & **Murali et al. (2023)** | *Sci. Data* `10.1038/s41597-025-04642-4` (`PMC11861586`, https://pmc.ncbi.nlm.nih.gov/articles/PMC11861586/) · `arXiv:2312.12429` (https://arxiv.org/abs/2312.12429) · **SV2LSTG** `arXiv:2312.06829` · **LG-CVS** `10.1109/TMI.2023.3333034` | On unbiased 1-FPS frames (`Endoscapes-CVS201`), single-frame `ResNet50` drops to `51.5%` mAP (`42.9%` on C1 Two Structures), while 10-frame spatiotemporal graph modeling recovers `65.3%–69.7%` mAP by bridging temporary occlusions. Warns *against* discussion-mediated consensus overrides because raw 3-rater disagreement flags low-information/occluded frames. |
| **SwinCVS — Nowak et al. (2025)** | *IJCARS*, `10.1007/s11548-025-03354-9` (`PMC12167293`) | Evaluated on **Endoscapes2023** (not `Cholec80-CVS`). `SwinV2` + 2-layer `LSTM` over 5-frame sequences achieved `67.45%` mAP pretrained / `64.59%` mAP E2E (`+17.72%` mAP over `ResNet50` without segmentation masks), treating image-level CVS criteria as weakly labeled images. |
| **SAGES CVS Challenge — Alapatt et al. (2026)** | *Med. Image Anal.* / `arXiv:2509.17100` (https://arxiv.org/abs/2509.17100) | 1,000 videos (54 centers, 24 countries), 90 s pre-first-clip window, 1 frame/5 s rated by 3 of 20 exam-qualified surgeons (`>= 75%` threshold), enforcing **strict causal inference** and Brier-score soft-label calibration. **77 of 106 (72.6%)** recruited clinical annotators dropped out due to clinical workload. |

### 3. Weak supervision and Multiple Instance Learning (MIL)

| Study | Public identifier / URL | Key verified finding |
| --- | --- | --- |
| **Colbeci et al. (2022, Theator)** | *MLHC / PMLR*, Vol. 182, pp. 1–14, https://proceedings.mlr.press/v182/colbeci22a/colbeci22a.pdf | Formulated video/segment CVS detection (`> 2,000` videos) as **attention-based MIL** over bags of 1-FPS frames — attending to clear anatomical frames and down-weighting blurred/occluded frames (`82.6%` criterion accuracy, `84.2%` CVS accuracy, outperforming naive MLP and mean/last LSTM). |
| **SMIL — Wang, Zhang et al. (2026)** | *IJCARS*, `10.1007/s11548-026-03580-9` · https://github.com/Zhang-Yutao/SMIL-Framework | Self-supervised video transformer distillation with global-local **MIL** on 1-FPS clips (`+3.21%` mAP, `+2.74%` Bacc over best label-free baseline on `Endoscapes2023`, outperforming mask-supervised baselines). |

## S53 protocol options comparison

### Why blocking V1 on full 69-segment blinded human re-review (`Option D`) is scientifically flawed

1. **Zero peer-reviewed precedent and lower rater authority.** No published study re-annotates `Cholec80-CVS` before using it. The dataset was authored by two high-volume attending surgeons (~700 and ~470 LCs) plus two trained residents under a peer-reviewed rubric. Gating or overwriting those grades with a single ad-hoc reviewer risks single-rater drift below the `κ = 0.33` multi-surgeon benchmark on C1 Two Structures and breaks comparability with external literature.
2. **Internal contradiction in project docs.** [03_CVS.md](../datasets/03_CVS.md) explicitly defines the task as segment-level ordinal grading *"without projecting a segment score onto every image"*, and [ARCHITECTURE.md](../ARCHITECTURE.md) evaluates at segment/surgery level (`macro-F1`, `ordinal MAE`, `0-vs-2 confusion`) with clip-player review cards. Requiring dense per-frame human adjudication arose from conflating `R11`'s Python schema-validation bug and naive `A01` frame projection with dataset validity.
3. **Deterministic resolution of `D04`.** The 12-segment / 74-anchor discrepancy (`2,732` vs. `2,658`) is a 1-second `MM:SS` rounding artifact solved directly by Ríos et al.'s official `get_valid_frames.py` rule: truncate offline segment stops strictly at `frame_idx < first_clipping_cutting_frame`. Applying that bound during *offline manifest generation* never feeds future phase labels into runtime causal replay.

### Four-option comparison matrix

| Dimension | **Option A:** Clean Published Intervals + Deterministic Filtering (`published_expert_interval`) | **Option B:** Segment/Clip/Weakly Supervised Causal Learning (MIL / Temporal Pooling) | **Option C:** Targeted Human Review of Ambiguous/Boundary Cases Only (Non-Blocking) | **Option D (Current S53):** Full Blinded Human Review of All 69 Train Segments + Val Queue |
| --- | --- | --- | --- | --- |
| **Scientific validity** | **Moderate–High** for benchmark baselines; removes objective workbook defects (`5` bad clocks, `76` overlaps, `206` `0/0/0` rows, `3` holds) while keeping CC0 surgeon grades. | **Very High (best fit).** Matches supervision unit (`>= 3 s` bags/windows) to Ríos et al.'s native interval protocol; backed by Ríos et al. (2023), Colbeci et al. (2022), SMIL (2026), and Xiang et al. (2026). | **High** *if* clean segments proceed immediately and reviewed edge cases carry separate provenance (`targeted_human_audit`) for ablation. | **Low–Mixed as a 1-rater gate** (risks drift below `κ = 0.33`; starves pool to `20` train surgeries with only `3` grade-`0` surgeries). High *only* with `>= 3` exam-certified surgeons creating a new dataset. |
| **Benchmark alignment** | **High.** Comparable to `COLENET` and deterministic subset filtering (e.g., Xiang et al. 2026). | **Very High.** Aligns with Med-Gemini (2024), SwinCVS (2025), SMIL (2026), and Xiang et al. (2026) causal 1-FPS window protocols. | **High** (primary metrics reported on the immutable `published_expert_interval` split first). | **Low.** Produces a private, non-redistributable fork incomparable to external literature. |
| **Frame-level occlusion risk** | **High for naive per-frame `A01`** (mid-segment tool occlusion/blur receives positive loss; Table 1 scores `2` under partial occlusion). | **Low–Moderate.** Attention-MIL / causal LSTM-TSM pooling down-weights occluded frames; `>= 3 s` causal rolling-min persistence suppresses single-frame false triggers. | **Moderate** unless paired with **Option B** (fixing 12 endpoints/overlaps does not eliminate mid-segment occlusions). | **Low** *only* if every 1-FPS anchor (`2,658+` train + val) receives independent multi-surgeon visibility labels. |
| **Graduation-project feasibility** | **Immediate (days).** Zero clinician bottleneck once `R11` schema and `K02`/`K03` cache pass. | **Immediate (1–2 weeks).** Elevates occlusion-aware weak supervision into a core contribution (`A01` vs `A02`/`A03`). | **High (non-blocking).** ~1–2 hours of targeted review runs asynchronously without stalling V1. | **Critical schedule risk (months / 72.6% dropout in SAGES).** Blocks V1 training and evaluation indefinitely. |

## Per-use-case human review verdict

| Use case | Verdict: scientifically required vs. self-imposed? | Rationale and boundary condition |
| --- | --- | --- |
| **1. Benchmark segment / clip CVS (`Two Structures 0/1/2`) estimation** | **NOT scientifically required (100% self-imposed).** | Published CC0 expert interval grades (Ríos et al. 2023; Figshare `10.6084/m9.figshare.22183885.v1` verified live) + deterministic defect quarantine + deterministic pre-clipping truncation (`get_valid_frames.py`) are scientifically sufficient and standard across peer-reviewed literature. |
| **2. Dense frame-level visibility-aware coaching cards** | **SPLIT by claim granularity:** | • *Claiming literal single-frame anatomical/visibility ground truth at frame `t`:* **Scientifically required** (intervals span brief occlusions/blur and award grade `2` under partial occlusion).<br>• *Scoping Coach cards to causal sustained-window (`>= 3 s`) recorded-review clip prompts:* **Self-imposed / NOT required**, provided `Option B` temporal pooling/MIL + `>= 3 s` causal persistence (`w_t = min_{t-3 < u <= t} z_u`) + cooldown are used and cards are framed as clip-review opportunities rather than clinical certifications. |
| **3. Conflicting / overlapping intervals (`76` overlaps / `561` grade-disagreement seconds & `5` reversed clocks)** | **NOT required if quarantined; scientifically required if rescued.** | • *Quarantined / masked (`loss_mask = 0`, excluded from `background_calot` per `D02`):* **Self-imposed / NOT required.**<br>• *Attempting to rescue or unmask contested rows into training/eval:* **Scientifically required** (no rater IDs exist in `cholec80-CVS.xlsx` to resolve conflicts algorithmically). |

## Verification status and cross-PR caveats (`#41` / `#43`)

Live primary-source checks conducted against the open items flagged by unmerged companion PR `#41` (`docs/research/S51_S53_EVIDENCE.md`) and PR `#43` (`docs/research/S52_SOURCE_PERMISSIONS.md`), referenced in inline code because `#41` and `#43` are separate unmerged PRs:

| Item | Status | Directly verified facts & remaining gaps |
| --- | --- | --- |
| **`Cholec80-CVS` Figshare (`10.6084/m9.figshare.22183885.v1`)** | **Directly verified live (closed)** | HTML + Figshare API v2 confirm license = **`CC0`** (`value: 2`, `creativecommons.org/publicdomain/zero/1.0/`), `cholec80-CVS.xlsx` (`24,816 B` / `24.23 kB`), posted `2023-04-05`, `is_public: true`. Closes the `#41`/`#43` Figshare-license open item. |
| **283-video CVS study (`10.1007/s00464-024-10873-0`)** | **Directly verified live (abstract)** | Grüter et al., *Surg Endosc* 2024 Jul;38(7):3609–3614 (`PubMed 38769182`, `PMC11219398`). **283 unedited LC videos**, **19 surgeons + 31 residents**, 6-point CVS CAT (max 2/criterion). **ICC:** overall **`0.628`**, HT **`0.504`**, CP **`0.639`**, two structures **`0.719`**; **`71%`** agreement on `0–4` vs `5–6` bucket. Full PDF/tables beyond abstract not fetched. |
| **`Cross-CholeAct` (`HHYen-NTUH/cross-CholeAct`, Figshare `32575485` v2)** | **Mixed (paper blocked)** | **Multi-way license conflict confirmed live:** `CC BY 4.0` (Figshare HTML, `2026-08-21`, 11.17 GB) / `license: null` (Figshare API v2) / `CC BY-NC 4.0` (GitHub `LICENSE`; `NOTICE.md` attributes Apache-2.0 `timm`) / `CC BY-NC-ND 4.0` (article cited in `#43`). PR `#41` reports 50-train agreement vs. `Cholec80-CVS` (`Two Structures κ = 0.41 [1|2] / 0.52 [2 only]`, `HT κ = 0.46`, `CP κ = 0.20`). **Paper full text still unverified** — do not cite rater count, experience, or independence from `Cholec80-CVS` as verified. |
| **`Cholec80-VQA` & `SurgViVQA` repos** | **Directly verified live (absence confirmed)** | No `LICENSE` file and no license statement in README in either `lalithjets/Surgical_VQA` or `madratak/SurgViVQA` (nor in `REAL-Colon-VQA_annotations/README.md`). Parent **`REAL-Colon`** (`10.25452/figshare.plus.22202866.v2`, API v2) is **`CC BY 4.0`**. SurgViVQA PubMed (`42171654`, IJCARS `10.1007/s11548-026-03695-z`, `2026-05-22`) shows `© 2026. The Author(s).` with no CC line. Confirm annotation permissions privately under `S52 #5`. |
| **`SLAM` (`28104782.v3` / `PMC12103523`)** | **Directly verified live (stricter-license rule confirmed)** | Figshare API v2 returns `license: null`, while `PMC12103523` article full text directly verifies **`CC BY-NC-ND 4.0`** — reinforcing `#43`'s stricter-license rule. |
| **Remaining full-text checks flagged by PR `#41`** | **Pending full-text check** | PR `#41` notes Ríos 2023, `Endoscapes` (`arXiv:2312.12429`), `SwinCVS` 2025, and most of `Xiang et al. 2026` (`arXiv:2611.23781`) were read via automatic page summary rather than full text (only `CHOLEC80-CVS-PUBLIC@19ab5e1` code was read directly). Re-check exact figures against full PDFs/HTML before thesis submission. |

## Recommended V1 supervision protocol

*(Real supervision remains strictly **OFF / fail-closed** until Yosef approves `OD-01` in [DECISION_POLICY.md](DECISION_POLICY.md#active-owner-decisions).)*

**This branch recommends `Option A + Option B` as the primary V1 protocol, demoting `Option C` to an optional non-blocking validation audit and retiring `Option D` as a blocking gate.** For comparison, unmerged PR `#41` (`docs/research/S51_S53_EVIDENCE.md`) recommends **`Option A + C`** (weak `source_team` labels with conservative filters + human review for conflicts/ambiguities, scored by segment/surgery as in `Option B`). Both proposals keep real supervision fail-closed until Yosef selects the governing policy under `OD-01`.

1. **Complete `R11 #9` immediately as Category A engineering.** Enforce fail-closed approval/provenance validation binding workbook SHA-256, frozen `splits_v1.json` SHA-256, hard exclusions (`5` bad clocks, `76` overlaps, `3` surgery holds, `206` `0/0/0` rows, `601` contested background seconds), and an explicit `label_provenance` enum (`published_expert_interval` vs. `targeted_human_audit`).
2. **Admit deterministically clean `published_expert_interval` segments (`Option A`).**
   - Resolve `D04` (`74` anchors in `12` segments) deterministically offline using Ríos et al.'s `get_valid_frames.py` rule: truncate segment stops at `min(25 * end_seconds + 1, first_clipping_cutting_frame)`, paired with a `val`-only sensitivity ablation masking those `74` anchors.
   - Audit prior exposure (`S54 #7`) on the remaining `96` clean frozen-training segments (`179` total clean frozen-training segments vs. `69` in the legacy intersection) so V1 is not artificially starved to `3` grade-`0` surgeries.
3. **Align modeling and Coach triggering with interval granularity (`Option B`).**
   - Compare `A01` (frame-projected `ResNet50` noisy-instance baseline mirroring `COLENET`) against `A02` (causal unidirectional `LSTM`) and `A03` (causal `TSM` / attention-MIL bag pooling over 1-FPS windows), evaluating primarily at **segment and surgery level** (`macro-F1`, `ordinal MAE`, `grade 0-vs-2 confusion`, plus false-alert rate on grade-`0/1` windows per Xiang et al. 2026).
   - Enforce `>= 3 s` causal score persistence + cooldown in the Rule-Based Coach ([ARCHITECTURE.md](../ARCHITECTURE.md)) so review cards reflect sustained multi-second evidence consistent with Ríos et al.'s `>= 3 s` annotation rule.
4. **Reframe `S53` as optional non-blocking `Option C` post-hoc audit.** If a surgical advisor becomes available, spend their limited 1–2 hours blinded-auditing triggered Coach cards and the 12 clipping boundaries on `val`, rather than re-annotating 69+ published training segments.
