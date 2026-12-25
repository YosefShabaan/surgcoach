# S52 public source permissions and parent identity

> **Archived 25 December 2026.** A study, not an approved rule. See [the status page](../../PROJECT_STATUS.md).

22 December 2026 · [S52 #5](https://github.com/YosefShabaan/surgcoach/issues/5) · [Data plan](../DATA_PLAN_1.8.md) · Preparation only. This is an engineering summary and not legal advice. It approves no use.

## What matters first

- **V1 inputs carry non-commercial and share-alike terms.** Treat every frame, cache and derived label from Cholec80 the same way.
- **Two VQA sources state no licence.** Their repositories hold no licence file. Without one, permission is unknown. Ask the authors before release or redistribution.
- **A licence is not the team's own approval.** Forms, agreements and approval emails belong in the private register.

## Public terms by source

| Source | Terms found | Where | Still open |
| --- | --- | --- | --- |
| Cholec80 | CC BY-NC-SA 4.0 | [CAMMA datasets page](https://camma.unistra.fr/datasets/) | Record the access date and version used |
| Cholec80-CVS | Article CC BY 4.0. Code MIT. Annotation record CC0, as read by the project owner in [#52](https://github.com/YosefShabaan/surgcoach/pull/52) | [Article](https://doi.org/10.1038/s41597-023-02073-7), [code](https://github.com/ManuelRios18/CHOLEC80-CVS-PUBLIC) | Record the date and version of that reading. The frames still follow Cholec80 terms |
| CholecT50 | CC BY-NC-SA 4.0. Redistribution only under the same licence | [Repository](https://github.com/CAMMA-public/cholect50) | The approval is personal to the requester. Check whether teammates are covered |
| Cross-CholeAct and CholeCANE | Dataset record CC BY 4.0. Article CC BY-NC-ND 4.0. The Cholec80 part also follows Cholec80 terms | Dataset record and article, as recorded in the team's download report | The two licences disagree. Use the stricter one until the authors clarify |
| SSG-VQA | CC BY-NC-SA 4.0, non-commercial scientific research | [Repository](https://github.com/CAMMA-public/SSG-VQA) | None for research use |
| Cholec80-VQA | No licence file in the repository | [Repository](https://github.com/lalithjets/Surgical_VQA) | Ask the authors. The questions derive from Cholec80 |
| CholecInstanceSeg | Dataset licence not stated on the pages read. Repository code Apache-2.0 | [Repository](https://github.com/cai4cai/cholec_instance_seg), [paper](https://arxiv.org/abs/2406.16039) | Read the Synapse terms. The images follow their original sources |
| SLAM | Dataset record CC BY 4.0. Article CC BY-NC-ND 4.0 | Dataset record in the team's download report, [article](https://pmc.ncbi.nlm.nih.gov/articles/PMC12103523) | The two licences disagree. Use the stricter one until the authors clarify |
| SurgViVQA (REAL-Colon-VQA) | No licence file in the repository | [Repository](https://github.com/madratak/SurgViVQA) | Ask the authors. Check the REAL-Colon terms separately |

## Parent identity

One surgery must stay in one frozen split across every derivative.

| Derivative | Public parent evidence | Requirement before use |
| --- | --- | --- |
| Cholec80-CVS | Rows number the Cholec80 recordings 1 to 80 | Exact number match. Keep both recording holds |
| CholecT50 | 45 recordings come from Cholec80 and 5 from an in-house set. The authors' [overlap file](https://github.com/CAMMA-public/camma_dataset_overlaps) gives each its own identity | Map each ID explicitly. The other 5 have no Cholec80 parent |
| Cross-CholeAct | 80 recordings are Cholec80. 30 CholeCANE recordings are a separate source | Apply the frozen split and ignore the native one. Keep CholeCANE external |
| SSG-VQA | Built on CholecT45 | Inherit the CholecT50 mapping |
| Cholec80-VQA | Built on Cholec80 | Inherit the Cholec80 parent. Check numbering on the files |
| CholecInstanceSeg | 85 unique sequences from CholecSeg8k, CholecT50 and Cholec80. Ten sequences occur in two source groups | Merge the shared ten before splitting. Take the parent from the metadata file |
| SLAM | 34 patients. No published link to Cholec80 | Keep separate. Never infer a match |
| SurgViVQA | Six colonoscopy procedures | Keep external |

**Released labels** · The Cross-CholeAct assessment table includes video-level CVS values for recordings in the frozen validation and test splits. Restrict access to the training rows. Opening the full table exposes held-out grades and belongs in the exposure register.

## Private register

For each accepted input, record in restricted storage: source and version, file digest, licence and date read, who obtained access and for whom, permitted use, parent mapping method, frozen split, earlier exposure, and the person who confirmed the entry. An empty field keeps the input excluded.

S52 stays open until that register exists and cross-split parent overlap is confirmed as zero. The pages for this summary were mostly read through an automatic summary. Confirm the exact licence text at the source before relying on it.
