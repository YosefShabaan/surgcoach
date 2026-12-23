# 01 · Cholec80

[Data plan 1.8](../DATA_PLAN.md) · [Issue register](../DATA_PLAN.md#task-register) · [Current sprint](../SPRINT_CURRENT.md)

**Readiness** · P0 · Full video decode confirmed. Real training cache and replay parity remain open.

**Purpose** · Supply the replay clock and images for Two Structures, with seven phase and seven tool labels available under separate masks.

## Inputs and evidence

The read-only source contains 80 H.264 recordings and 240 text annotation files. Decode coverage was checked against all 80 saved status records. The cache and model datasets are derived products.

**Evidence trail** · Notebook 01, sections 13–18 and the final decode coverage ledger. The private records hold source identifiers and per-case decisions. Counts below reflect saved checks unless explicitly described as a proposal.

## Completed checks

| Unit | Result | Interpretation |
| --- | --- | --- |
| Source inventory | 320 expected files. Video bytes total 74,922,735,169. | Distinct video digests alone cannot establish independent procedures. |
| Media | 80/80 `DECODE_OK` and 4,612,530 frames decoded to end of stream at 25 FPS. | Complete decode and complete timestamp indexing were separate checks. Semantic image quality was sampled. |
| Dimensions | 77 at 854 × 480 and 3 at 1920 × 1080. | Test both input shapes under the same transform specification. |
| Phase and tools | 4,612,532 phase rows, 545 phase runs, 184,498 tool observations including 23,101 explicit all-zero rows. | These zeros are tool observations, unrelated to skipped CVS rows. |
| Holds | 3,290 of 184,498 observations held. 181,208 outside review. | Two full recordings remain held. The denser V2 grid masks 3,292 rows. |
| Loader pilot | 24,526 decoded frames in one earlier pilot. 981 one-second anchors and 979 trailing three-frame windows. | The common first T=1 and T=3 batch matched. This does not certify the new release. |

## Cleaning decisions and open risks

- Two recordings each have a terminal phase row outside decoded bounds. Dropping the last row repairs length only. Twelve uncertain transitions and seven possible sequences per held case prevent a silent shift. Keep both operations excluded unless independent evidence resolves them.
- Display labels were 40 ms ahead of the zero-based grid. Keep the presentation timestamp clock. Do not extrapolate a tool annotation to the unobserved tail.
- The older 38/8/32 reference partition plus two holds retained 83,014 training observations. Never transfer that split to V1. The frozen project split is 50/14/16 before eligibility.

### Prepared for K01 and K03

These use synthetic inputs only. K01, K02 and K03 stay open.

- **K01** · `scripts/plan_cache_smoke.py` writes a private run card for one recording. It blocks on a recording outside frozen training, a hold, a missing digest or permission, an existing destination or too little space. It opens no video. One card covers one native resolution, so a second run is needed for the other.
- **K03 time** · `causal_window` gives one selection rule in presentation ticks for offline and replay use. A missing slot stays missing. Frames from before a seek are refused. Tests cover warm-up, gaps, a later frame in the same second, pause, seek, case switch and changed future frames.
- **M07 candidate** · `causal_history` reads past frames from a one-second cache. An empty slot holds zeros and is marked in a mask. The released loaders repeat frame 0 or the current frame instead. On the real action rows, a 16-step window would hit this at 46 of 72,686 targets, if the cache is complete. The released loaders are unchanged.
- **K03 image** · `preprocess` pins RGB, a 256 × 256 stretch, antialiased bilinear resize and fixed ImageNet statistics, with a digest to store beside each cache. A test compares it with the existing validation transform. After JPEG quality 95, one synthetic picture per resolution differed by at most 25/255, with a mean near 1/255. Set the real tolerance on permitted frames before comparing.

**Not connected yet** · No loader, extractor or player imports these modules. The V1.0 extractor still selects by decode index and resizes on its own. Connect them in the V1.1 work before claiming parity.

**Open finding** · The public V1.0 and V2.0 loaders replace a missing history frame with the current frame and repeat frame zero during warm-up. The V1.1 candidate carries a loader correction. Check that it covers both cases before using a public loader for a temporal model.

## Remaining work and dependencies

- [ ] [S52 #5](https://github.com/YosefShabaan/surgcoach/issues/5) · Check rights and parent identity. Record the disposition of both holds.
- [ ] [K01 #14](https://github.com/YosefShabaan/surgcoach/issues/14) · Estimate storage and read volume for one approved training recording. Use the verified source fingerprint.
- [ ] [K02 #15](https://github.com/YosefShabaan/surgcoach/issues/15) · Verify every staged 1 FPS image, its order and count, dimensions, cache version and trusted source digest.
- [ ] [K03 #16](https://github.com/YosefShabaan/surgcoach/issues/16) · Pin the decoder, RGB conversion, aspect policy, interpolation, crop or padding, tensor scale, channel order and normalization. Use fixed pretrained statistics or training-only estimates with provenance. Never fit them on held-out frames.
- [ ] [K04 #17](https://github.com/YosefShabaan/surgcoach/issues/17) · Expand only to eligible cases once the pilot and decision review pass.

## Validation and definition of done

- Set an explicit JPEG tolerance before comparing offline and replay RGB and tensors. An earlier decoder comparison differed by up to 5/255 on five samples. This is a diagnostic observation, not the tolerance.
- Check warm-up, discontinuities, seeks, case switches, an absent frame and an interrupted extraction. Match frame and PTS exactly. Reject stale caches. Mutating future frames must leave earlier output unchanged.

**Release decision** · Require cache and replay evidence for every admitted recording. A retained exclusion can coexist with a limited V1 release. Full decode does not approve targets.

**Next action** · SW1 with AI2 — Prepare the one-recording run card while the label review proceeds.
