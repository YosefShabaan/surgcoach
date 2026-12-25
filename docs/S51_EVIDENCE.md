# S51 evidence and the independent repeat

24 December 2026 · [S51 #4](https://github.com/YosefShabaan/surgcoach/issues/4) · **Independent sign-off: NOT RUN.** S51 stays open until a person fills in the record below.

## What is already shown

| Check | Result | Done by |
| --- | --- | --- |
| Five pinned inputs hashed from the original files | 5 of 5 match | AI agent |
| V1.1 and V2.1 rebuilt from the original files, on two machines | 4 of 4 outputs match | AI agent |
| Checker compared with the committed list `configs/s51_trusted_digests.json` | 9 of 9 | AI agent |
| V1.1 and V2.1 rebuilt again after the code fixes of 24 December | Every data file is byte for byte the same | AI agent |

The same agent wrote the tools, built the files and compared them. That is a strong internal check. It is not independent.

## Who can sign

Someone who did not write the builders or run these builds, with their own read access to the project storage. A model cannot sign. A Codex or Claude review can support the person but does not replace them.

## Steps, about one hour

1. Open Colab with your own account. Use a fresh runtime.
2. Run `notebooks/colab_build_v1_release.ipynb` up to the build cell, with `OUT` set to a new private folder of your own. Skip the image cells. Then run the build cell of `notebooks/colab_v2_task_check.ipynb`.
3. In the same notebook, or in a clone after `pip install -e .`, run the check with your own paths. `PASS` needs all nine files. A shorter list gives `PARTIAL`.

```sh
python scripts/check_s51.py \
  splits_v1=manifests/v1.0/splits_v1.json v1_0_manifest=<path> v2_0_manifest=<path> cvs_workbook=<path> v3_0_records=<path> \
  v1_1_manifest_csv=<your OUT>/v1.1-rc1/manifest_two_structures_v1.csv v1_1_summary_json=<your OUT>/v1.1-rc1/summary.json \
  v2_1_manifest_csv=<your OUT>/v2.1-rc1/manifest_multitask_v2.csv v2_1_summary_json=<your OUT>/v2.1-rc1/summary_v2.json
```

The digests come from `configs/s51_trusted_digests.json`. The output shows names and results only, no paths.

4. Fill in the record and post the table in the issue.

## Record

| Field | Value |
| --- | --- |
| Name and role | |
| Date | |
| Did you write or run the original builds? | |
| Code revision (`git rev-parse HEAD`) | |
| Python version and machine | |
| Pinned inputs, matches of 5 | |
| Release outputs, matches of 4 | |
| Differences or problems | |
| Decision: accept, or what must be repeated | |

If a digest differs, stop and report the file name. Do not edit the trusted list to make it pass.
