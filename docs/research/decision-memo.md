# Core-28 decision memo

**Fund one left-hand measurement rig. Hold the LM-free keyboard.** On optical-only v3 replay, the continuous decoder reached **3.05 modeled WPM** (participant-bootstrap 95% interval 0.97 to 5.78). Giving the classifier the contact and acting finger raised that to **9.29 WPM** (3.66 to 16.66). Neither meets the proposed screen of 20 WPM with under 5% residual character error. The three-shot output mask left 205 of 3,162 intended characters unsupported. These are replay projections; no wearer typed or corrected text with the device. Rerun counts and intervals (`training/usability/integration-rescore.json`, private run artifact)

## What the wearer would have to correct

The six held-out participants contributed 1,581 distinct mapped physical presses. Two virtual conditions replayed those motions, yielding 3,162 targets and 3,600 negative contacts. A mapped target requires the Core-28 key, hand and finger to agree. For example, a physical Space struck by the wrong hand is a negative. The clock runs from `duration / 2 + 0.1 s` to the end of each recording. Counting once per recording gives **1,675.528 seconds and 22.65 offered WPM**, including pauses, negatives and acquisition gaps. All 3,162 targets are printable, including 104 spaces. There are zero mapped Backspace targets and zero valid early Backspace examples in the test recordings. E’s selected mask consequently cannot emit Backspace on these mounts.

| Held-out decoder | Taps per slot | Correct | Wrong | Abstained | Extra | Retained | Effective WPM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Integrated, production admission | 3 | 0 | 0 | 3,162 | 0 | 0% | 0.00 implied |
| Integrated, v3 partial diagnostic fits | 3 | 106 | 49 | 3,007 | 481 | 2.87% | 0.65 |
| Integrated, rerendered pose control | 3 | 107 | 56 | 2,999 | 491 | 2.88% | 0.65 |
| E, threshold 0.85 | 1 | 723 | 102 | 2,337 | 2,187 | 13.26% | 3.00 |
| **E, fixed 0.85** | **3** | **746** | **107** | **2,309** | **2,267** | **13.48%** | **3.05** |
| E, threshold 0.85 | 5 | 778 | 125 | 2,259 | 2,513 | 13.41% | 3.04 |
| E, conservative 0.97 | 3 | 111 | 3 | 3,048 | 136 | 3.36% | 0.76 |
| I, oracle contact and finger | 1 | 1,825 | 521 | 816 | 1,151 | 37.75% | 8.55 |
| **I, oracle contact and finger** | **3** | **1,921** | **459** | **782** | **1,062** | **41.02%** | **9.29** |
| I, oracle contact and finger | 5 | 1,948 | 374 | 840 | 967 | 43.26% | 9.80 |

E’s 2,267 three-shot extras comprise 1,912 unmatched emissions and 355 outputs at negative contacts. At 0.97 those counts fall to 104 and 32, but the model misses 3,048 targets. I can emit only at an oracle contact. All 1,062 of its extras occur at negatives; this protocol cannot measure between-contact false activations. Both decoders kept their original settings. The integrated row uses the published v3 diagnostic counts (`training/evidence/recorded-session/review-findings.json`, private run artifact).

### Earlier controls

The next two paragraphs describe the historical integrated fit and the separate label-removal control. Neither is the v3 fitted model.

The integrated pipeline rejected all 24 test hand fits. Applying its admission rule implies zero output. Its diagnostic reducer recorded 105 exact and 318 unmatched keys and omitted substitutions and negative-contact emissions. Since each of 1,522 commits can emit at most once, total emissions lie between 423 and 1,522. Only 339 mapped targets had a nearby commit, so at most 234 substitutions are possible. The interval reflects missing counts. The partial fit’s 81.0% correct ownership at known contacts and 13.1% exactly-once detection within 50 ms help explain the gap from oracle decisions to a sentence. Of Lane I’s 467 substitutions with both oracles, 391 involved the index fingers. Integrated evidence (`training/evidence/recorded-session/integration.json`, private run artifact) · [Scorer and reduction](../../training/integration-score.py)

