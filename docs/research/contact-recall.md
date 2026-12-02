# Where the integrated keyboard loses contacts

**The personal shape threshold is the largest loss.** At ±15 ms, 2,982 of 3,162 intended presses had usable input and at least one personal template on the correct hand. Only **387** reached an uncapped shape similarity of 0.90 against any of those templates. That condition excluded **2,595 presses, 82.1% of all targets** (95% person-bootstrap interval 59.0% to 93.2%). The amplitude cap excluded no additional targets at this stage. Local peak timing cost 31; cooldown cost 16.

Lowering the threshold to **0.75**, selected on 20 training typists, raised held-out same-hand contact recall from **10.8% to 33.1%** and recovered **249 instead of 106 exact keys**. Unmatched key outputs also rose from **353 to 1,033**. That is 680 more unmatched keys for 143 more correct ones. **Keep the product setting unchanged.** This is a useful diagnostic intervention, not an acceptable typing mode.

## Loss funnel

Each cell is a count on the same six held-out typists. The 3,162 presentations comprise 1,581 distinct physical presses, each replayed under two virtual mounts. The window is centered at the recorded key-down **plus 12 ms**. Its edges are `[−3, +27] ms` relative to key-down at the ordinary tolerance and `[−18, +42] ms` at double tolerance. Widening the window changes scoring only; both columns for a threshold use identical receipts and outputs.

| Targets surviving each stage | 0.90, ±15 ms | 0.90, ±30 ms | 0.75, ±15 ms | 0.75, ±30 ms |
|---|---:|---:|---:|---:|
| Intended mapped press | 3,162 | 3,162 | 3,162 | 3,162 |
| Matched detector receipt on either hand | 343 | 477 | 1,132 | 1,787 |
| Receipt on the correct hand | 340 | 470 | 1,048 | 1,644 |
| Accepted owner is the correct finger | 297 | 415 | 925 | 1,411 |
| Personal intent/energy gate passes | 201 | 287 | 493 | 741 |
| Personal slot head available | 199 | 282 | 420 | 639 |
| Intended key anywhere in the ranked list | 197 | 280 | 416 | 635 |
| Intended key in top three | 171 | 247 | 386 | 596 |
| Intended key ranked first | 117 | 175 | 271 | 417 |
| **Correct emitted key, published scorer** | **106** | **157** | **249** | **386** |
| Wrong emitted key on a mapped press | 49 | 62 | 70 | 94 |
| Mapped press with no matched key | 3,007 | 2,943 | 2,843 | 2,682 |
| Emitted key on a matched negative press | 128 | 169 | 276 | 381 |
| **Unmatched emitted key** | **353** | **248** | **1,033** | **767** |
| Detector receipts, including abstentions | 1,544 | 1,544 | 8,010 | 8,010 |
| Receipts unmatched to any distinct logged press | 941 | 684 | 6,070 | 4,904 |
| Of those, no press even inside the window | 931 | 675 | 5,980 | 4,668 |

The funnel assigns a receipt to at most one press. It gives same-hand contacts first claim, including the 3,600 noncanonical or otherwise negative annotated contacts, in chronological order. Each contact takes its nearest unused receipt. Unmatched contacts can then take opposite-hand receipts; logged contacts without a hand annotation can use the remainder. For the last key score, the original one-to-one matcher runs afresh on **emissions** and known same-hand contacts. An abstention cannot consume a target. The key head includes a supported negative class in its ranking and applies its 1.25 squared-distance margin before emitting.

### By finger

Counts are paired **±15 / ±30 ms**. The first table uses the native 0.90 detector. The second uses the training-selected 0.75 detector. “False” counts unused receipts assigned to the named digit by the owner; there is no ground-truth finger for a false receipt.

