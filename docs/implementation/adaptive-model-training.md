# Adaptive model training on digital-twin captures

## Corrected recorded-session results

Removing the simulated impact driven by the annotated finger changed the inputs to all three models. On the six held-out typists, the integrated detector recovered **106 of 3,162 mapped key presentations** at three shots and emitted 353 unmatched keys. The joint model recovered 746 and emitted 1,912 unmatched keys at its selected operating point. Supplying the true contact and finger raised the key-identity result to 1,921. The last result measures key choice when the caller already knows when and with which finger the person pressed.

| System, three calibration taps per slot | Original exact / 3,162 | Corrected exact / 3,162 | Original unmatched | Corrected unmatched |
| --- | ---: | ---: | ---: | ---: |
| Integrated tap detector, ownership and slot head | 105 (3.3%) | 106 (3.4%) | 318 | 353 |
| Lane E, joint model, selected operating point | 645 (20.4%) | 746 (23.6%) | 1,857 | 1,912 |
| Lane E, same model, conservative operating point | 66 (2.1%) | 111 (3.5%) | 135 | 104 |
| Lane I, oracle contact and finger, 200 ms pre-contact | 1,915 (60.6%) | 1,921 (60.8%) | n/a | n/a |

The denominator includes 1,581 distinct physical presses replayed under two mounts. Strict production calibration admitted zero of 24 hand and mount pairs at one, three and five shots. The integrated counts use the partial diagnostic fits. Of the 3,162 presentations, 2,982 had usable inputs. Lane I also emitted keys on 1,062 of 3,600 annotated negative contacts, down from 1,073. Its wrong keys on mapped contacts fell from 467 to 459, and abstentions increased from 780 to 782. The integrated detector made 1,544 commits, with exactly one same-hand commit within 15 ms on 166 mapped presentations and within 50 ms on 416. Its 353 unmatched emissions comprised 157 during ordinary movement and 196 within 250 ms of a press. It emitted none during labeled quiet time. Native ownership replay matched 23,154 decisions across all three shot counts.

### How much the labels changed

The controlled comparison held the firmware, landmarks, mount, electronics, seed and wire receipt times fixed. It replayed all 12 held-out recordings twice, changing only the annotation-driven impact. The original replay reproduced every eligible archived contact window byte for byte. Removing the impact changed sensor axes in **408,074 of 1,340,885 hand frames**.

| Held-out model input | Changed | Eligible |
| --- | ---: | ---: |
| Integrated aligned encoder inputs and ownership descriptors | 2,906 | 2,982 |
| Continuous 16-frame window from the midpoint, used by the joint model | 247,625 | 626,704 |
| Lane I, raw 200 ms ending at or before contact | 2,037 | 2,982 |
| Lane I, 179-value reach descriptor at the model input | 2,034 | 2,982 |

A separate audit removed the scored press annotations before fitting the earlier intent threshold. This changed **zero eligible quiet rows and zero thresholds** across the 24 held-out hand and mount pairs and the 16 validation pairs. Requiring each quiet exclusion window to lie within the threshold block also changed zero fitted thresholds in those pairs. The regression fixture still exposes the original bug: moving one scored press previously changed the earlier fit from 5,050 to 50.5. Both label placements now fit 50.5. Lanes E and I use their own fixed decision thresholds at evaluation.