**Removing annotation-triggered impacts kept the integrated result below 1 WPM.** We generated both hands for all 12 test recordings from the optical clock and landmarks alone. With the unchanged shared encoder and three-shot personal fits, 1,544 commits produced 587 keys. Of the 441 extras, 317 were unmatched and 124 hit negative contacts. Only early labels entered calibration. Restoring later labels for the historical threshold calculation changed zero of 24 hand thresholds and zero emitted key/time/hand tuples. The five-key difference also includes loss of plausible contact energy and the separately built firmware described below. It cannot identify the size or direction of the annotation effect in E or I. Control counts and wire hashes (`training/usability/pose-results.json`, private run artifact)

## One metric and its assumptions

Let `C` be exact keys, `W` substitutions, `A` abstentions and `X` all extra keys. There are `N = C + W + A` intended characters in `T` wall seconds. A correct attempt advances one character. An abstention consumes its time and the wearer retries. A substitution also requires a Backspace before retrying. Each extra requires a Backspace. The clock already includes the motion that produced the extra key. Assume immediate error recognition, a reliable Backspace costing one mean target interval `T/N`, and retries through the same decoder with the same error and background-motion mix. Over one representative cycle, `N` attempts and `W + X` edits advance `C` correct characters. Repeating the cycle gives

**Effective WPM = (12 N / T) × C / (N + W + X).**