| Native | Targets | Either hand | Correct hand | Correct owner | Any rank | Top 3 | Top 1 | False |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Thumb | 104 | 8 / 8 | 8 / 8 | 8 / 8 | 0 / 0 | 0 / 0 | 0 / 0 | 34 / 30 |
| Index | 1,648 | 217 / 286 | 214 / 283 | 187 / 249 | 140 / 196 | 114 / 163 | 73 / 109 | 370 / 266 |
| Middle | 830 | 79 / 123 | 79 / 121 | 63 / 102 | 50 / 71 | 50 / 71 | 37 / 53 | 242 / 162 |
| Ring | 398 | 21 / 34 | 21 / 32 | 21 / 30 | 7 / 13 | 7 / 13 | 7 / 13 | 51 / 35 |
| Pinky | 182 | 18 / 26 | 18 / 26 | 18 / 26 | 0 / 0 | 0 / 0 | 0 / 0 | 47 / 34 |
| Space (subset of thumb) | 104 | 8 / 8 | 8 / 8 | 8 / 8 | 0 / 0 | 0 / 0 | 0 / 0 | n/a |

| Lower threshold | Targets | Either hand | Correct hand | Correct owner | Any rank | Top 3 | Top 1 | False |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Thumb | 104 | 34 / 57 | 34 / 46 | 34 / 46 | 0 / 0 | 0 / 0 | 0 / 0 | 307 / 280 |
| Index | 1,648 | 552 / 867 | 510 / 794 | 426 / 653 | 261 / 380 | 231 / 341 | 154 / 233 | 1,468 / 1,077 |
| Middle | 830 | 284 / 466 | 257 / 431 | 224 / 370 | 117 / 197 | 117 / 197 | 79 / 126 | 1,183 / 876 |
| Ring | 398 | 168 / 254 | 155 / 234 | 151 / 211 | 38 / 58 | 38 / 58 | 38 / 58 | 678 / 561 |
| Pinky | 182 | 94 / 143 | 92 / 139 | 90 / 131 | 0 / 0 | 0 / 0 | 0 / 0 | 756 / 660 |
| Space (subset of thumb) | 104 | 34 / 57 | 34 / 46 | 34 / 46 | 0 / 0 | 0 / 0 | 0 / 0 | n/a |

At 0.90 another 197 / 157 unused receipts had no accepted owner; at 0.75 that number was 1,678 / 1,450. The [aggregate](../../training/contact-recall/aggregate.json) also breaks out all ten hand/finger combinations. The private `by-typist.csv` contains the six individual rows for every group, setting and tolerance, with both mounts pooled. Its 408 rows stay outside source control. The reproduction command below writes it next to the private counts.

**Space never had a calibrated path to a key.** Only 104 of 728 physical Space presentations used the mapped right thumb. All 104 had valid input and a three-tap Space contact template. At ±15 ms, the detector and finger owner identified 8 of them at 0.90 and 34 at 0.75. Neither of the two contributing mounts had a finite right-hand [intent threshold](../../training/session-data.py), so every right-hand receipt failed that gate regardless of energy. Neither mount had a fitted [right-thumb slot head](../../training/session-score.py) to rank a key. The replay cannot tell whether those thumb taps were too weak. There were no mapped left-thumb Backspace or right-pinky targets.

The audit used the archived right-hand `exposure[1].threshold` and the valid right-thumb labels in the first 40% of each contributing recording. Calibration needs both tap and quiet samples from the separate 40% to 50% block to set a finite threshold. Which input was missing from that block remains unmeasured. To fit a thumb head, the slot scorer needs at least two labels with three early examples each.

## What removed the most presses?

These are nested *opportunity* counts on the correct hand. They ask whether **any** window could pass a gate before imposing the remaining conditions.