The corrected runs kept the original 20 training, four validation and six test participants, calibration counts, model recipes and operating points. In the full corrected replay, 35,233 of 42,583 valid annotated training windows changed. Among 21,145 valid mapped training windows, 9,257 already differed in the portion preceding contact. Each lane retrained on the corrected 20-person training set. The scores include the firmware and admission fixes below as well as removal of the simulated impact. They measure performance on modeled wearable signals. The controlled comparison above isolates the effect of the finger annotation on the inputs. A second generation reproduced all 60 IKS3 recordings and example files byte for byte. Independent extraction also reproduced all 180 Lane E sparse, dense and Lane I history files. Private examples, models and reproduction scripts use the volume `ik-recorded-sessions-v3`. Aggregate evidence (`training/evidence/recorded-session/review-findings.json`, private run artifact) · [Reproduction commands](../../training/README.md#score-tap-detection-and-ownership-together)

### Lane G findings on the integrated revision

| Finding | Status | Change and regression evidence |
| --- | --- | --- |
| H1. Repeat beyond 10,000 µs | Fixed | The board captures INT1 in hardware at 1 MHz and bounds age at the D8 cut. The firmware test covers capture phase, the age boundary and wrap. Physical bench timing remains unmeasured. |
| H2. Frozen aggregate device time | Fixed | Gate 0 and the session audit require strictly advancing device time. A waveform with six valid repeats and a frozen cut fails continuity. |
| H3. Scored label changes the training threshold | Fixed | Both fit labels and the complete 250 ms quiet exclusion must lie in the threshold block. Moving the later press leaves the fitted value unchanged. |
| H4. Training accepts corrupt or reordered IKS3 | Fixed | The native production reader verifies record integrity, controller and boot binding. Adjacent frame checks reject swapped sequences inside a window. |
| M5. Legal repeat aborts axis commissioning | Fixed | Each face retains all received frames and ends after 600 distinct target conversions. Its report records the full frame count. A 601-frame fixture includes a repeat. |
| M6. Acting-finger label changes IMU bytes | Fixed | The recorded replay derives motion from optical landmarks. Changing finger, key and event time preserves the same nonempty wire stream. |
| M7. Stale or post-EOF contact gets credit | Fixed | Rust and Python require the last causal frame to be less than 6 ms old. An unavailable contact stays in the denominator as an abstention. |
| M8. Archived-training importer rejects legal repeats | Fixed | The compressed-capture importer uses the same native admission path. A legal flagged repeat passes its window check. |
| M9. Interrupt during D9 drops a conversion in WASM | Fixed | The simulator records the physical edge and defers interrupt service until the protected publication ends. The D9 overlap fixture retains the conversion. |
| M10. Independent simulator boots reuse identity | Fixed | Each boot has an instance ID bound into the manifest and wire records. Explicit instance IDs reproduce a run. Independent boots have distinct IDs. |
| M11. Evidence changed under the same schema ID | Fixed | Manifest and template v5, validation v3 and axis report v2 identify the current contracts. Schema tests reject old IDs. Archived evidence retains its original verifier. |
| M12. Replay builder fails with pandas copy-on-write | Fixed | The builder subtracts the time origin out of place. A pandas 3.1.2 fixture passes, and the complete rebuilt optical library matches the published digest. |
| M13. Lost host frame looks like six sensor regressions | Fixed | Gate 0 checks repeated selections across adjacent frames and scores transport loss separately. A dropped-snapshot waveform verifies attribution. |
| L14. Viewer crashes or shows future samples | Fixed | An empty hand or a cursor before the first receipt shows “No sample yet” and an empty trace. |
| L15. Viewer calls a repeat an overrun | Fixed | The selected sensor’s repeat bit and the acquisition-overrun bit have separate readouts. |
| L16. Viewer shows the anatomy donor’s participant ID | Fixed | A saved recording displays its motion-source participant. A browser replay exercised the participant, occlusion and repeat readouts together. |
| L17. Runtime docs describe healthy repeats as faults | Fixed | The runtime contract distinguishes a repeated conversion with verified age and payload from an aggregate clock stall or unflagged sensor stall. |

The corrected revision passed **41 of 41 Bazel targets** in an optimized x86_64 build, including both Zephyr controller images. The CLI target passed all 77 cases and the controller-source target passed all eight. Both ran inside a Debian Linux kernel on the same Modal Raft box to exercise exclusive terminal access and sparse files. Seven supplemental Python admission tests and four ownership tests passed. A headless Chromium replay exercised a missing hand, a delayed first receipt, a legal repeat and the saved participant identity.

## Historical integrated continuous replay

This section and the following recorded-session baselines describe the earlier annotation-conditioned simulator at their published revisions.

On six held-out typists, the staggered Core-28 pipeline recovered **105 of 3,162 mapped key presentations (3.3%)** with three calibration taps per slot. The baseline recovered 28 (0.9%). The combined detector and ownership model produced 318 unmatched keys, 103 fewer than baseline and 61 more than tap detection alone.

| Six held-out participants, two mounts | Baseline `3fe183d6` | Tap detection | Finger ownership | Integrated |
| --- | ---: | ---: | ---: | ---: |
| Exact keys, 1 tap per slot | 30 | 69 | 43 | 100 |
| Exact keys, 3 taps per slot | 28 | 72 | 39 | 105 |
| Exact keys, 5 taps per slot | 30 | 90 | 41 | 123 |
| Exactly one same-hand commit within 15 ms | 62 | 168 | 62 | 168 |
| Exactly one same-hand commit within 50 ms | 91 | 415 | 91 | 415 |
| Unmatched keys during quiet, 3 taps | 4 | 0 | 0 | 0 |
| Unmatched keys during ordinary movement, 3 taps | 100 | 92 | 127 | 123 |
| Unmatched keys within 250 ms of a press, 3 taps | 317 | 165 | 380 | 195 |
| Total unmatched keys, 3 taps | 421 | 257 | 507 | 318 |
| Correct accepted finger on aligned contacts, 3 taps | 1,597 (50.5%) | 1,597 (50.5%) | 2,560 (81.0%) | 2,560 (81.0%) |
| Commits on both hands | 3,006 | 1,522 | 3,006 | 1,522 |
| Contact-to-commit p95 among exact-once detections within 50 ms | 39.9 ms | 40.5 ms | 39.9 ms | 40.5 ms |

The two mounts replayed 1,581 distinct mapped presses. The segmenter used its fixed three-tap templates at every shot count. One, three and five taps varied the support for the personal slot head and, where used, the ridge ownership model. The replay used the original early calibration block, disjoint threshold block, validation-selected settings and packed CNN encoder. The integrated detector committed exactly once within 50 ms on 13.1% of mapped presses. The 81.0% ownership result measures the accepted finger at a known contact. Production calibration rejected all 24 held-out hand and mount pairs at each shot count, so these key counts measure the partial diagnostic fits on modeled wearable signals.

The optical archive rebuilt to the frozen library hash. Comparing the physical symbols and annotated fingers against the staggered layout gave zero changes to training labels across all 60 participant and mount files. The new lookup assigned 536 presentations to specific reserved punctuation positions. Each retained its negative output label. A second check compared the actual regenerated examples with the frozen NPZs. All 73,072 annotated rows matched on time, hand, finger, slot label, physical-key label, validity, intent gate and signed sensor counts. Of those rows, 36,682 mapped to enabled slots. The original private volume and encoder supplied the comparison. The Rust ownership replay matched the array scorer on all 23,088 valid integrated test decisions across the three shot counts. The scoring script also reproduced the published detector and ownership comparisons. Aggregate counts and input hashes (`training/evidence/recorded-session/integration.json`, private run artifact) · [Reproduction commands](../../training/README.md#score-tap-detection-and-ownership-together)

The integrated x86_64 build passed all 41 Bazel test targets in optimized mode and built both Zephyr controller images. The controller, calibration HTTP and CLI tests that need Linux terminal, signal or filesystem behavior ran on Debian's 6.1 kernel inside the same Modal Raft box. All 77 CLI cases passed.

## Historical baseline experiment on recorded sessions

The six held-out people typed sentences on a physical keyboard while an optical system tracked their hands at 240 Hz. Each record supplies the motion of both hands, including pauses, overlapping reaches and corrections. The replay virtually mounts twelve Rev-A boards and passes their signals through the sensor chain, firmware WASM and IKS3 recorder. The historical 977/1,245 ownership result used selected, complete cycles and an optically inferred contact endpoint. This experiment takes every mapped keypress in the scoring interval, uses its recorded keypress timestamp, and adds a modeled impact. The two ownership rates have different denominators and endpoints. [Recorded-session replay](digital-twin.md#recorded-session-replay)

### Cohort, calibration and scoring

The study keeps the six previously held-out people as the test set and divides the other 24 into 20 training and four validation participants. Each person's reference replay uses wood and the Rev-A IMU. A second replay changes the in-plane mounting offsets and cycles through the surface and IMU profiles. Both conditions keep the same human motion and split point. Pooled counts therefore include two virtual observations of each physical press. Surface and IMU subgroups can differ in their mix of participants.

Each condition fits personal prototypes to the first 40% of the recording. The next 10% sets the intent threshold. Scoring starts 100 ms after the midpoint. The 1/3/5-tap comparisons use nested prefixes of usable early taps. A missing slot remains in the scoring denominator. The learned model sees five finger-relative and dorsal windows per hand for ownership and one selected finger's window for slot ranking. The energy-rule encoder uses only the selected window at inference. Neither model receives the source text, timestamp, labelled finger or key as input.

The native fitter attempts all three shot counts with the original firmware frames. Its admission result is separate from the diagnostic slot comparison. The diagnostic fit accepts the annotated finger for prototype construction, keeps slots with enough early examples, and pools nonmatching presses into a negative class for each observed hand and digit. A digit needs at least two supported classes. The threshold uses the midpoint of peak quiet and minimum tap energy even when these ranges overlap. Missing quiet or tap evidence disables emissions for that hand. Every baseline method applies the acquisition, intent, 1.5 energy-ratio and 1.25 slot-distance rules. The strict fitter also requires all 17 physical positions per hand, including the reserved positions.

The contact-aligned decision uses 16 firmware aggregates ending at or just before press plus 12 ms on the host clock. The continuous result uses the native Rust segmenter's commit frames, then matches one emitted key on the same hand within 15 ms of that endpoint. Wrong emitted keys count as errors and unmatched emissions count as extras. The validation selection criterion is the higher number of exact three-shot continuous outputs among the two learned variants, with fewer extra emissions breaking a tie.

A mapped key has the same physical symbol, annotated hand and digit as a Core-28 slot. Other annotated presses remain negatives. The evidence also counts all annotated physical Core-28 symbols, including noncanonical fingerings. Ownership is scored against the actual annotated digit before rejection. Same-finger errors count an emitted wrong key on the target digit. Negative exposure counts valid hand-windows more than 250 ms from any press. The quiet proxy requires a wrist and five fingertips below 20 mm/s for at least 100 ms. The remaining negative exposure is ordinary movement during recorded pauses. The corpus does not cover unprompted daily activity.

### Held-out results

**Strict production calibration admitted 0 of 24 held-out hand-condition pairs at every shot count.** At three shots, 22 attempts first failed acting-finger ownership and two lacked position examples. Across the 12 participant-condition recordings, zero to 18 of 28 enabled slots had three usable early taps. None supplied a prompted example for each reserved position. The comparisons below use the diagnostic fit described above.

Four validation participants supplied 2,606 mapped presses. At three shots the energy-rule CNN recovered six continuously, compared with three for learned ownership. This selected the energy-rule CNN before test scoring. The six held-out people supplied 1,581 distinct mapped physical presses, replayed twice for 3,162 observations. Each percentage below uses all 3,162, including the 180 BMI270 observations with invalid windows.

| Head | Taps per slot | Correct finger | Aligned exact | Continuous exact | Continuous abstain | Same-finger errors | Extra keys |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Energy + seven features | 1 | 71.6% | 5.7% | 8 (0.3%) | 99.2% | 17 | 293 |
| Energy + seven features | 3 | 71.6% | 5.8% | 8 (0.3%) | 98.8% | 29 | 289 |
| Energy + seven features | 5 | 71.6% | 6.0% | 10 (0.3%) | 99.2% | 15 | 272 |
| Energy + CNN | 1 | 71.6% | 10.3% | 30 (0.9%) | 98.9% | 6 | 476 |
| Energy + CNN | 3 | 71.6% | 11.6% | 28 (0.9%) | 98.9% | 5 | 421 |
| Energy + CNN | 5 | 71.6% | 12.8% | 30 (0.9%) | 98.8% | 8 | 348 |
| Learned finger + CNN | 1 | 68.5% | 9.9% | 26 (0.8%) | 98.8% | 6 | 812 |
| Learned finger + CNN | 3 | 68.5% | 11.2% | 24 (0.8%) | 99.0% | 5 | 719 |
| Learned finger + CNN | 5 | 68.5% | 12.4% | 27 (0.9%) | 98.9% | 8 | 605 |

On valid mapped windows, the energy rule credited the recorded finger on 2,264/2,982 (75.9%) and the learned head on 2,165/2,982 (72.6%). When all annotated fingerings count, including negative keys, these counts were 4,927/6,174 (79.8%) and 4,077/6,174 (66.0%). On the common Rev-A wood mount alone, energy ownership was 1,226/1,581 (77.5%). Each of the 6,762 later annotated presses had a known hand and digit. Of those, 5,726 named a physical Core-28 key, including noncanonical fingerings. On that broader denominator the three-shot baseline, energy-rule CNN and learned-finger CNN recovered 8 (0.14%), 28 (0.49%) and 24 (0.42%) physical keys respectively.

Only 15 of 24 hands had enough quiet and tap evidence to set a diagnostic intent threshold. With a known contact endpoint, 1,501 mapped presses crossed that threshold and 871 also passed the energy ratio. Continuous segmentation yielded 3,006 commits across the test intervals. Only 88 of 3,162 mapped presses (2.8%) had any same-hand commit within the matching interval, even before slot choice or rejection. At three shots, the selected CNN recovered 368 keys at the known endpoint and 28 in the stream. Nineteen continuous recoveries came from middle-finger presses and nine from index-finger presses. Three of the six people accounted for all 28.

| Three-shot stream errors | Seven features | Energy + CNN | Learned finger + CNN |
| --- | ---: | ---: | ---: |
| Unmatched emitted keys | 289 | 421 | 719 |
| Of those, in 122.5 quiet hand-seconds | 4 | 4 | 6 |
| Of those, in 612.4 ordinary-motion hand-seconds | 65 | 100 | 154 |
| Of those, within 250 ms of a recorded press | 220 | 317 | 559 |
| Keys emitted on 3,600 matched negative targets | 58 | 84 | 86 |
| Wrong key on the correct finger | 29 | 5 | 5 |

The baseline's most common same-finger substitution was K for I (eight). The energy-rule CNN substituted R for T three times and K for I twice. Noncanonical and out-of-layout contacts can match an emission and are counted separately from unmatched keys. The full counts include every shot count, participant, finger, IMU profile, surface and mounting condition. Aggregate results (`training/evidence/recorded-session/results.json`, private run artifact)

### Tap detection on the frozen recordings

The comparison used the same recordings, split, energy-rule ownership, three-shot CNN head and key matching as the published run. In each replay, the first three usable early taps per supported slot supplied a personal tap shape. Four validation participants selected the detector from 150 settings. A candidate had to recover at least six exact keys and produce at most 201 unmatched keys, the validation baseline. Among those candidates the highest exact-one F1 within 15 ms won. F1 uses every annotated contact and every commit.

| Validation detector | Mapped presses with exactly one commit in 15 ms, of 2,606 | Exact keys | Unmatched keys |
| --- | ---: | ---: | ---: |
| Original segmenter | 11 | 6 | 201 |
| Energy hysteresis | 75 | 56 | 377 |
| First-difference transient | 340 | 66 | 434 |
| Third-difference transient | 459 | 110 | 725 |
| Personal shape, 0.80 threshold | 537 | 145 | 317 |
| Personal shape, selected 0.90 threshold | 297 | 115 | 181 |

The table gives the highest-F1 setting in each family and the selected setting. The new detector compares four successive 20 ms means of the finger-minus-dorsal axes. It subtracts the initial accelerometer mean and compares the resulting trajectory with each personal template. The first non-rising sample confirms a similarity peak of at least 0.90. Commits must be at least 60 ms apart on the same hand.

| Six test participants, two mounts | Original | Personal shape |
| --- | ---: | ---: |
| Mapped presses scored | 3,162 | 3,162 |
| Exactly one same-hand commit within 15 ms of contact | 62 (2.0%) | 168 (5.3%) |
| Exactly one same-hand commit within 50 ms of contact | 91 (2.9%) | 415 (13.1%) |
| Any same-hand commit in the published interval | 88 | 339 |
| End-to-end exact keys, energy ownership and three-shot CNN | 28 (0.9%) | 72 (2.3%) |
| Unmatched key emissions during quiet | 4 | 0 |
| Unmatched key emissions during ordinary motion | 100 | 92 |
| Unmatched key emissions within 250 ms of a press | 317 | 165 |
| Total unmatched key emissions | 421 | 257 |
| Total commits, both hands | 3,006 | 1,522 |
| Contact-to-commit p95 among exact-once detections within 50 ms | 39.9 ms | 40.5 ms |

For exact-one timing, a commit belongs to the most recent annotated contact on its hand. A mapped press earns credit if exactly one commit arrives between contact and the deadline. The published interval extends from 3 ms before contact to 27 ms after it. The two mounts repeat 1,581 distinct mapped presses. The new detector missed the 50 ms criterion on 2,747 of the 3,162 presentations. Latency p95 describes the detected subset. These are replay measurements with modeled wearable signals. Detector comparison and hashes (`training/evidence/recorded-session/tap-detection.json`, private run artifact)

### Three-shot continuous decoding by finger, IMU and surface with the original segmenter

| Group | Mapped keys | Valid windows | Exact, seven features | Exact, energy + CNN | Exact, learned finger + CNN |
| --- | ---: | ---: | ---: | ---: | ---: |
| all | 3,162 | 2,982 | 0.3% | 0.9% | 0.8% |
| thumb | 104 | 104 | 0.0% | 0.0% | 0.0% |
| index | 1,648 | 1,468 | 0.0% | 0.5% | 0.5% |
| middle | 830 | 830 | 1.0% | 2.3% | 1.8% |
| ring | 398 | 398 | 0.0% | 0.0% | 0.0% |
| pinky | 182 | 182 | 0.0% | 0.0% | 0.0% |
| BMI270 | 180 | 0 | 0.0% | 0.0% | 0.0% |
| LSM6DS3TR-C | 2,064 | 2,064 | 0.2% | 1.0% | 0.9% |
| LSM6DSV16X | 468 | 468 | 0.2% | 0.4% | 0.2% |
| LSM6DSV80X | 450 | 450 | 0.4% | 1.3% | 1.1% |
| glass | 302 | 302 | 0.0% | 0.0% | 0.0% |
| laminate | 227 | 227 | 0.9% | 2.6% | 2.2% |
| lap | 483 | 483 | 0.0% | 0.0% | 0.0% |
| metal | 180 | 0 | 0.0% | 0.0% | 0.0% |
| wood | 1,970 | 1,970 | 0.3% | 1.1% | 1.0% |

The one held-out metal session used BMI270. All 180 mapped windows in that condition failed acquisition quality. The BMI270 and metal rows describe those same exposures.

### Packed batch-one inference

| Head | Shared parameters | Export bytes | p50 (ms) | p95 (ms) | p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Energy + seven features | 0 | 0 | 0.082 | 0.105 | 0.155 |
| Energy + CNN | 6,256 | 6,644 | 0.167 | 0.193 | 0.255 |
| Learned finger + CNN | 6,661 | 7,076 | 0.296 | 0.322 | 0.358 |

The 20 training participants supplied 42,583 valid annotated press windows. Training used 1,200 three-shot episodes for the encoder, then 1,200 updates for the 405-parameter acting-finger readout on frozen quantized embeddings. The exported weights and biases use int8 and int32 respectively. The export sizes exclude personal prototypes and variances, which come from early calibration. The packed encoder matched the int32 reference on 3,200 candidate windows.

Each latency row covers 2,000 warm calls on one pinned Arm Neoverse-N1 core in an Ashburn SSH Crabbox, cycling through the same 75 held-out hand windows. Each call builds finger-relative features, chooses an owner and scores local prototypes for one hand. The learned owner encodes all five finger views. Acquisition, contact detection, transport and OS delivery are outside this measurement. Training, export, scoring and benchmarking ran in the Crabbox. Modal spend was **USD 0.00**.

| Input or executable | SHA-256 |
| --- | --- |
| Published How We Type v2 motion ZIP | `fd512974de6852ccedb2c18b25601936283fe307e5d4c7041a9fee9430633881` |
| Continuous session library manifest | `f7e75c509e065406048c85c3a7b2497af08a30a624b8a6e2c00679fdc3b2e152` |
| Recorded-session replay | `05908cc1c00300fae2f3e58ab5cf5a6dac99a2d85c15e05adb38009403f85902` |
| Sensor model | `93586502b42a2bd972010a9d5f534ee329ca89714101b9ba532d20643a15b469` |
| Compiled firmware WASM | `447d25607750d4f9ca13820ed620b09d2f3c1fe6f1e250d5be7c46c648ce3e25` |

The source manifest includes the split IDs, profile files, native recorder and native segmenter digests. The aggregate report includes the two model checksums. Both model files stay in the private dataset cache with the recordings. Source hashes and runtime (`training/evidence/recorded-session/sources.json`, private run artifact) · [Reproduction commands](../../training/README.md#train-on-recorded-sessions)

### Physical limits

The recordings contain optical markers on people typing on a Swedish/Finnish keyboard. Finger roll, board height, contact load, surface response, electronic noise and mounting tolerance enter through the simulator. The impact amplitude depends in part on the annotated striking digit. There are no measured key-release times, passive-surface IMU recordings or physical Rev-A captures. The later time block comes from the same recording as calibration. Neither virtual remounts nor the latency benchmark measure another day's physical fit, wearable accuracy or contact-to-OS delay. Feit, Weir and Oulasvirta's source is licensed CC BY-NC 4.0. Derived recordings and weights stay in private research storage. [How We Type, CHI 2016](https://doi.org/10.1145/2858036.2858233) · [Dataset](https://doi.org/10.5281/zenodo.4047775)

## Personal finger ownership on recorded contacts

This historical comparison uses the original 20/4/6 participant split, two mounts per person and the same contact windows, segmenter endpoints and packed CNN as the recorded-session experiment. Each participant and mount supplies its own early calibration taps. The ownership fit uses complete sets of one, three or five valid taps per mapped slot. The CNN head also retains its original negative prototypes. A later contact contributes once per mount, including contacts with missing frames. Counting an invalid or ambiguous contact as an abstention keeps the accuracy denominator fixed.

All three candidates combine the peak six-axis finger-minus-dorsal magnitude with the largest acceleration change in the final six intervals and the RMS angular speed in the final eight frames. Each signal compares the five fingers on the same hand. The transient candidate estimates a gain per digit from its early taps. The template and ridge candidates also use signed whole-hand motion in four successive time bins. Templates compare the query with the nearest calibrated slot of each digit. Ridge regression learns five corrections to the physical scores from the early slot means.

Each candidate abstains when its top two scores are too close. The development search kept the setting with the most correct three-shot decisions under the original energy rule's wrong-finger count, breaking ties by fewer wrong decisions. The 20 training participants narrowed 288 settings to 12. The four validation participants chose among the finalists before the six test participants were scored.


Validation results at three taps per slot are below. The blend that led each family weighted peak magnitude, impact and angular speed 0.50, 0.25 and 0.25. The selected ridge fit uses regularization 0.03 and abstains when its top two scores differ by less than 0.10. A window with no relative signal also abstains. All 12 finalists (`training/evidence/recorded-session/ownership-selection.json`, private run artifact)

| Validation method | Correct / 2,606 | Wrong finger | Abstained |
| --- | ---: | ---: | ---: |
| Peak energy, 1.5 ratio | 1,381 | 209 | 1,016 |
| Calibrated transient gains | 1,267 | 205 | 1,134 |
| Nearest slot template | 1,766 | 154 | 686 |
| Personal ridge | 1,903 | 176 | 527 |

The ridge fit solves one system with at most 17 rows per hand. Its input has 120 values (four bins of five fingers, two triads, three axes). Each slot contributes one mean input and a target equal to the labelled finger's one-hot vector minus its mean physical scores. Centering the slot means removes common posture. A live decision adds five dot products and biases to the physical scores. The fitted 605 float64 values occupy 4,840 bytes per hand before serialization. The live path allocates no memory per decision.

### Held-out ownership and exact keys

At three shots, correct accepted ownership rose from 1,597/3,162 (50.5%) to 2,560/3,162 (81.0%). Middle fingers gained the most correct decisions (367), and all 104 thumb observations were correct. Before the ambiguity gate, the raw winner matched on 2,264 versus 2,723 contacts, or 75.9% versus 91.3% of the 2,982 valid windows. The 180 invalid contacts all came from the index finger in one BMI270 recording. All six people had more correct accepted decisions. Two had more wrong decisions. Across all 6,762 annotated later contacts, including off-layout and noncanonical fingerings, the three-shot accepted counts were 3,538 versus 5,052 correct and 342 versus 319 wrong.

| Acting finger | Contacts | Correct, energy → ridge | Wrong, energy → ridge | Abstained, energy → ridge |
| --- | ---: | ---: | ---: | ---: |
| Thumb | 104 | 45.2% → 100.0% | 4.8% → 0.0% | 50.0% → 0.0% |
| Index | 1,648 | 53.2% → 74.2% | 4.2% → 4.5% | 42.5% → 21.4% |
| Middle | 830 | 39.2% → 83.4% | 10.1% → 4.7% | 50.7% → 11.9% |
| Ring | 398 | 49.2% → 93.7% | 9.5% → 2.0% | 41.2% → 4.3% |
| Pinky | 182 | 83.5% → 92.9% | 1.1% → 0.0% | 15.4% → 7.1% |
| **All** | **3,162** | **50.5% → 81.0%** | **6.3% → 3.8%** | **43.2% → 15.2%** |

Each cell below gives the energy-rule count followed by the ridge count. Rows are labelled fingers and columns are decisions. Abstentions include invalid windows and close scores.

| Acting finger | Thumb | Index | Middle | Ring | Pinky | Abstain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Thumb | 47 / 104 | 0 / 0 | 0 / 0 | 0 / 0 | 5 / 0 | 52 / 0 |
| Index | 19 / 22 | 877 / 1222 | 14 / 28 | 14 / 10 | 23 / 14 | 701 / 352 |
| Middle | 3 / 4 | 53 / 18 | 325 / 692 | 6 / 10 | 22 / 7 | 421 / 99 |
| Ring | 4 / 2 | 13 / 0 | 0 / 2 | 196 / 373 | 21 / 4 | 164 / 17 |
| Pinky | 2 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 152 / 169 | 28 / 13 |

The broader ownership test includes every annotated contact, even when the key, hand and finger do not map to an enabled slot. Each of the 6,762 observations has a known acting digit. The counts again show energy / ridge, followed by rates over that entire row.

| Acting finger | Thumb | Index | Middle | Ring | Pinky | Abstain | Correct % | Wrong % | Abstain % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Thumb | 143 / 252 | 21 / 1 | 0 / 1 | 0 / 1 | 6 / 2 | 204 / 117 | 38.2 / 67.4 | 7.2 / 1.3 | 54.5 / 31.3 |
| Index | 27 / 35 | 1,618 / 1,996 | 16 / 46 | 16 / 15 | 23 / 15 | 1,032 / 625 | 59.2 / 73.1 | 3.0 / 4.1 | 37.8 / 22.9 |
| Middle | 7 / 10 | 78 / 43 | 754 / 1,428 | 10 / 17 | 50 / 19 | 947 / 329 | 40.8 / 77.4 | 7.9 / 4.8 | 51.3 / 17.8 |
| Ring | 10 / 7 | 23 / 4 | 3 / 66 | 483 / 752 | 27 / 7 | 476 / 186 | 47.3 / 73.6 | 6.2 / 8.2 | 46.6 / 18.2 |
| Pinky | 8 / 6 | 17 / 9 | 0 / 12 | 0 / 3 | 540 / 624 | 223 / 134 | 68.5 / 79.2 | 3.2 / 3.8 | 28.3 / 17.0 |
| **All** | 195 / 310 | 1,757 / 2,053 | 773 / 1,553 | 509 / 788 | 646 / 667 | 2,882 / 1,391 | **52.3 / 74.7** | **5.1 / 4.7** | **42.6 / 20.6** |

The same CNN and frozen segmenter isolate how ownership changes the final key decision. Each row covers 3,162 mapped presses. Counts show energy → ridge. Extras are unmatched emitted keys.

| Taps per slot | Correct finger | Wrong finger | Abstained on ownership | Aligned exact keys | Continuous exact keys | Continuous extras |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1,597 → 2,337 | 199 → 230 | 1,366 → 595 | 327 → 520 | 30 → 43 | 476 → 570 |
| 3 | 1,597 → 2,560 | 199 → 121 | 1,366 → 481 | 368 → 671 | 28 → 39 | 421 → 507 |
| 5 | 1,597 → 2,617 | 199 → 112 | 1,366 → 433 | 406 → 740 | 30 → 41 | 348 → 499 |

The one-shot fit made 31 more wrong-finger decisions. With three shots, continuous exact keys rose by 11 and unmatched emissions rose by 86. The comparison uses the original segmenter, which placed a commit near only 88 mapped contacts. Production requires evidence for all 17 positions on each hand, including reserved positions absent from these recordings. The CNN results use partial diagnostic fits. The simulated impact also depends on the annotated striking digit. Physical performance requires wearable recordings.

The four ephemeral CPU apps cost USD 0.00145952. The Rust scorer matched the array reference on all 16,161 valid later validation decisions and all 27,540 valid later test decisions across the three shot counts. The aggregate report contains raw and thresholded confusion matrices for both the mapped subset and all annotated contacts. Held-out results (`training/evidence/recorded-session/ownership-results.json`, private run artifact) · [Reproduction commands](../../training/README.md#compare-finger-ownership-on-recorded-contacts)

## Twin v1 vs v2

On twin v2, the native five-shot hand fitter accepted 27 of 40 held-out hands. The full production study admitted **0 of 20 participants**. On continuous randomized remount replay, the three-shot CNN recovered 240 of 2,572 physical key contacts (9.3%) and emitted 1,446 unmatched keys. When given the contact endpoint and correct finger, it ranked 1,654 of 1,728 eligible contacts correctly (95.7%). Slot ranking alone substantially overstates typing performance.

| Measure | Twin v1 | Twin v2 |
| --- | ---: | ---: |
| Development / held-out users | 10 / 10 | 40 / 20 |
| Surfaces / IMU profiles | 5 / 2 | 5 / 4 |
| Changed mounts per held-out user | 1 | 2 |
| Native five-shot hands fitted | 0/20 | 27/40 |
| Participants completing full production fit | No cohort measurement | 0/20 |
| Physical key contacts, first randomized remount | 1,120 | 2,572 |
| Continuous exact, baseline / CNN | 5.2% / 14.2% | 3.5% / 9.3% |
| Continuous abstain, baseline / CNN | 88.6% / 83.3% | 95.6% / 90.3% |
| Same-finger wrong keys, baseline / CNN | 44 / 4 | 21 / 3 |
| Extra keys per 100 contacts, baseline / CNN | 22.1 / 34.5 | 16.6 / 56.2 |
| Correct aligned slot rank, baseline / CNN | 41.6% / 95.6% | 38.7% / 95.7% |

All decoder comparisons in this table use three taps per slot. The cohorts, IMU profiles, mounts, query timing and physical key sequences changed between runs. These differences limit attribution of the change in accuracy to the revised thumb model. The controlled seed-42 experiment isolates the thumb motion and geometry changes. [Digital twin study](digital-twin.md#why-index-taps-looked-like-thumb-taps)

### Cohort and calibration gates

V2 generated 280 retained diagnostic sessions plus 20 production studies. Each of the 20 surface/profile pairs had two development users and one held-out user. The development set had 80 unique mounts and the held-out set had 60, with no shared participant or mount IDs between sets. Each held-out user fitted a personal head on the original mount, tested on fresh original-mount performances and then wore two new mounts. The shared encoder used the same architecture, optimizer, seed and 1,200 updates as v1. Only 30 development users supplied admissible examples. All ten BMI270 users had zero. Cohort audit (`training/evidence/v2/cohort-audit.json`, private run artifact)

| Native gate | Passed | Missing fresh sample | Finger ownership | Other first rejection |
| --- | ---: | ---: | ---: | --- |
| Five-shot hand fit on benchmark captures | 27/40 hands | 3 hands, all Rev-A | 0 | 10 BMI270 hands, acquisition fault |
| Full joint production fit on study captures | 0/20 participants | 5 Rev-A participants | 0 observed | 15 participants, unsupported acquisition manifest |

Of ten Rev-A hands, seven passed the five-shot hand fit. All 20 LSM6DSV16X and LSM6DSV80X hands passed. All 30 non-BMI270 hands passed all 34 held-out contact ownership checks each. BMI270 passed 0/340 checks. Its windows failed acquisition quality before ownership could be tested. At the configured 555 µs bus read time, six 400 Hz sensors would require 1.33 seconds of bus time per second before jitter. Both diagnostic methods kept the BMI270 targets in the denominator and abstained throughout.

The full study fits both hands in a single capture. Its five Rev-A studies first reported `MissingSensor` at records 6,471 (left), 3,018 (right), 2,002 (right), 18,139 (left) and 2,918 (right), in participant order. These have the same failure signature as record 327 in the seed-42 study. The three alternative profiles use a simulator-specific manifest schema that the production clock fitter rejects. As a result, 10 hands belonged to missing-sample-blocked sessions and 30 belonged to schema-blocked sessions. No hands received a production artifact. The study stops at the first failed gate, so subsequent failures and production decoding accuracy are unknown. In the separate five-shot hand fit, acquisition quality was the only fault observed by the diagnostic checks on the 13 rejected hands. Native reports and diagnostic faults by participant (`training/evidence/v2/calibration.json`, private run artifact)

### V2 continuous replay

Each cell lists the seven-feature baseline first and the int8 CNN second. Exact and abstain use all physical key contacts. Each balanced block contained 1,120 contacts. On the two randomized remounts the recorder logged 2,572 and 2,556 contacts. V2 can substitute a letter and insert a correction and Backspace, so the number of physical presses can exceed the number of requested characters. Unmatched outputs count as extras, including outputs outside the three-frame match tolerance during a reach or recovery.

| Session | Taps per slot | Exact | Abstain | Wrong, same finger | Extra keys | Motion extras | Idle extras |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original balanced | 1 | 7.3% / 11.1% | 91.7% / 88.9% | 11 / 0 | 429 / 1301 | 0 / 3 | 0 / 1 |
| Original balanced | 3 | 6.1% / 11.1% | 92.9% / 88.9% | 12 / 0 | 356 / 1296 | 0 / 3 | 0 / 1 |
| Original balanced | 5 | 5.2% / 10.7% | 93.5% / 89.3% | 15 / 0 | 265 / 1209 | 0 / 3 | 0 / 1 |
| First remount, balanced | 1 | 7.5% / 11.7% | 91.2% / 88.3% | 14 / 0 | 467 / 1267 | 0 / 2 | 0 / 2 |
| First remount, balanced | 3 | 5.1% / 11.7% | 94.0% / 88.3% | 10 / 0 | 368 / 1256 | 1 / 2 | 0 / 2 |
| First remount, balanced | 5 | 3.8% / 11.0% | 95.3% / 89.0% | 10 / 0 | 266 / 1176 | 1 / 2 | 1 / 2 |
| First remount, random | 1 | 5.3% / 9.4% | 93.6% / 90.2% | 26 / 4 | 482 / 1424 | 5 / 34 | 0 / 1 |
| First remount, random | 3 | 3.5% / 9.3% | 95.6% / 90.3% | 21 / 3 | 428 / 1446 | 12 / 33 | 0 / 1 |
| First remount, random | 5 | 2.8% / 8.7% | 96.4% / 90.9% | 21 / 3 | 321 / 1366 | 10 / 31 | 1 / 1 |
| Second remount, random | 1 | 3.4% / 8.5% | 95.6% / 91.2% | 26 / 5 | 466 / 1383 | 5 / 29 | 0 / 1 |
| Second remount, random | 3 | 3.4% / 8.5% | 95.9% / 91.2% | 17 / 4 | 389 / 1396 | 4 / 29 | 1 / 0 |
| Second remount, random | 5 | 3.0% / 8.0% | 96.4% / 91.8% | 15 / 3 | 275 / 1298 | 5 / 27 | 0 / 1 |

On the first randomized remount, ordinary motion covered 104.00 hand-seconds and idle covered 693.00 hand-seconds across 40 hands. Eleven hands had unusable three-shot fitting evidence and stayed silent. Restricting to the Rev-A profile, the CNN recovered 78 of 638 key contacts (12.2%). Across profiles, neither method recovered a pinky key on this block.

| First randomized remount, three shots | Contacts | Exact | Abstain | Wrong, same finger | Motion extras | Idle extras |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| thumb | 326 | 65 / 128 | 259 / 191 | 0 / 0 | 9 / 10 | 0 / 1 |
| index | 1030 | 9 / 29 | 1012 / 1001 | 9 / 0 | 1 / 13 | 0 / 0 |
| middle | 437 | 10 / 51 | 422 / 384 | 5 / 2 | 2 / 5 | 0 / 0 |
| ring | 445 | 6 / 32 | 432 / 412 | 7 / 1 | 0 / 0 | 0 / 0 |
| pinky | 334 | 0 / 0 | 334 / 334 | 0 / 0 | 0 / 5 | 0 / 0 |
| wood | 528 | 13 / 53 | 505 / 472 | 9 / 1 | 2 / 8 | 0 / 0 |
| laminate | 530 | 37 / 60 | 487 / 469 | 6 / 0 | 3 / 5 | 0 / 0 |
| glass | 508 | 7 / 44 | 501 / 462 | 0 / 1 | 7 / 12 | 0 / 0 |
| metal | 502 | 17 / 41 | 480 / 459 | 4 / 0 | 0 / 5 | 0 / 1 |
| lap | 504 | 16 / 42 | 486 / 460 | 2 / 1 | 0 / 3 | 0 / 0 |
| BMI270 | 626 | 0 / 0 | 626 / 626 | 0 / 0 | 0 / 0 | 0 / 0 |
| LSM6DS3TR-C | 638 | 36 / 78 | 594 / 558 | 8 / 2 | 9 / 13 | 0 / 1 |
| LSM6DSV16X | 642 | 27 / 75 | 609 / 564 | 6 / 1 | 0 / 9 | 0 / 0 |
| LSM6DSV80X | 666 | 27 / 87 | 630 / 574 | 7 / 0 | 3 / 11 | 0 / 0 |

Finger rows group targets by prompted finger and unmatched outputs by the finger that emitted the key. Each surface/profile cell contains a single held-out participant. Sparse confusion matrices, counts by participant, and all subgroup and ablation results are available for all four evaluation blocks. V2 replay evidence (`training/evidence/v2/results.json`, private run artifact)

### V2 export and latency

The 6,256-parameter CNN exported to a 6,644-byte AKB1 file with SHA-256 `5b862d1f75f4f28c83c106a359b2c4aa309fb89835fc61e1485519b27c0da641`. A single-threaded scorer ran pinned to one Neoverse-N1 core in the Paris Crabbox. Both v2 paths scored the same windows of Rev-A user 41 and included ownership selection, input formation and prototype scoring. V2 weights (`training/evidence/v2/encoder.bin`, private run artifact)

| Implementation | One-window p50 | One-window p95 | One-window p99 | Four-window p95 |
| --- | ---: | ---: | ---: | ---: |
| V1 NumPy int32 reference | 0.403 ms | 0.430 ms | 0.446 ms | 1.660 ms |
| V2 NumPy int32 reference | 0.405 ms | 0.430 ms | 0.444 ms | 1.666 ms |
| V2 packed NumPy reference | 0.140 ms | 0.163 ms | 0.174 ms | 0.603 ms |

The packed reference stores the quantized layer weights as contiguous float64 matrices and computes just the activations the final embedding uses. Float64 represents the integer dot products and biases exactly at these dimensions. All 13,216 embeddings from both hand streams matched the int32 reference exactly. The packed implementation met the 0.25 ms warm p95 target. Its first inference took 0.425 ms after a 0.503 ms weight load. This measures scoring from decoded samples and excludes acquisition, segmentation delay, transport and OS delivery. Int32 benchmark (`training/evidence/v2/latency.json`, private run artifact) · Packed benchmark and parity count (`training/evidence/v2/latency-packed.json`, private run artifact)

Modal reported **USD 0.00012288** for v2 CPU training, compared with USD 0.00123869 for v1. The v2 app stopped with zero tasks. Both runs used synthetic data throughout. Physical calibration, typing accuracy and on-device latency remain unmeasured. Modal billing (`training/evidence/v2/modal-billing.json`, private run artifact) · Frozen v2 twin (`training/evidence/v2/twin-source.tar.gz`, private run artifact) · Source hashes (`training/evidence/v2/twin-sha256.json`, private run artifact)

## Twin v1 results

The shared CNN learned to distinguish simulated slots within a finger. On randomized remount queries, its three-shot head ranked the correct key first on 747 of 781 valid, contact-aligned windows with correct finger ownership (95.6%). The seven-feature head did so on 325 (41.6%). The native five-shot hand fitter rejected all 20 held-out hands. Every hand had a calibration example dominated by the wrong sensor. The v1 cohort archive records the native hand fits. It has no full production study report for each participant.

Continuous diagnostic replay recovered 159 of 1,120 intended keys with the CNN (14.2%) and 58 with the baseline (5.2%). The CNN emitted 386 extra keys versus 248 for the baseline. The experiment supports training a representation on this twin. It provides no evidence of real-world key separability or usable typing.

### Data and fit

The frozen twin generated 90 retained sessions for 20 synthetic users. Users 00 through 09 trained the shared encoder. Users 10 through 19 supplied only personal calibration and evaluation evidence. Each group included two users per surface and five per IMU profile. The profiles were the bundled LSM6DS3TR-C and a synthetic sensitivity study doubling only its two noise densities. Subject seeds set anatomy and device variation. Hand-size multipliers came from a uniform draw over 0.82 to 1.23. Mount IDs were unique per user and wear. Performance seeds differed across blocks. A user's surface and profile stayed fixed across mounts.

Each user's original mount supplied five labeled taps per slot, an independent threshold session, and a separate balanced test session. Changed mounts supplied randomized text with four taps per enabled key and ten each of quiet and ordinary-motion prompts. Each test user's changed mount also supplied a balanced 34-slot test session with two taps per slot, including the six reserved slots. Calibration used only the original mount. The twin CLI's text argument cannot name the six reserved slots, so its built-in benchmark schedule supplied those trials. The balanced schedule repeats its order across users. Reported remount results include fresh performances as well as new mounts. Surface and profile comparisons describe these users and cannot isolate hardware or material effects.

The reader verifies IKS3 record checksums, frame checksums, the manifest digest and controller/boot/hand identity. It applies each signed manifest axis rotation once and checks advancing device and sensor times. A valid window contains 16 consecutive frames for the same hand with valid sensors, clean flags and at most 5 ms inter-sensor skew. The decoder selects the strongest finger by peak squared relative energy. Both methods receive that finger's same causal window. The CNN sees six finger-minus-dorsal channels and six dorsal channels, in board-axis raw counts. Hand and finger route the head. They do not enter the encoder. The read path supports the simulated clean wire format used here. Acquisition-quality faults in the generated frames remain visible.

The fitter joins labels at the twin diagnostic's endpoint, the last receipt at or before contact + 12 ms, using its simulated host clock origin. Quiet and motion endpoints use gesture end minus 10 ms. This gives calibration privileged contact timing. At continuous test time the scorer classifies rolling windows, delays commit three frames, retains the latest active candidate, and rearms after four consecutive no-intent windows. Only then does it match the nearest unused same-hand decision within three frames of each labeled endpoint. Unmatched targets abstain and unmatched key outputs count as extras. This uses the twin's clock convention and excludes the physical clock qualification and OS output path.

The CNN has 6,256 learned parameters. Four left-padded ReLU convolutions project the 16 frames to a shared final-step embedding of width 16. Training used 1,200 seeded CPU Adam updates at 0.001. Each episode drew one development user and one hand/finger group, three original-mount support windows per eligible slot and two query draws per slot from separate development sessions. Cross-entropy used negative squared distance to the support means. Query draws allow replacement. Input scales used development-only 99.9th-percentile magnitudes by modality. Post-training quantization used development activations and symmetric per-layer weights. Evaluation used the exported integer encoder throughout. No hyperparameter selection or quantization used the ten evaluation users.

Both personal heads use per-slot means, pooled per-hand within-slot diagonal variances with a 0.0025 floor, and identical query-time ownership, energy, margin and reserved-key rules. The baseline uses the unit peak vector and its normalized temporal index. Calibration subsets are the first 1, 3 or 5 taps for every slot. One shot is below the production minimum and yields floor-only variance.

### Strict calibration and diagnostic replay

The native Rust five-shot hand fitter rejected all 20 test hands. The strict fit checks also rejected all 20 at three shots. One hand additionally had an invalid fitting window. No production artifact exists for these users. Production exact-key accuracy and false-activation rates are undefined. Reporting a silent, uninstalled decoder as a zero-false-activation success would disguise that failure. Native fitting evidence (`training/evidence/native-five-shot.json`, private run artifact)

To measure the two representations, the diagnostic fit retains labeled support windows even when the strongest sensor disagrees with the prompted finger. It also calculates the midpoint threshold if fit distributions overlap, although no three-shot test hand triggered that condition. The affected hand with invalid fitting evidence stays silent and its targets remain in the denominator. At inference the diagnostic always selects the strongest observed finger. It never uses the target finger. The aligned ranking metric conditions on correct ownership, valid contact windows, and an available diagnostic head, then scores the nearest slot before confidence rejection.

| Test session | Shots per slot | Baseline exact | CNN exact | Baseline abstain | CNN abstain | Baseline extras | CNN extras |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Balanced, original mount | 1 | 10.4% | 14.5% | 86.1% | 84.1% | 203 | 303 |
| Balanced, original mount | 3 | 8.0% | 14.8% | 87.0% | 83.8% | 190 | 303 |
| Balanced, original mount | 5 | 6.4% | 14.8% | 88.8% | 83.8% | 171 | 303 |
| Balanced, changed mount | 1 | 9.8% | 17.0% | 84.3% | 78.4% | 191 | 303 |
| Balanced, changed mount | 3 | 8.2% | 17.7% | 84.5% | 78.2% | 159 | 309 |
| Balanced, changed mount | 5 | 6.4% | 17.7% | 87.0% | 78.0% | 165 | 308 |
| Randomized, changed mount | 1 | 6.3% | 13.5% | 88.8% | 83.6% | 266 | 377 |
| Randomized, changed mount | 3 | 5.2% | 14.2% | 88.6% | 83.3% | 248 | 386 |
| Randomized, changed mount | 5 | 5.0% | 14.1% | 89.6% | 83.2% | 250 | 386 |

Exact and abstain use all enabled targets, 560 per balanced run and 1,120 per randomized run. On the randomized three-shot replay the baseline made 44 wrong-key predictions within the correct finger (3.9% of targets). The CNN made four (0.4%). On the balanced remount the counts were 19 and two. Of 120 reserved taps there, four elicited a matched key from the baseline and two from the CNN.

| Randomized remount, three shots | Exposure | Baseline extra keys | CNN extra keys |
| --- | ---: | ---: | ---: |
| Idle or quiet, both hand clocks summed | 359.38 hand-seconds | 0 | 1 |
| Ordinary motion on the moving hand | 52.01 hand-seconds | 89 | 89 |
| All contexts, including reaches and recovery | 1,120 intended keys | 248 | 386 |

One ordinary-motion gesture can cause several emissions. Idle includes the other hand's inactivity. Durations use the nominal 200 Hz grid after the first full window. The negative exposure falls short of the research protocol's 60 seconds of ordinary motion **per hand**.

| Randomized remount subgroup, three shots | Enabled targets | Baseline exact count | CNN exact count |
| --- | ---: | ---: | ---: |
| Thumb | 80 | 42 | 42 |
| Index | 480 | 0 | 38 |
| Middle | 200 | 8 | 34 |
| Ring | 200 | 7 | 39 |
| Pinky | 160 | 1 | 6 |
| Wood | 224 | 10 | 22 |
| Laminate | 224 | 12 | 27 |
| Glass | 224 | 13 | 34 |
| Metal | 224 | 13 | 36 |
| Lap | 224 | 10 | 40 |
| Bundled IMU profile | 560 | 31 | 85 |
| Double-noise profile | 560 | 27 | 74 |

The full report contains per-user and per-group counts, confusion cells, aligned ranking results and failure reasons for all 18 method/session/shot combinations. Machine-readable results (`training/evidence/results.json`, private run artifact)

### Export, CPU and cost

The encoder occupies 6,644 bytes including headers and scales. Adding 34 float32 centroids and two variance vectors gives 8,948 bytes before personal thresholds and artifact metadata. The NumPy implementation reads signed int8 weights and activations, uses int32 accumulation and requantizes each hidden layer. An independent scalar-loop calculation agreed on two captured windows. Encoder SHA-256 is `0b540171fd3bc4b153a9f2eb31f7a1b06046c20391b6db7af2a0f699ad4a4446`. Exported weights (`training/encoder.bin`, private run artifact) · [Binary layout and commands](../../training/README.md)

| One pinned ARM Neoverse-N1 core, batch one | p50 | p95 | p99 |
| --- | ---: | ---: | ---: |
| One active hand-window, 2,000 warm calls | 0.403 ms | 0.430 ms | 0.446 ms |
| Four consecutive calls on one hand, 500 sequences | 1.609 ms | 1.660 ms | 1.693 ms |

The benchmark alternates hands and times formation of the relative input, ownership selection, encoding and personal scoring from canonical sensor counts. It excludes wire decoding, admission, transport, and OS delivery. In a fresh interpreter, weight loading took 0.144 ms and the first inference took 0.983 ms, excluding interpreter startup. Scoring the 2,876 active windows from both hands used 1.159 CPU seconds over 30.446 simulated seconds, or 38.1 ms of scoring CPU per second. The NumPy reference missed the 0.25 ms single-window and 1 ms four-window targets on this shared virtual CPU. An earlier measurement of single-window p95 reached 1.60 ms on the same host. No laptop, native Rust implementation or contact-to-OS measurement was available. Latency measurements (`training/evidence/latency.json`, private run artifact)

Modal billed **USD 0.00123869** for the ephemeral CPU training app. It stopped with zero tasks. Generation, replay, numerical checks and benchmarking ran in an external Crabbox. Modal billing record (`training/evidence/modal-billing.json`, private run artifact)

The frozen JS source hashes and twin archive identify the exact simulator used, including the bridge source and IMU profile. The twin's contact mechanics and sensor mounting have no paired human/wearable validation. The generated data cannot establish physical accuracy, safe output or performance on a different twin revision. Twin SHA-256 manifest (`training/evidence/twin-sha256.json`, private run artifact) · Frozen twin source (`training/evidence/twin-source.tar.gz`, private run artifact)
