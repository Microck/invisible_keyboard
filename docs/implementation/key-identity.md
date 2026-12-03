# Key identity with an oracle contact and finger

On the optical-only v3 release, the 200 ms model recovered **1,921 of 3,162 held-out keys at three shots (60.8%; participant-bootstrap 95% interval 47.0% to 68.0%)**. It substituted 459 keys, abstained on 782 mapped contacts and emitted on 1,062 of 3,600 negatives. The experiment supplies the contact time, hand and acting finger. Two mounts replayed the same 1,581 mapped presses from six people. [Integration rescore](../research/integration-rescore.md)

## Historical held-out results

The tables below come from the original annotation-conditioned simulation. Its frozen weights, controls and detailed error breakdown belong to that experiment.

| Personal taps per slot | Exact / 3,162 | Abstained / 3,162 | Same-finger substitutions | Emitted on negative / 3,600 | Exact / eligible target |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1,839 (58.2%) | 821 (26.0%) | 502 | 1,191 (33.1%) | 1,839 / 2,726 (67.5%) |
| 3 | 1,915 (60.6%) | 780 (24.7%) | 467 | 1,073 (29.8%) | 1,915 / 2,647 (72.3%) |
| 5 | 1,938 (61.3%) | 841 (26.6%) | 383 | 963 (26.8%) | 1,938 / 2,491 (77.8%) |

All three rows use the validation-selected model with zero confidence margin. At three shots, 180 mapped presses lacked a complete clean reach and another 335 lacked an eligible personal target or head. Of the 2,382 key emissions on mapped contacts, 1,915 (80.4%) were correct. Counting emissions on nonmatching contacts lowers precision to 55.4%. The highest validation F1 occurred at zero margin for all three budgets. At a fixed 0.5 margin, three-shot precision over all emitted keys rises to 91.1%, with 359 exact, five substitutions and 30 negative emissions. That operating point abstains on 2,798 mapped contacts (88.5%). Counts, participants, key pairs and margin sweep (`training/key-identity/results.json`, private run artifact)

| Finger, three shots | Mapped | Exact | Abstained | Same-finger substitutions | Most frequent true to predicted |
| --- | ---: | ---: | ---: | ---: | --- |
| Thumb | 104 | 0 | 104 | 0 | No eligible target |
| Index | 1,648 | 1,001 | 256 | 391 | T to R (117), N to M (49), U to Y (36) |
| Middle | 830 | 629 | 138 | 63 | I to K (31), E to D (28) |
| Ring | 398 | 207 | 178 | 13 | O to L (9), L to O (4) |
| Pinky | 182 | 78 | 104 | 0 | None |

