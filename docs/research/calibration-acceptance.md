# Why the recorded sessions fail calibration

**The recordings omit movements that the product explicitly prompts.** On leak-free v3, all 24 held-out hand fits stopped at position coverage. None reached the ownership or intent check. The replay also dropped valid punctuation labels. Restoring those labels recovers 26 of the 804 missing fitting taps, too few to complete any hand. There is no evidence here for lowering a threshold or for telling any of the six typists to tap harder.

## Which check stopped the fit?

The firmware acquires frames. The Rust host's `HandDecoder::calibrate_split` validates the examples, fits finger ownership, then walks the 17 physical positions in layout order. It requires three valid taps at **each** position, even those that produce no key. Only after coverage passes does it use the disjoint threshold block to check finger predictions, idle count, finger coverage and separation of idle and tap energy.

This is the hand-fit check that the recorded benchmark invokes. The [guided calibration engine](../../src/calibration_engine.rs) also requires both hands, keyboard warm-start and passive-surface coverage, a capture journal, and separate locked validation before admitting an artifact. How We Type provides none of that passive-surface evidence. A successful hand fit alone would not demonstrate that a wearable was ready to type. The historical 22 acting-finger rejections reported for the earlier decoder are not the first errors returned by the v3 fitter.

The table accounts for all 24 attempts. A margin of −3 means zero observed against three required; −2 means one against three. “First” is the first incomplete position in native layout order. A hand usually lacks several positions.

| First incomplete position | Margin (taps) | Hands before | Hands after |
|---|---:|---:|---:|
| Left Q | −3 | 12 | 12 |
| Right U | −3 | 5 | 5 |
| Right Y | −3 | 2 | 2 |
| Right J | −2 | 1 | 1 |
| Right comma (reserved) | −3 | 4 | 0 |
| Right comma (reserved) | −2 | 0 | 2 |
| Right O | −3 | 0 | 2 |
| **Total** | | **24** | **24** |