| Native detector gate | ±15 ms | Lost here | ±30 ms | Lost here |
|---|---:|---:|---:|---:|
| Mapped targets | 3,162 | | 3,162 | |
| Usable consecutive score/confirmation frames, with a template on that hand | 2,982 | 180 | 2,982 | 180 |
| Any uncapped shape cosine ≥0.90 | 387 | **2,595** | 494 | **2,488** |
| After the symmetric threefold amplitude cap | 387 | 0 | 494 | 0 |
| Qualifying local maximum, including its confirmation receipt | 356 | 31 | 475 | 19 |
| After the 12-frame same-hand cooldown | 340 | 16 | 470 | 5 |

The [product detector](../../src/pipeline.rs) averages the first three valid examples per supported slot into one 24-component shape: four means of six finger-minus-dorsal axes, with initial acceleration removed. At 200 Hz, one more frame confirms a local maximum. The amplitude cap and cooldown do not account for the large loss at 0.90. A miss at the cosine comparison means no sufficiently similar shape **at this operating point**. It does not show the wearer failed to touch, or that a physical tap was too soft. The early examples and query both come from continuous keyboard text, not from a slow prompted calibration experiment.

The ordinary same-hand count rose by only 130 when tolerance doubled. Keeping ±15 ms and moving the center to −48, −18, +12, +42 and +72 ms relative to key-down found respectively **36, 74, 340, 101 and 30** targets. No tested fixed shift explains the missing thousands. Even with an unlimited window, 1,544 distinct receipts could serve at most 1,544 of the 3,162 targets. The replay has no independent skin-contact clock, so finger-specific or press-specific timing differences remain possible.

## Detector operating curve

Each point uses the same early three-shot fit, 60 ms same-hand cooldown, one-frame peak confirmation, candidate head and ±15 ms clock. The denominator for false activity is **27.925 wall minutes**, counted once across the simultaneous hands. An unmatched detector receipt can abstain; it is not the same as an unmatched output key.

| Similarity | Same-hand recall | Unmatched receipts/min | Correct keys | Unmatched keys | Effective WPM |
|---:|---:|---:|---:|---:|---:|
| 0.950 | 2.94% | 5.3 | 44 | 73 | 0.30 |
| 0.925 | 6.45% | 16.2 | 74 | 197 | 0.48 |
| **0.900, native** | **10.75%** | **33.7** | **106** | **353** | **0.65** |
| 0.875 | 15.43% | 55.6 | 146 | 498 | 0.85 |
| 0.850 | 20.27% | 82.9 | 168 | 630 | 0.94 |
| 0.800 | 27.67% | 146.1 | 213 | 843 | 1.11 |
| **0.750, train-selected** | **33.14%** | **217.4** | **249** | **1,033** | **1.24** |
| 0.700 | 37.19% | 296.5 | 278 | 1,221 | 1.33 |
| 0.650 | 39.82% | 375.9 | 289 | 1,445 | 1.32 |
| 0.550 | 43.07% | 529.3 | 307 | 1,828 | 1.30 |

The 20 training people supplied 12,404 mapped presentations. Setting 0.75 maximized their projected effective WPM (1.628; 0.80 gave 1.626; native 0.90 gave 1.171). Its selection was saved before scoring the six test people. Values at other test thresholds describe the curve; none was selected from that curve.

| Held-out ±15 ms | Native [95% interval] | Train-selected [95% interval] | Paired change [95% interval] |
|---|---:|---:|---:|
| Same-hand recall | 10.75% [5.53, 23.18] | 33.14% [27.65, 43.84] | +22.39 points [18.38, 25.30] |
| Exact keys / all targets | 3.35% [1.06, 7.85] | 7.87% [2.83, 14.91] | +4.52 points [1.51, 8.01] |
| Unmatched detector receipts/min | 33.70 [18.69, 47.81] | 217.36 [153.25, 287.08] | +183.66 [124.34, 250.88] |
| Unmatched emitted keys/min | 12.64 [2.99, 25.02] | 36.99 [8.58, 65.86] | +24.35 [5.73, 45.50] |
| Effective WPM | 0.65 [0.33, 0.84] | 1.24 [0.67, 1.85] | +0.59 [0.17, 1.11] |

