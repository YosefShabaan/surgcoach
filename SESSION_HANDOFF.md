# Session handoff

**Active task** · [S54 #7](https://github.com/YosefShabaan/surgcoach/issues/7) · 23 December 2026

**Resume from** · [Current task](CURRENT_TASK.md) · [Rules](AGENTS.md) · [Project status](docs/PROJECT_STATUS.md)

## Scope

The public engineering check and the read-only planning review finished. The tested public revision was [35036aa](https://github.com/YosefShabaan/surgcoach/commit/35036aaee03b8e2d41943bcd13f770b74e9d7172) on `main`. Antigravity used a clean detached checkout of that revision. Subsequent handoff documentation and tests are expected. Use `git rev-parse HEAD` for the current revision. Never reset to the evidence commit.

## Verified results

- Real-data checks, 23 December 2026. Read: the full Cross-CholeAct action table, 2,494 rows of its clip registry, both public SurgViVQA files, ten public CholecInstanceSeg sample frames and the published partitions. Only aggregates are in Git. No held-out grade, prediction or test score was opened. Action labels of held-out and external recordings were read only for coverage counts. Enter that in the exposure register.
- Main results: published training partitions hold 12 to 22 of our 30 held-out recordings ([#54](https://github.com/YosefShabaan/surgcoach/pull/54)). All missing action seconds are classes the source leaves out ([#46](https://github.com/YosefShabaan/surgcoach/pull/46), [#49](https://github.com/YosefShabaan/surgcoach/pull/49)). Each external clip checked runs one second into the future ([#49](https://github.com/YosefShabaan/surgcoach/pull/49)). One instrument can have several polygons ([#50](https://github.com/YosefShabaan/surgcoach/pull/50)). A constant answer scores 59.6% on SurgViVQA ([#55](https://github.com/YosefShabaan/surgcoach/pull/55)).
- New code: `gap_reasons`, `causal_frame_range`, `instance_masks`, `causal_history`, `vqa_protocol` and `compare_published_splits.py`. All open branches merge locally: 704 passed, no failure, no skip. With #52: 712 passed. The 16 review checks still pass. Fifteen deliberate mistakes in the new code were each caught by a test. No other person has reviewed this code.
- Review corrections, 23 December 2026, Python 3.13. An independent review of #40 to #51 supplied 16 synthetic checks. Before the fixes 2 passed and 14 failed. All 16 pass now. Every one of the 14 failures was reproduced first.
- The corrected branches with [#53](https://github.com/YosefShabaan/surgcoach/pull/53) merge without conflicts: 642 passed, no failure and no skip. The tree before the fixes gave 379 passed and the workbook failure. With #52 added: 650 passed.
- Fixed after the review: #42 whole-operation holds, #44 clipping bounds, #48 origins and quarantine order, #49 freeze form, #51 authorization and repeated forms. A second audit by the author also fixed #45 planner inputs, #46 fully masked rows, #47 parent spellings and #50 touching polygons. No one has reviewed these fixes yet.
- Session of 22 December 2026, Python 3.13, from the public tree plus the source workbook and the SLAM clip registry. All eleven open branches, #41 to #51, merged locally with this one: setup checks passed, 379 passed and the inherited workbook failure. `main` was not changed.
- S54 ledger reproduced: 572 rows, 5 invalid, 76 overlaps, 3 held, 206 all-zero, 282 pending and 179 in training. The earlier 278 and 175 missed two rules, for zero-length rows and rows ending outside the recording. Only the affected recording's length was bounded in that run.
- A second published rating exists for the same recordings. Agreement on Two Structures was moderate on the 50 training recordings. Details and limits are in #41. No held-out rating was tabulated.
- S54 queue tools are in [#44](https://github.com/YosefShabaan/surgcoach/pull/44), which extends the earlier `96cd14f` helper. That branch gave 83 passes and the inherited workbook failure. No private queue, phase file or recording was read. The caller still supplies verified training membership.
- Workflow revision on `docs/autonomous-research-driven-workflow` from `a7b676b`, Python 3.12.16. Setup 11 passed. Full suite 33 passed on the revised branch, 34 on #41 alone, 36 together, 31 on the base. Each run had the same inherited workbook failure and no skips. Checks used public code and synthetic inputs only.
- Public baseline on Python 3.12.16 with pytest 9.2.0, NumPy 2.3.5, pandas 2.2.3, openpyxl 3.1.5, Pillow 13.0.0 and PyYAML 6.0.3. Antigravity reproduced the local results. All eight setup checks passed (exit 0). The full suite included them and gave 30 passes, one failure and zero skips (exit 1).
- The known failure in `tests/test_v1_scripts.py` is `test_read_cvs_xlsx_stdlib_inline_str_and_numbers`. The incomplete workbook triggers the pandas Excel reader option error. Preserve this finding when comparing with a later run.
- Nine workspace guides were present on disk. The earlier client was rooted in an older checkout. Manual reading worked. Automatic discovery in a fresh session remains unverified.
- This handoff update adds one setup check. On the updated tree nine setup checks passed (exit 0). The full suite gave 31 passes, the same one failure and no skips (exit 1). No runtime code or data changed.

## Reported only

The separate combined candidate previously passed 50 tests with complete dependencies. Its corrected source differs from the original A, B and C worktrees. See [integration routes](docs/REVIEW_BASELINE.md#integration-routes). Do not expect 50 tests on public main or apply those corrections twice.

## Blockers

Independent verification of private inputs and release outputs is **NOT RUN** in this public session. S53 reviewer arrangements are outstanding. There is no authorization to use real approval files or run training. The [review finding](docs/REVIEW_BASELINE.md) concerns the candidate approval path.

## Decisions and pending work

- D12 covers continuous engineering within the data plan. [PR #40](https://github.com/YosefShabaan/surgcoach/pull/40) carries the revised instructions. Check the actual branch before relying on them. Keep scientific decisions separate.
- [PR #41](https://github.com/YosefShabaan/surgcoach/pull/41) adds a digest tool and a research proposal. Its counts now equal the ledger. Keep the real queue private.
- Open PRs, all based on `a7b676b`: #54 published partitions, #55 X06 and X07, #42 R11 contract, #43 S52 permissions, #44 S54, #45 K01 and K03, #46 M04, #47 X05, #48 X01 and X02, #49 M08, #50 X04, #51 R12, R14 and K04 tools. An AI reviewer checked earlier revisions of #42 and #44 to #47. Fixes made after that review were checked by tests only. #48 to #51 had no separate review.
- Needed from people: Yosef on the S53 label policy, SW1 on the private S54 run and one K01 run card, AI2 on the JPEG tolerance and the X06 tokenizer, AI3 on the X05 rule, the M08 measures and the minimum support per grade, and one person to ask two VQA authors about a licence.
- Category A work that can start now. For [G0 P01 and V01a](docs/MASTER_PLAN.md#engineering-map), start with a numbered synthetic fixture and an exact presentation-time cutoff. Check a gap, a future frame in the same second, pause, seek and case switch. Missing slots must stay masked. Mutating future frames must not affect earlier outputs. Keep this separate from candidate integration and private verification.
- Preserve the approved [decision log](docs/DECISIONS.md). No model conversation or local environment is required to reconstruct this public checkpoint.

## Next command

From the repository root, inspect the current state before changing files.

```sh
git status --short --branch
git rev-parse HEAD
git log -1 --oneline -- CURRENT_TASK.md SESSION_HANDOFF.md
```

Compare with the [active task](CURRENT_TASK.md). Review an open PR or take the next available task. S51 evidence collection can continue separately. If a local edit is missing, recover it from the original workspace or an authorized branch before continuing that edit. A clean checkout cannot prove another workspace had no pending changes.

When verification is needed, use the existing isolated environment from the [setup instructions](README.md#local-checks). Set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` for the full run.

```sh
python -B tests/test_project_setup.py
python -B -m pytest tests/ -q -rs -p no:cacheprovider
```