The [scoring command](../../training/README.md#score-tap-detection-and-ownership-together) writes a private 24-row CSV. Each row gives the person, mount, hand, native rejection strings, first and total shortfalls, missing taps for every position, and downstream counts. Individual results stay outside the repository.

## What caused the shortfall?

How We Type recorded people typing text on a physical keyboard. The replay uses the first 40% of each recording for the personal fit, the next 10% for threshold evidence and the second half for scoring, with its original 100 ms guard. Both mounts replay the same person's movement. Three shots is a cap per position: repeated letters cannot substitute for a missing movement.

| Cohort | Hands | Missing taps before | Missing taps after | Still missing if every early frame were usable |
|---|---:|---:|---:|---:|
| Training, 20 people | 80 | 2,579 | 2,538 | 2,276 |
| Validation, 4 people | 16 | 454 | 439 | 384 |
| Test, 6 people | 24 | 804 | 778 | 746 |

There are two distinct replay problems:

1. **A known rejection target was treated as unknown.** The twin assigns a physical position only when the recorded symbol, hand and acting finger agree. For example, a comma struck with the right middle finger has a position and no output key. The extractor used the output key as its fitting label, so it discarded that evidence. The test recordings contain 76 usable early taps at assigned reserved positions. After capping each position at three taps, they fill 26 requirements. Off-finger presses still train no physical position; their raw symbols do not override the actor.
2. **The archive cannot supply the product's prompt set.** Neither outer-thumb no-key target has a corresponding keyboard event. Across all 60 recordings there were zero assigned outer-thumb taps, even when looking beyond the fit block. After restoring punctuation, each test hand still fell short of the three-tap minimum at 5 to 17 positions. The totals ranged from 14 to 51 missing examples per hand. The mean was **32.42**, with a 95% participant-cluster bootstrap interval of **27.33 to 37.58**, resampling the six people with both hands and mounts together. Counting even invalid early endpoints could remove only 32 more deficits. It would admit no additional hand.

This is a mismatch between the replay procedure and the guided setup. The training typists show it too. These sessions cannot tell whether a wearer who followed the prompts would pass. Later gates may have problems of their own; their results cannot explain a fit that already returned for missing taps.

The disjoint threshold block has a second coverage problem: **all 24 test hands** and **78/80 training hands** lack a labeled tap for at least one of the five fingers. Fifteen test hands supply fewer than three sampled idle windows. Of the 15 hands with *any* idle and tap energy to compare, six have a minimum tap energy at or below their maximum idle energy. The private table gives the signed gap in squared sensor counts; a missing comparison has no margin. These are measurements of incomplete blocks, not later native vetoes. The recordings provide no basis to decide whether changing the energy rule would improve a complete guided calibration.

## Fix and product consequence

The extractor now keeps **physical position** and **output key** separately. Native calibration receives named reserved taps. The key scorer still treats them as negatives. At three shots, the native helper feeds the unlabeled later wire frames into `CausalPipeline` with the actual fitted Rust decoder. A fit error returns no keys. The scorer excludes decoder warm-up, requires both hand fits before counting an output from the pair, and retains every mapped target even on rejected mounts.

The partial research head is reported separately. It ranks supported slots using the frozen AKB1 encoder and pools nonmatching presses with a known hand and finger into negative prototypes. It does not require full geometry. A positive software control with complete geometry makes the native decoder emit the expected A on a later tap. Withholding only the reserved outer-thumb fitting evidence makes the same query produce no key.

| Three-shot held-out path | Hands accepted | Exact | Wrong | Abstained | Keys on negatives | Unmatched keys |
|---|---:|---:|---:|---:|---:|---:|
| Strict fit before | 0/24 | 0 | 0 | 3,162 | 0 | 0 |
| Strict fit after | 0/24 | 0 | 0 | 3,162 | 0 | 0 |
| Frozen partial diagnostic | Not required | 106 | 49 | 3,007 | 128 | 353 |

The strict path delivered zero keys on 3,162 targets and 3,600 negative contacts. That is zero throughput on this workload. Accuracy *among admitted wearers* and false activations *while armed* are undefined. Zero of six people had even one admitted hand: the exact two-sided 95% binomial interval on that participant endpoint is **0% to 45.9%**. Treating the 24 hands or 3,162 presentations as independent participants would give a misleading interval. The diagnostic recovered **3.35%** of targets (95% person-cluster interval **1.06% to 7.85%**). The percentile intervals use all 46,656 ordered six-person resamples; the diagnostic rate pools exact keys and targets within each resample.

No product threshold, shot count, prompt order or retry rule changed. **Added user time: zero.** The [existing guided setup](../implementation/calibration-experience.md#passive-surface-transfer) requests 102 passive fitting taps plus ten separate threshold taps and quiet evidence. At 1.8 seconds per retained target segment, the 102 fitting prompts alone occupy at least 183.6 seconds before preparation and delays. That is a schedule bound; these recordings did not measure a person's setup time.

To test calibration quality, record all 34 prompted positions on the passive surface, including both outer thumbs and left-thumb Backspace. Preserve failed attempts. Use disjoint ordinary motion and held-out presses to compare accepted and rejected calibrations at the same shot budget. This replay has no accepted group for that comparison.

## Evidence

The base at `8f97c70d` regenerated all **60/60** example archives byte-for-byte, including the native fit receipts, against the private `ik-recorded-sessions-v3` manifest (SHA-256 `25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07`). The corrected run used the same six test people and raw IKS3 captures. It compared all 20 original fields other than the fit result against the frozen examples in every recording: the signed IMU windows, labels, timing, validity, diagnostic commits, and exposure agreed. An independent join to the original optical annotations reproduced the coverage deficits. All 48 first-rejection messages (24 hands × before/after) agreed with the tabulated positions and margins. No parameter was selected on these people.

The optimized x86_64 Modal-backed Raft run passed **41/41 Bazel tests** and built both Zephyr UF2 images. The additional Python admission and ownership suites passed **10/10** and **4/4**. Aggregate scorer output (`training/evidence/recorded-session/calibration-acceptance.json`, private run artifact) · [Native fit and stream replay](../../training/session-segments.rs) · [Frozen scorer](../../training/integration-score.py)

Source: Anna Maria Feit, Daryl Weir and Antti Oulasvirta, [How We Type, v2](https://doi.org/10.5281/zenodo.4047775), CC BY-NC 4.0. The evidence is from recorded motion rendered into modeled IMU signals, not a physical wearable.