| Held-out ±30 ms | Native [95% interval] | Train-selected [95% interval] | Paired change [95% interval] |
|---|---:|---:|---:|
| Same-hand recall | 14.86% [8.40, 30.40] | 51.99% [44.59, 65.36] | +37.13 points [31.08, 40.75] |
| Exact keys / all targets | 4.97% [1.69, 10.90] | 12.21% [3.88, 22.71] | +7.24 points [2.02, 13.45] |
| Unmatched detector receipts/min | 24.49 [13.02, 36.96] | 175.61 [118.58, 236.22] | +151.12 [99.91, 210.94] |
| Unmatched emitted keys/min | 8.88 [1.12, 19.94] | 27.47 [4.51, 53.76] | +18.59 [3.48, 34.81] |
| Effective WPM | 0.98 [0.51, 1.29] | 1.98 [0.94, 3.33] | +1.01 [0.21, 2.08] |

The intervals enumerate all 46,656 ordered resamples of six people, preserving both mounts, settings and timing windows within a person. Pool counts before computing rates. Effective WPM is `(12N/T) × C/(N+M−C)`, where `N` is all mapped targets, `T` is wall seconds, `C` is exact keys and `M` is all emitted keys. This projects immediate corrections with a working Backspace. It is not measured typing speed.

### What fits the native false-event budget?

At ±15 ms on the 20 training typists, the native detector matched **2,560 of 12,404** intended presses on the correct hand and left **3,830 detector receipts unmatched**. Of the ten measured settings, only 0.90, 0.925 and 0.95 stayed within that budget. The two stricter settings matched 1,765 and 876 intended presses respectively. None of the tested threshold changes improved training recall at the native false-event budget.

The separate-tap comparison remains **unrun**. It would take the best match to any of the same three calibration taps instead of comparing against their mean. The training criterion is more than 2,560 same-hand matches at no more than 3,830 unmatched receipts. Among qualifying thresholds, prefer the most same-hand matches, then the most exact keys, then the fewest unmatched keys. Only the winner would go to the six held-out typists. There is no training or held-out result for this variant.

## Why Lane O found 845

Lane O used the frozen **joint** detector and its supported-key logits, not these native template receipts. Its 845 targets with the intended key available at any qualifying same-hand event gave an optimistic **6.05 WPM** ceiling (95% person interval 2.45 to 10.17). Here only **340** targets have *any* same-hand event at the native setting, and **197** have the intended key after routing and gating. Crediting all 340 even without testing key eligibility gives at most **2.44 WPM**. The two ceilings do not conflict.

## Reproduce

Copy the manifest, pinned encoder, layout, split, and training/test files under `examples/` and `joint/dense/` from private `ik-recorded-sessions-v3` to `/private/v3` in a disposable research workspace. The [driver](../../training/contact-recall/study.py) verifies the v3 manifest (`25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07`) and the files read. The [replay](../../training/contact-recall/detector.py) verifies each recording's baseline commit receipts and windows against the native archive. The [matcher](../../training/contact-recall/measure.py) counts events separately from emitted keys.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 training/contact-recall/study.py \
  /private/v3 /private/results /private/results/aggregate.json
```

Three-shot partial heads are calibrated on the first 40% of each recording; the next 10% supplies the intent threshold. Scoring begins at half duration plus 100 ms. All inputs are modeled IMUs from actual optical motion. The strict product fit admitted **zero of 24 hands**. No field false-event rate or bare-desk timing claim follows from these diagnostic fits. The operating point was evaluated in research code only; no firmware or product source changed.

Data: Anna Maria Feit, Daryl Weir and Antti Oulasvirta, [*How We Type*](https://doi.org/10.5281/zenodo.4047775), CHI 2016, CC BY-NC 4.0. Next, measure first touch independently on the proximal-board rig, including soft thumb presses, ordinary hand motion and repeated same-hand taps. Compare any replacement detector at the same false-event rate as this baseline.