The factor 12 converts characters per second to five-character words per minute. An all-abstaining device scores zero. At the three-shot v3 efficiency, 40 offered WPM projects to **5.39 WPM for E** and **16.41 WPM for oracle I**, assuming unchanged errors per attempt. Retries on the same unsupported key can fail indefinitely. Delayed discovery, failed Backspaces and restoring accidentally deleted text can all take more time. [Backspace-and-retype example](https://www.yorku.ca/mack/CHI01a.htm) · [Speed convention](https://www.yorku.ca/mack/RN-TextEntrySpeed)

E misses or substitutes 2,416 of 3,162 mapped targets on the first pass. On their own mounts, 205 target characters have no enabled output with enough calibration support. Every edit alignment to an empty-start transcription must lose or substitute these occurrences, even with unlimited retries. This implies **at least 6.48% residual CER** on the mapped reference strings using that head alone. Compute distance per recording before pooling. Measuring a wearer’s actual residual error needs the prompt and final text after natural correction. Use total Levenshtein distance divided by total reference length. Preserve the edit log to distinguish repaired errors from errors left in the text. [Soukoreff and MacKenzie’s unified error framework](https://www.yorku.ca/mack/chi03.html)

## How the historical validation set selected E's operating point

At three shots the four validation people provided 2,606 targets over 1,129.320 seconds. We rescored the archived validation counts at **11 confidence thresholds × 3 prototype weights × 2 slot masks × 2 refractory periods**. If `M` is the number of emitted keys, `W + X = M − C`. Ranking by `C / (N + M − C)` therefore uses only validation counts. It is monotone in exact-key F1, `2C / (N + M)`, on this fixed workload. Ties prefer more exact keys, then fewer emissions, then the archived order.

| Confidence threshold | 0.10 | 0.16 | 0.24 | 0.34 | 0.45 | 0.58 | 0.72 | **0.85** | 0.93 | 0.97 | 1.00 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Best validation rate retained, % | 5.98 | 6.70 | 7.48 | 8.59 | 9.90 | 11.52 | 13.15 | **13.99** | 9.77 | 3.44 | 0.00 |

The winner used weight 6, supported slots only and a 40 ms refractory period. It recovered **611 validation targets from 2,373 emissions**. After fixing that choice, its archived test score was 2.64 WPM. E’s separate conservative policy maximized exact validation keys within a budget of 201 unmatched emissions. It selected 0.97, weight 6, all slots and 40 ms. Neither policy used the six test people for tuning. [Sweep implementation](../../training/usability/joint_sweep.py)

## Smallest physical decision

Keep the dorsal reference and measure absolute hand position as laboratory truth. In J’s 2,825 matched oracle trials, expressing the fingertip relative to the dorsum instead of the keyboard cost 17.5 percentage points of exact identity (paired 95% interval 9.5 to 28.6). K’s refitted 208 Hz proximal-board comparison recovered 2,044/3,162 keys with the dorsal reference and 1,532 with a wrist reference. Both results support measuring hand drift and within-finger reach on the existing rig before spending on different IMUs. [Integration rescore](integration-rescore.md)

1. **Build one left Rev-A hand.** Use five finger IMUs and one dorsal IMU on an unmarked rigid surface. Pass the existing acquisition gate first. A failed one-hand purchase-gate attempt ends the round, so a gross failure can be found on the first mount. Reuse the planned three participants, each with an initial fit and two complete removals/remounts. Per mount collect three seconds of neutral, ten randomized taps at each of 17 positions, including outer-thumb rejection and left-thumb Backspace, plus 60 seconds each of quiet, mouse use, phone handling, scratching, gesturing, object handling and repositioning. Use three separate early passive-surface calibration taps per position, including reserved taps. Freeze the heads and thresholds before ten held-out blocks of 17 shuffled positions each, spacing isolated taps by ≥500 ms. Include reserved positions as negative trials. Preserve isolated and continuous results separately. [Existing one-hand protocol and purchase rule](../implementation/first-prototype-roadmap.md#wp2-one-hand-wearablecontact-pilot)
2. **Measure what the twin assumes.** Record raw axes, sequence, sensor-edge and host receipt times, clipping and repeats. Use synchronized calibrated cameras tracking the finger, dorsum and fingertip locations and an independent contact pickup to label time, digit and position with ≤5 ms alignment error. Hash wire bytes before annotation. Sweep no test thresholds. On identical trials, score both continuous emissions and oracle-routed identity, especially left-index R/T, F/G and V/B. Generate paired virtual signals from recorded kinematics using a renderer blind to all event annotations. Record contact-to-output latency, exact/wrong/abstain/extra counts and negative exposure. Equal key mix, clock, support and shot budget make a physical-minus-virtual comparison interpretable.
3. **Test a falsifiable claim.** Predeclare a ±10 percentage-point tolerance for the three-shot oracle exact-key fraction on the matched left-hand workload. Within each wearer, resample paired randomized tap blocks within mounts to form a 90% interval on the difference. If all three intervals lie inside the band, accept provisional agreement on this rig. If all three lie beyond the same edge, reject transfer at that tolerance. All other outcomes are inconclusive. Report every wearer and mount. The historical left oracle was 804/1,424 (56.5%) on its own key mix. The existing nine-attempt purchase rule requires ≥90% correct contact/finger overall, ≥80% recall per position, median signal/noise energy ratio ≥4 per finger, zero extra events, no bad or saturated frames and acceptable safety in every attempt.
4. **Measure the edit cost before buying a second hand.** In a separate recording with an isolated feedback display, give each mount two different 200-letter left-hand-only, space-free randomized copy blocks, one without correction and one with ordinary manual correction. Counterbalance block order across mounts and use the real left-thumb Backspace. Time a matched physical-keyboard block to establish each wearer’s attainable one-hand cadence. Capture attempted retries, successful deletes, time to notice and repair, final strings and cue-to-completion time. Stop each block at five minutes and keep unfinished suffixes as errors. For the manual block, require each wearer’s pooled corrected text to reach 20 five-character words/min with <5% residual CER. Credit `max(0, reference length − residual edit distance)` characters over actual elapsed time, including failed edits and timeouts. Passing these one-hand screens supports funding the second rig and full two-hand testing. If the same wearer falls below 20 WPM on the reference keyboard, treat the one-hand speed result as inconclusive for two hands. When reference cadence suffices, a miss on product speed with good oracle identity directs attention to detection or editing. Weak physical oracle identity after alignment and acquisition pass points to same-finger separability. The existing Gate 3 separately requires ≥15 WPM, ≤10% UER and at least 95% task completion in a larger two-hand study. [Feasibility contract](usable-text-entry-feasibility-contract.md)

**The owner decides the product boundary.** If literal entry of names and arbitrary letter strings is essential, keep LM-free Core-28 gated on physical evidence. If fluent prose is the priority, authorize a separate language-assisted mode and test its error on unfamiliar names as well as ordinary phrases. TapType reached 19 WPM at 0.6% character error using an n-gram model after 30 minutes of training. If a command interface has value, evaluate a small, explicit alphabet on its own tasks. Each choice changes what the wearer can enter reliably. [Streli et al., TapType, CHI 2022](https://siplab.org/projects/TapType)

## Evidence and reproduction

The [integration rescore](integration-rescore.md#reproduce) gives the command for the v3 table. Both the joint and identity models were replayed from their fixed weight files. The following provenance and commands describe the older experiment at `77007f17`.

The Crabbox verified manifest SHA-256 `281071fcca5ffa0a77fe1a4fb299538b3b9e4729a5c75b4e264eb34219c8d091` and all 65 payload hashes, including layout and split (20/4/6). The continuous scores use a one-to-one, same-hand match within 15 ms of contact plus 12 ms. Lane I uses oracle rows and windows ending by contact. Review finding 6 changed only an acting-finger annotation and changed 27/128 simulated hand frames, including a 578-count difference 10.008 ms after contact. Earlier impacts can enter I’s pre-contact window too. The new control uses the original centered optical smoothing, clock, mount seeds, profiles and firmware source. On six reference recordings we deleted all press rows, and on six alternates we shifted times and permuted keys and actors. We also cleared quiet annotations. Across 1,340,885 frames, every receipt and all 160 wire bytes matched. Clearing or shuffling raw key/finger columns on 402,421 optical rows also preserved the clock and both hands’ geometry. The build reproduced the original frozen firmware binary (`447d2560…`), while the historical integrated artifact recorded another build of the same source (`a2d4eb3b…`). All historical mapped press windows were identical in the original integration audit. The source archive and rebuilt optical-library digests are recorded with the control. The two conditions share motions, and pauses on a physical keyboard provide limited evidence about everyday false activations. [Recorded replay and license](../implementation/digital-twin.md#recorded-session-replay)

Run from this repository **inside a Crabbox** with Python ≥3.11, NumPy and the private volume copy at `$FROZEN`. The comparison uses integration `fc15228`, E `f843b29`, I `99734c5` and review `ab13f0b`. For physical collection, bind the private E and I encoders to their published SHA-256 digests (`b2bc419d…` and `29a6d9cb…`). The sweep reads validation counts to rank policies. Its `--test` option retrieves the held-out row for the winner.

```sh
git show f843b29:training/joint/results.json > /tmp/joint.json
git show 99734c5:training/key-identity/results.json > /tmp/oracle.json
python training/usability/frozen_audit.py "$FROZEN" > /tmp/audit.json
python training/usability/joint_sweep.py /tmp/joint.json
python training/usability/joint_sweep.py /tmp/joint.json --test
python training/usability/compare.py /tmp/audit.json \
  training/evidence/recorded-session/integration.json /tmp/joint.json /tmp/oracle.json
```

For the pose-only control, the Crabbox used Python 3.12, NumPy 1.26.4, pandas 2.2.3, Node 20.19.2 and Clang/LLD 19.1.7. Export `$FROZEN` and `$TWIN_MOCAP_DIR` as private paths outside the checkout. The How We Type v2 archive and derived recordings are CC BY-NC 4.0. Credit Anna Maria Feit, Daryl Weir and Antti Oulasvirta. [Source archive](https://doi.org/10.5281/zenodo.4047775)

```sh
python twin/mocap/build-sessions.py "$TWIN_MOCAP_DIR/motion.zip"
export TWIN_FIRMWARE="$TWIN_MOCAP_DIR/pose-firmware.wasm"
bash twin/build-firmware.sh "$TWIN_FIRMWARE"
bazel build -c opt //training:session-segments //training:ownership-replay
python training/usability/pose_control.py "$FROZEN" "$TWIN_MOCAP_DIR/sessions-v1" "$TWIN_MOCAP_DIR/pose-tapes"
OPENBLAS_NUM_THREADS=1 python training/usability/integrated_control.py \
  "$TWIN_MOCAP_DIR/pose-tapes" "$FROZEN" \
  bazel-bin/training/session-segments bazel-bin/training/ownership-replay
```