The index accounted for 391 of 467 substitutions (83.7%). The two-condition participant results ranged from 103/360 to 441/604 (28.6% to 73.0%). The reference condition recovered 1,012/1,581, the alternate 903/1,581. The alternate includes the BMI270 condition where all 180 mapped windows failed quality. The historical production fitter admitted zero of 24 test hand-condition pairs. These oracle results do not authorize live output. [Historical admission results](adaptive-model-training.md#held-out-results)

### Frozen CNN controls

| Head and available information | Exact, 1 shot | Exact, 3 shots | Exact, 5 shots | 3-shot abstained | 3-shot negative emissions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Historical CNN, press +12 ms and estimated finger, all gates | 327 | 368 | 406 | 2,648 | 417 |
| Frozen CNN, +12 ms and oracle finger, original slot margin | 1,501 | 1,556 | 1,681 | 1,169 | 1,264 |
| Frozen CNN, +12 ms and oracle finger, no slot margin | 1,604 | 1,653 | 1,720 | 1,013 | 1,430 |
| Frozen CNN, by contact and oracle finger, original slot margin | 1,472 | 1,541 | 1,662 | 1,170 | 1,216 |
| Frozen CNN, by contact and oracle finger, no slot margin | 1,539 | 1,643 | 1,715 | 1,018 | 1,368 |
| Training key frequencies, oracle finger and supported choices | 1,161 | 1,221 | 1,221 | 1,521 | 476 |
| Selected 200 ms reach model, by contact and oracle finger | 1,839 | 1,915 | 1,938 | 780 | 1,073 |

All exact and abstention counts use the same 3,162 mapped observations. The historical row reproduced the archived totals at all three budgets. Its 368/3,162 includes estimated ownership, intent and energy-ratio rejection. The oracle CNN rows use the original int8 encoder, fit personal prototypes at the indicated endpoint and bypass the intent and ownership gates. The signal-free control chooses the most frequent eligible training class, including the rejection bucket, and can rank a sole supported class. Baseline evidence (`training/key-identity/baseline-results.json`, private run artifact)

### What validation selected

Of 84 configurations, the best across shot budgets used the 179-component fused reach, an episodically trained 179 to 64 to 16 ReLU encoder, and rotation augmentation. The personal head combines each calibrated centroid with a training-class centroid translated to that wearer's mean offset. The population contribution has the weight of two support taps. The following counts show how input and model choices affected validation before test scoring. Each column has 2,606 mapped contacts. All validation configurations (`training/key-identity/validation.json`, private run artifact)

| Validation input and model | 1 shot | 3 shots | 5 shots |
| --- | ---: | ---: | ---: |
| 65 ms fused, augmented episodic | 1,056 | 1,207 | 1,270 |
| 100 ms fused, augmented episodic | 974 | 1,238 | 1,255 |
| 200 ms fused, augmented episodic | 1,176 | 1,285 | 1,286 |
| 300 ms fused, augmented episodic | 1,147 | 1,222 | 1,287 |
| 200 ms fused, episodic without rotations | 1,143 | 1,209 | 1,261 |
| 200 ms relative angle only, episodic without rotations | 904 | 1,039 | 1,110 |
| 200 ms actor and dorsal dynamics, episodic without rotations | 1,200 | 1,234 | 1,247 |
| 200 ms whole-hand specific force, episodic without rotations | 1,043 | 1,133 | 1,122 |
| 200 ms specific force and tilt, episodic without rotations | 927 | 1,090 | 1,085 |
| 200 ms fused, augmented Fisher metric and translated centroids | 1,102 | 1,275 | 1,294 |
| 200 ms fused, augmented ridge and personal residual | 1,100 | 1,195 | 1,247 |

The selected export has 13,702 shared parameter values and occupies 19,194 bytes including scales, training centroids and archive headers. The largest personal head observed in validation or test added 464 parameters and occupied 509 bytes. Even a head supporting 28 enabled keys and all ten negative buckets adds at most 608 centroid components. On one pinned x86_64 VM core, the NumPy reference took 0.663/0.692/0.759 ms at p50/p95/p99 for batch-one feature extraction, encoding and slot scoring. The measured p95 exceeds the project's 0.25 ms single-window target. The benchmark cycled through 112 validation windows for 1,000 measured calls after 1,000 warmups. OS delivery, acquisition and the two oracle inputs lie outside this measurement. Benchmark evidence (`training/key-identity/latency.json`, private run artifact)

## Evaluation boundary

Lane I predicts the physical Core-28 key of an annotated contact, given its hand, acting digit and press time. The candidate keys are the enabled slots owned by that hand and digit. Timing, hand and digit route the lookup. Only wearable IMU samples enter the feature vector. A noncanonical fingering or an out-of-layout key has target `-1` and can supply a rejection prototype. These recordings contain physical keyboard presses from How We Type, with IMUs, board mounting and contact response supplied by the twin. They provide an offline test of slot identity. [Recorded replay and source credit](digital-twin.md#recorded-session-replay)

The frozen volume contains 60 recordings, two virtual conditions for each of 20 training, four validation and six test participants. Both conditions replay the same underlying motion. Each participant and condition gets an independent personal head. Support uses the earliest 1, 3 or 5 usable presses per slot with press time plus 12 ms before 40% of recording duration. Query starts 100 ms after the midpoint. An eligible candidate needs the full shot count. A hand and finger need at least two supported classes, which can include a negative bucket. Missing calibration, invalid input and abstention all count against exact accuracy. We count key emissions on negative contacts separately. The selection and evaluation programs keep all test participants out of training, normalization, candidate selection and threshold selection. [Frozen protocol](adaptive-model-training.md#cohort-calibration-and-scoring)

The original NPZ contains 16 frames ending at the last receipt by press plus 12 ms. To recover 100 to 300 ms of pre-contact observations, the supplemental extractor uses the original optical library, sensor profiles, mounting seeds and firmware source. At the original endpoint it checks the admission decision and compares every valid frozen press clip, all 576 count values, for exact equality. At the new endpoint it takes the last receipt at or before the press, requires freshness within 6 ms and keeps up to 60 consecutive clean frames with contiguous sequence numbers. Each model requires a full window of the specified length. Sidecars are bound to the SHA-256 of the corresponding frozen NPZ. The offline optical smoothing and differentiation are part of the simulator. The decoder only reads the resulting firmware aggregates available by the oracle press. Zero padding and acquisition gaps never contribute to scored windows. [Reach extraction](../../training/key-identity/history.py)

## Inputs and personal models

A 200 Hz hand frame contains acceleration and angular rate from five digit boards and one dorsal board. We convert commissioned counts with the recorded profile sensitivities. The actor-only features contain four temporal bins of signed relative and dorsal motion, quarter-window integrals of finger-minus-dorsal angular rate, and a term computed by integrating each board's gyro separately and composing the resulting quaternions. Both integrations start at identity. This measures orientation change under a nominal common starting frame. A window with 60 samples spans 59 integration intervals, or 295 ms.

The pose variant averages the specific force on every board over the window and its final four frames. The tilt variant adds a flexion proxy for each digit, based on the replay's zero-roll digit-board geometry. The fused reach descriptor has 179 components. It combines actor dynamics, pose, tilt and the average motion of all five fingers relative to the dorsum in the first and second half of the window. The augmentation condition adds one training copy with a fixed independent rotation of up to six degrees on each board. Two boards on the same hand can have different rotations. Calibrating on a new wearer uses only their measured support taps. [Feature definitions](../../training/key-identity/features.py)

The candidates are a regularized Fisher projection, a ReLU network trained on time-disjoint personal prototype episodes, and a fixed random ReLU projection with train-fitted ridge readouts and a personal ridge correction. Metric heads compare rounded personal centroids in int8 embedding space using int32 distances. The alternatives learn per-user diagonal distance weights or shrink the personal centroids toward train-population centroids translated to the wearer. Every candidate in the selection sweep restricts emission to fully calibrated slots. The Fisher and episodic heads also learn a negative prototype when the early block supports one. The ridge head treats the same negative bucket as a competing class. Handcrafted features and setup fits use floating-point arithmetic. Learned projection weights and the deployed activation vectors are int8. [Metric models](../../training/key-identity/metric.py) · [Ridge classifier](../../training/key-identity/discriminative.py)

Validation selects a single configuration across all three shot budgets by total exact mapped keys, then fewer emissions on negative contacts, then fewer shared parameters. Margin zero gives maximum coverage for the selected classifier. A second operating point selects a margin separately for each shot count by maximizing validation F1, computed as twice the number of exact keys divided by mapped targets plus all emitted keys, including emissions on negatives. All test results use the reloaded selected export. [Selection and scoring](../../training/key-identity/experiment.py)

## Provenance

All 65 payloads matched Modal manifest SHA-256 `281071fcca5ffa0a77fe1a4fb299538b3b9e4729a5c75b4e264eb34219c8d091`. The supplemental optical library matched `f7e75c509e065406048c85c3a7b2497af08a30a624b8a6e2c00679fdc3b2e152`. The locally compiled firmware SHA-256 was `13ab9e3d65e899f5c0c3db184e58f4e6161165e9d6be4c7693ddcd7d4534e353`. The frozen build recorded `447d25607750d4f9ca13820ed620b09d2f3c1fe6f1e250d5be7c46c648ce3e25`. The extractor reproduced every historical press-clip validity flag and all 64,360 valid 16-frame contact clips bit for bit (42,583 train, 8,873 validation, 12,904 test). Agreement is directly testable where the frozen archive has samples.

The selected shared export SHA-256 is `29a6d9cbb4621763c64aab9b828eb75cae3bd8c48ea566740cb5ae353a6e9f16`. The frozen AKB1 encoder SHA-256 is `ed818e11d097d2f4ccd32e9920869d66ae648e4faf0787e66ea019099f80ccdb`. Training, extraction and evaluation ran on the supplied disposable VM. Modal provided the frozen data. Lane I launched no additional Modal compute jobs.

## Reproduce the corrected score

Use the [v3 replay command](../research/integration-rescore.md#reproduce). The release supplies the matching pre-contact histories and shared weight file.

### Historical setup at `99734c51`

Use the disposable Linux research VM with Node 22+, Clang/LLD, NumPy and pandas. Keep captures, the CC BY-NC 4.0 optical archive, sidecars and derived weights outside the repository. Credit Anna Maria Feit, Daryl Weir and Antti Oulasvirta, *How We Type*, CHI 2016. [Source archive](https://doi.org/10.5281/zenodo.4047775)

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export FROZEN=/tmp/ik-i-frozen TWIN_MOCAP_DIR=/tmp/ik-i-library
export HISTORY=/tmp/ik-i-history WORK=/tmp/ik-i-model TWIN_FIRMWARE=/tmp/ik-i-firmware.wasm
modal volume get ik-recorded-sessions / "$FROZEN"
python training/key-identity/verify.py "$FROZEN"
python twin/mocap/fetch.py /tmp/how-we-type-motion.zip
python twin/mocap/build-sessions.py /tmp/how-we-type-motion.zip
bash twin/build-firmware.sh "$TWIN_FIRMWARE"
python training/key-identity/history.py "$FROZEN/examples" "$HISTORY" --jobs 2
python training/key-identity/experiment.py select "$FROZEN/examples" "$HISTORY" "$WORK"
python training/key-identity/experiment.py evaluate "$FROZEN/examples" "$HISTORY" "$WORK"
python training/key-identity/benchmark.py "$FROZEN/examples" "$HISTORY" "$WORK"
python training/key-identity/baseline.py "$FROZEN/examples" "$FROZEN/model/encoder.bin" \
  "$WORK/baseline-results.json" --split both --histories "$HISTORY"
python -m unittest discover -s training/key-identity
```
