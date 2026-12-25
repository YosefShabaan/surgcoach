# Data quality report | 24 December 2026

[Data release](DATA_RELEASE.md) · [Decisions](DECISIONS.md) · Limits were set on training images. Validation is only counted. No test image was opened for this report. No image was removed or relabelled.

## Short answer

- **The images are good enough to train on.** The flags find 1,734 of 115,189 training images (1.5%) with no useful view. Most show the room, cloth or the inside of the trocar. By eye the true share is nearer 2 to 3%. Validation has more: 797 of 30,040 (2.7%).
- **The Two Structures labels are the weak point, not their images.** Only 27 of 6,879 candidate training seconds have a poor or missing view.
- **The cache equals the source wherever we compared it**: 528 of 528 seconds, a sample from 11 training recordings.
- **Resizing costs detail.** 256×256 squeezes a wide picture. It is fine for a first baseline and weak for thin instruments and clips.

## Usage rules

Short rules that follow from the numbers below. The helpers are in `surgcoach.data.usage` and are optional. `no_view` finds 1,737 training and 799 validation images of Cholec80. The audit below, with a slightly different image reader, finds 1,734 and 797.

| Rule | Do | Do not | Helper |
| --- | --- | --- | --- |
| **E01 Image quality** | Keep every image in training. Report validation once with all images and once without those that show nothing | Delete dark, blurred or smoky images. They are part of surgery | `no_view(image, task)` |
| **E02 Label quality** | Take labels as published. Name triplet classes with fewer than three recordings apart. Classes 73 and 91 cannot be learned | Call a segment grade a frame truth. Read a missing label as a negative | `views_summary.json` has the support |
| **E03 Balance** | Start without rebalancing. Then try the square root of class size as a separate run | Rebalance validation. Hope that sampling fixes a class from one recording | `sampling_weights(data, "sqrt_class")` |
| **E04 Time** | Count recordings, not seconds. Neighbouring seconds are nearly the same example | Split at random by second. Quote the number of seconds as independent examples | `sampling_weights(data, "run")`, `recording_mean` |
| **E05 Preprocessing** | Use 256×256 and the mean and deviation of the training images. Use the same steps in training and replay | Flip left to right. Fit statistics on validation. Mix image sizes in one comparison | `normalization(task)` |
| **E06 Fair scores** | Choose on validation. Compare with the constant and the elapsed-time score. Open test once, at the end | Tune on test. Show one overall number only | [Scores to beat](DATA_RELEASE.md#data-cards) |

```py
from torch.utils.data import DataLoader, WeightedRandomSampler
from surgcoach.data.usage import normalization, sampling_weights

mean, std = normalization("action")
sampler = WeightedRandomSampler(sampling_weights(train, "sqrt_class"), num_samples=len(train))
loader = DataLoader(train, batch_size=16, sampler=sampler, num_workers=2)
```

## What was measured

Every cached image of the 48 usable training recordings (115,189), the 14 validation recordings (30,040) and the two held ones (3,292). Script: `scripts/audits/measure_image_quality.py`. Rules: `QUALITY_RULES` in `scripts/audits/analyze_training_data.py`. The private flag file has one row per flagged image, so any rule can be changed without touching the data.

| Flag | Rule | Train | Val | What training examples showed |
| --- | --- | ---: | ---: | --- |
| Black | Brightest pixel at most 16 | 6 | 0 | No view |
| Flat | Almost no variation | 9 | 0 | 9 of 9 no view |
| Not tissue | Least red 1.5% | 1,728 | 797 | 10 of 10 trocar, cloth or room |
| Blurred | Least sharp 1% | 1,158 | 681 | 10 of 10 poor |
| Low contrast | Lowest 0.25% | 283 | 266 | 7 of 10 poor, mostly white-out |
| Dark | Darkest 1% against the recording's own level | 1,158 | 289 | About half poor |
| Overexposed | Most saturated 1% | 1,152 | 112 | All usable. A bright tool is close to the camera |
| Haze | High dark channel and low colour | 2,941 | 1,516 | About 2 of 10 smoke. **Do not use it as a smoke label** |
| Fast change | Largest 2% change in one second | 2,306 | 764 | Camera moves and tool swaps. Normal surgery |
| Still | Almost no change in one second | 29 | 15 | Rare |

Three groups come from this: no view (black, flat, not tissue), poor view (blurred, low contrast, dark) and description only (the rest). An image can have several flags.

**How the limits were chosen** · For red share, sharpness and contrast, 15 training images in each of eight bands were viewed. Outside or trocar views filled the lowest 1% completely, 14 of 15 up to 1.5%, about half up to 2%, a third up to 3%, and almost none above. Blur was clear up to 1% and mixed after it. Low contrast was a fault only at the very bottom. The limits stop where most images still look poor, so some poor images stay unflagged.

**Corrected during the check** · These limits replace a first set that was too wide for blur and contrast. The first rule for "dark" used plain brightness and flagged good images from recordings with a narrow round view (14% of video76). It now compares each image with its own recording.

## Where poor images fall

| Group, training | Blurred | Not tissue |
| --- | ---: | ---: |
| Phase 1, 2, 3 | under 1% | under 1% |
| Phase 0, preparation | 5% | 5% |
| Phase 4, packing the gallbladder | 3% | 8% |
| Phase 5, cleaning and coagulation | 2% | 1% |
| Phase 6, retraction | 7% | 10% |
| Seconds with any tool marked | under 1% | under 1% |
| Seconds with no tool marked | 8% | 11% |

**This is a shortcut risk.** A model can learn "blurred or outside means no tool, or an early or late phase". Those labels are still correct, so keep the images. Report results also without the no-view images.

## Cache against the source

| Check | Coverage | Result |
| --- | --- | --- |
| Same picture as the source frame | 11 of 80 recordings, 48 seconds each, all training. Both source sizes included | 528 of 528 equal, error 0 |
| Frame count, times and image digests | 80 of 80 recordings | Pass |
| Source file still the same as at extraction | 80 of 80 | Pass |

The other 69 recordings were not compared picture by picture. They used the same program and passed the other two checks.

**What resizing loses**, mean of 10 recordings, 12 frames each. 77 sources are 854×480 and 3 are 1920×1080.

| Size | Mean error (grey levels) | Horizontal detail kept | Vertical detail kept | Pixels against now |
| --- | ---: | ---: | ---: | ---: |
| **256×256, squeezed** (now) | 2.9 | 12% | 21% | 1.0 |
| 256×144, true shape | 3.3 | 11% | 12% | 0.6 |
| 455×256, true shape | 2.3 | 24% | 26% | 1.8 |
| 384×384, squeezed | 2.1 | 22% | 36% | 2.3 |
| 683×384, true shape | 1.5 | 42% | 44% | 4.0 |

Detail means the energy of fine edges, so noise and compression count too. The order matters more than the exact share.

**Recommendation** · Keep 256×256 for the first baselines. If small tools, clips or triplets lag behind, make a second cache at 455×256. The squeeze is the same for every recording, so it adds no bias between them. Do not mix sizes in one comparison.

## Two Structures candidate

| Measure | Grade 0 | Grade 1 | Grade 2 |
| --- | --- | --- | --- |
| Training seconds, segments, operations | 1,057 / 30 / 9 | 4,928 / 91 / 36 | 894 / 29 / 20 |
| Segment length, median (longest) | 21 s (158 s) | 34 s (577 s) | 17 s (109 s) |
| Segments with a sudden change of view inside | 1 of 30 | 11 of 91 | 4 of 29 |

- Of 6,879 training seconds, 2 have no view and 26 a poor view, 27 in all. Leaving them out would change the support of no segment or operation.
- The five largest operations hold 35% of the training seconds. The even weight is that of about 24 operations.
- In the longest grade 1 segments the view, the tool and the dissection change a lot while the grade stays the same. One second does not always show what the grade says.
- Policies and their effect: [Decisions](DECISIONS.md#s53-two-structures-weak-labels).

## Balance and shortcuts by task

| Measure, training | Phase | Tools | Action | Triplets |
| --- | ---: | ---: | ---: | ---: |
| Samples | 115,189 | 115,141 | 44,648 | 51,813 |
| Runs of one unchanged label | 328 | 13,386 | 2,561 | 4,944 |
| Recordings, and even weight | 48, 39 | 48, 39 | 48, 33 | 28, 25 |
| Commonest class against rarest | 11 | 31 | 49 | 3,103 |
| Right by always giving the commonest answer | 41% | 30% | 62% | 13% |
| Right from the place in the operation, in tenths | 68% | 37% | 64% | 22% |
| Distance from validation, 0 to 1 | 0.08 | 0.04 | 0.02 | 0.11 |

The two "right" rows are measured on training by leaving one recording out. The place in tenths needs the full length of the operation, which a live model does not know. For tools and triplets, "right" means the exact combination. The scores to beat on validation are in [Data release](DATA_RELEASE.md#data-cards).

**Redundancy** · Phase has 115,189 samples but 328 runs. Neighbouring seconds share the label and the scene, so the real number of independent examples is far lower. The pictures themselves do move: half of them change by 18 grey levels or more in a second, and only 29 barely differ from the one before.

**Rare classes** · Action class 3 comes from 14 training recordings. In validation, class 4 rests on 2.7 recordings' worth of data. Of 92 triplet classes in training, 36 appear in fewer than three recordings. Classes 73 and 91 appear only in validation, so they cannot be learned. Six classes appear in neither. Keep all of them in the files and report the rare ones apart.

**Sampling for training only**

| Way | Rarest class share, phase | Rarest class share, action | Different samples per epoch, phase and action |
| --- | ---: | ---: | --- |
| As it is | 3.6% | 1.3% | 63%, 63% |
| **Square root of class size** | 8.1% | 5.2% | 59%, 57% |
| Equal classes | 14% | 14% | 49%, 42% |
| Equal classes and recordings | 14% | 14% | 44%, 37% |

**Recommendation** · Start as it is, as the baseline. Then try the square root. It helps the rare classes and still shows most of the data. Equal classes repeat the rare clips many times. For triplets, no sampling fixes a class that one recording holds. Never rebalance validation or test.

## Labels against each other

| Check, training | Result |
| --- | --- |
| Phase order | 7 steps backward in 48 recordings. No run under five seconds. Four recordings have no phase 0 and four have no phase 5 |
| Action without a fitting tool marked | Median 2.6% of a recording. Highest four: 14%, 12%, 8% and 8% |
| One recording, dissection without a hook | 129 seconds. In the 40 viewed, bipolar forceps or scissors do the work in most. The label fits the picture |

In the seconds viewed from the highest two, a grasper or the irrigator works on the tissue, or the tool has just left the view. The label describes the step and the tool mark describes the second. These are kept.

An AI agent looked at the pictures: about 160 flagged images, 360 images in bands, 60 candidate segments, 6 long segments and 100 action seconds. This is an engineering look, not a clinical review.

**CholecT50 labels against Cholec80 labels**, 28 training recordings, 56,802 seconds · Agreement on six shared tools peaks at a shift of zero seconds (80%), and falls to 77 or 78% one second away. Phase agreement is above 98% at every shift tested and is highest one second earlier (99.5% against 99.2%). The two label sets agree to about one second. Two separate annotations explain part of the rest.

**CholecT50 images** · 947 black images in training and 424 in validation. None is used as a triplet sample or as evidence. 541 training samples (1.0%) have no view and 644 a poor view.

## Reproduce

```sh
export PYTHONPATH=.:src
python scripts/audits/measure_image_quality.py --images-root <unpacked cache> --out <private>/cholec80_quality.csv.gz
python scripts/audits/analyze_training_data.py --help
python scripts/audits/check_cache_resolution.py --videos-dir <Cholec80 videos> --cache-root <unpacked cache> --out <private>/cache_resolution.json
```
