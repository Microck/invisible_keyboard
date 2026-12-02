# Key identity from finger IMUs

The largest measured loss came from removing the fingertip's absolute keyboard position. A decoder can learn a typist's preferred reaches. For correct key identity after an arbitrary whole-hand translation, the system also needs a surface-referenced position or a known reset. Six measurements of the same physical-keyboard presses put numbers on that distinction.

## Optical-only integration replay

The rerun used the verified v3 contacts and the merged hardware profiles. At three calibration taps per slot, the keyboard-frame tip recovered **2,806/3,162 keys (88.7%)**, the dorsal-frame tip **2,310 (73.1%)**, the ideal IMU **2,116 (66.9%)**, and the firmware **2,113 (66.8%; participant-bootstrap 95% interval 58.1% to 71.3%)**. The first four rungs have the same all-target counts as the original run; the firmware count rose by 122. The merged BMI270 runs at 200 Hz instead of 400 Hz. Only one mapped target lacked a complete firmware window, versus 180 previously.

| Three-shot input | Exact on all 3,162 | Exact on the common 2,825 | Negative emissions / 3,600 |
|---|---:|---:|---:|
| R1 Keyboard-frame tip | 2,806 | 2,805 (99.3%) | 560 |
| R2 Dorsal-frame tip | 2,310 | 2,310 (81.8%) | 1,138 |
| R3 Relative proximal orientations | 2,060 | 2,060 (72.9%) | 1,214 |
| R4 Ideal IMU | 2,116 | 2,115 (74.9%) | 1,326 |
| R5 Native sensor conversions | 2,113 | 2,113 (74.8%) | 1,328 |
| R6 Firmware aggregates | 2,113 | 2,113 (74.8%) | 1,330 |

Removing the absolute position cost 495/2,825 on the common panel, **17.5 percentage points** (paired 95% interval 9.5 to 28.6). R5 and R6 had identical exact counts but did not make identical decisions. Adding dorsal XY at contact to R6 raised the all-target count by 162 to 2,275/3,162 (+5.12 points; paired interval 2.12 to 11.12). Dorsal XY alone recovered 2,300. All 60 recordings were regenerated from poses before oracle routing. Changing or removing press annotations preserved all 17 inertial files in the audit. Rerun counts and intervals (`training/ladder/evidence/integration-rescore.json`, private run artifact) · [Integration methods](integration-rescore.md)

## Historical results with the 400 Hz BMI270

At three calibration taps per slot, the surface-referenced tip recovered **2,806/3,162 keys (88.7%)**. The dorsal-relative tip recovered **2,310 (73.1%)**, the ideal IMUs **2,116 (66.9%)**, and the firmware aggregates **1,991 (63.0%)**. The largest measured loss occurred when the absolute reference was removed. On 2,647 observations with identical support and usable input at every rung, that change cost 461 keys, or **17.4 percentage points** (participant-paired bootstrap 95% interval 8.8 to 29.3). Ideal IMUs and firmware differed by 23 keys on this same panel.

| Measurement | 1 shot / 3,162 | 3 shots / 3,162 | 5 shots / 3,162 | 3-shot matched exact / 2,647 | Keys emitted on negatives / 3,600, 3 shots |
| --- | ---: | ---: | ---: | ---: | ---: |
| R1 Optical tip in keyboard frame | 2,832 (89.6%) | 2,806 (88.7%) | 2,628 (83.1%) | 2,627 (99.2%) | 560 |
| R2 Optical tip in dorsal frame | 2,358 (74.6%) | 2,310 (73.1%) | 2,180 (68.9%) | 2,166 (81.8%) | 1,138 |
| R3 Five proximal orientations in dorsal frame | 2,128 (67.3%) | 2,060 (65.1%) | 2,116 (66.9%) | 1,940 (73.3%) | 1,214 |
| R4 Ideal IMU reach | 2,086 (66.0%) | 2,116 (66.9%) | 2,070 (65.5%) | 2,014 (76.1%) | 1,326 |
| R5 Native sensor conversions | 2,048 (64.8%) | 2,110 (66.7%) | 2,057 (65.1%) | 1,995 (75.4%) | 1,325 |
| R6 Firmware aggregates | 1,964 (62.1%) | 1,991 (63.0%) | 1,959 (62.0%) | 1,991 (75.2%) | 1,180 |

With all inputs valid, the three-shot support and two-class rules alone cap the strict score at 2,826/3,162 (89.4%). Raising the budget to five excludes more rare slots. Under a different oracle that guarantees a mapped key and allows a sole supported key, the three-shot exact counts for R1 through R6 are 3,124, 2,764, 2,640, 2,578, 2,592 and 2,469. These figures illustrate the cost of needing to reject off-finger and out-of-layout presses. All counts, per-person results, selections and paired intervals (`training/ladder/evidence/results.json`, private run artifact)

| Adjacent change | Earlier minus later, same 2,647 eligible cases | Paired 95% interval, points |
| --- | ---: | ---: |
| Keyboard-frame tip to dorsal-frame tip | +17.4 points | +8.8 to +29.3 |
| Dorsal-frame tip to proximal orientations | +8.5 points | −0.2 to +14.6 |
| Proximal orientations to ideal IMU history | −2.8 points | −5.8 to +4.5 |
| Ideal IMU to native sensor chain | +0.7 points | −1.5 to +2.6 |
| Native conversions to firmware | +0.2 points | −0.9 to +1.0 |

R4 and R5 supplied input for all mapped queries. R6 lost 180 from one participant’s alternate BMI270 condition. Both hands' 87,913 generated firmware frames had full sensor masks, but 73,271 flagged an overrun. No mapped contact in that condition had 40 consecutive admitted frames. Of the 119-key all-contact difference between R5 and R6, only four remained on the common panel. Four optical rows of delay in the R3 posture control changed three-shot accuracy from 2,060 to 2,088, with a paired interval for contact minus early of −3.0 to +1.2 points. BMI270 acquisition (`training/ladder/evidence/bmi270-admission.json`, private run artifact) · Timing control (`training/ladder/evidence/r3-four-early.json`, private run artifact)

## Decoder and ceiling estimates

Training people set scaling, Fisher projections, class priors and population centroids. Validation selected a model for each rung by total exact keys across all three budgets, breaking ties by fewer negative emissions. Candidates included a signal-free key-frequency control, nearest calibrated tap, shrinkage LDA, linear and nonlinear Fisher projections, personal centroids, and centroids shrunk toward a translated population prior. A separately fitted gradient-boosted support/query classifier scored lower on validation at every rung. The fixed Lane I episodic architecture retrained on the clean descriptors, without rotation augmentation, recovered 1,921/3,162 at R6, three shots. Historical Lane I reported 1,915 on its annotation-conditioned replay. Protocol, training and input differences preclude attributing that six-key difference to the annotation alone. Boost comparison (`training/ladder/evidence/boost.json`, private run artifact) · Clean episodic control (`training/ladder/evidence/episodic.json`, private run artifact)

We estimated optical posterior overlap on a separate **known-mapped** task, restricted to at least two keys with at least three early observations and using all available early taps for density fitting. It contains 2,558 test observations. A per-user Gaussian kernel density model selected bandwidth and temperature by validation log loss. The two mounts replay the same physical presses. Its initial R1 mean maximum posterior was 91.25%, versus 99.06% correct on test. A secondary two-parameter confidence calibration used 8,930 training queries with each person's geometry fit on the other training people. At R1, it predicted **98.94%** (participant-bootstrap interval 98.24% to 99.39%) versus **2,534/2,558 (99.06%)** observed, with 0.56 percentage points of ten-bin expected calibration error. **About 99%** is a conditional optical Bayes estimate under the assumption that the fitted density adequately describes these keys.

At R2 the original posterior predicted 87.77% versus **2,330/2,558 (91.09%)** observed. Additional calibration worsened validation reliability and predicted 86.76% on test. The data support achieved accuracy and substantial reach overlap here, but cannot locate the R2 Bayes ceiling closely. For R3 through R6, the sample size, representation choice and unknown motion distribution leave the population Bayes ceilings unresolved. The eligibility bound and participant bootstrap describe different uncertainties from Bayes error. Density fits and reliability bins (`training/ladder/evidence/results.json`, private run artifact) · Cross-fitted confidence calibration (`training/ladder/evidence/posterior-calibration.json`, private run artifact)

A physical-keyboard reference also uses the study's published key-center table. A robust affine fit to up to 1/3/5 early taps per slot, with the oracle finger and advance knowledge that the press maps to a key, recovered **1,577/1,581**, **1,576/1,581** and **1,576/1,581** unique mapped presses. It extrapolates to unsupported slots and emits on all 1,800 nonmatching presses. This measures the optical upper reference under the stronger layout prior. Keyboard reference (`training/ladder/evidence/keyboard-reference.json`, private run artifact) · [Published coordinates](https://zenodo.org/records/4047775/files/keyboard_flat_coordinates.csv?download=1)

## Experiment

How We Type provides marked fingertips, mounted-link endpoints, wrist landmarks and a press clock. The source is registered to keyboard coordinates, with Escape at the origin. Its authors assigned the acting finger by distance to the known pressed key, then manually checked a sampled sentence per participant (98.4% agreement). Oracle routing therefore has some dependence on key identity. Each rung receives that same hand, finger and time. Only supervised fitting and scoring receive key symbols. These optical keyboard recordings contain no measured wearable IMU signals or passive-surface typing. [Feit, Weir and Oulasvirta, CHI 2016, p. 4](https://userinterfaces.aalto.fi/how-we-type/resources/HowWeType_CHI16.pdf#page=4) · [How We Type v2, CC BY-NC 4.0](https://doi.org/10.5281/zenodo.4047775)

The original 20 training, four validation and six test participants occupy disjoint splits. Each of two mounts replays the same motions and has its own support set. In the first 40% of each recording, a candidate needs its earliest 1, 3 or 5 usable taps with press time plus 12 ms before the cutoff. A routed classifier needs two supported classes, which may include a negative bucket for off-finger or out-of-layout presses. The query starts 100 ms after the midpoint. Missing inputs, unsupported targets, negative classifications and abstentions count against the 3,162 mapped observations. Another 3,600 observations measure false key emissions. There are 1,581 and 1,800 distinct physical presses, respectively. The paired panel refits every head on the same eligible early rows and scores the same eligible later rows. Uncertainty resamples whole participants, keeping both mounts together. Frozen inputs and split (`training/ladder/evidence/inputs.json`, private run artifact)

| Rung | Input available to the decoder |
| --- | --- |
| R1 | Acting fingertip XYZ in the registered optical keyboard frame at press. |
| R2 | Same tip relative to the mounted dorsal board origin, rotated into that board's axes. |
| R3 | At press, the 3 × 3 rotation of each of the five proximal digit boards relative to the dorsal board. The twin reconstructs each link's direction from two markers and assumes zero roll. |
| R4 | Ideal specific force and angular rate of all six boards. The native 240 Hz, 200 ms window has 48 samples per board. |
| R5 | The continuous trace retains every native ADC conversion. The descriptor takes the latest 41, 48 or 80 samples per board at nominal 208, 240 or 400 Hz, including filtering, noise, gain, bias, temperature, clipping and quantization. |
| R6 | The production firmware's last 40 contiguous clean hand frames received by press, with the most recent receipt less than 6 ms old. Includes repeats, skew and faults under Lane I's admission rules. |

The 179-component inertial descriptor uses signed actor and dorsal dynamics, angular changes, specific force, tilt proxies and all-finger relative motion. The same descriptor runs at each native rate. It cannot preserve every waveform distinction. R3 observes an instantaneous pose, while R4 observes a time history. R4 to R5 changes the conversion rate as well as the electronics. The adjacent-rung scores measure changes in achieved discrimination. Differences in frame, timing and features prevent a unique physical decomposition. In particular, R2 removes the dorsal origin and rotates into its axes. [Reach features](../../training/ladder/reach.py) · [Continuous signal generation](../../training/ladder/sensors.mjs)

## Integrity and timing

The Crabbox verified the frozen manifest, all 65 payload SHA-256 digests, the source archive, and all 150 files of the rebuilt optical library. The historical simulator injects impact at annotated presses using the annotated actor. Here every inertial stream is generated from timestamps, continuous landmarks, a fixed mount seed and the sensor profile. The generator reads no press time, symbol or actor and adds no synthetic impact. Oracle routing and windowing follow complete-stream generation. Holding the motion fixed on a two-second held-out segment, changing all five actors and keys or removing the annotation file produced identical SHA-256 digests for all 17 time, ADC and firmware files. Both hands had motion. Native-conversion-to-wire checks also compared all six channels of 4,506 selected sensor records. Perturbing the earliest smoothed rows potentially influenced by a raw sample after cutoff changed all streams later, while preserving 474 earlier optical records, 2,532 native conversions and 350 firmware receipts. Input digests (`training/ladder/evidence/inputs.json`, private run artifact) · Annotation substitution and deletion (`training/ladder/evidence/annotation-audit.json`, private run artifact)

The optical source builder uses a centered five-sample smoother. The twin uses central differences and linear interpolation to produce specific force. R4 to R6 delay the reconstructed source by four optical rows so that the repository's computation can access only source rows available by the press. The published archive had already undergone offline smoothing and short-gap filling. The small R4-to-R5 difference therefore concerns electronics applied to this smooth kinematic input. The experiment cannot quantify information in higher-frequency physical contact vibrations. R1 to R3 are offline optical snapshots at press. A four-row-early R3 control tests the impact of this timing difference.

## Translation and key identity

For board position `p(t)` and attitude `R(t)`, specific force depends on `R(t)ᵀ(p''(t) − g)`, and angular rate depends on attitude change. Adding a constant horizontal translation to every board and fingertip leaves both measurements unchanged. A one-pitch translation can move an index reach between adjacent keys owned by that same finger. The unknown initial surface position persists even under perfect integration. Initial velocity, attitude and distal-link posture introduce further uncertainty in reconstructing a fingertip from proximal boards.

We translated the first complete 64-frame segment from each of the 12 held-out hands by 19.05 mm, then recomputed the twin's six axes. Over 26,784 scalar comparisons, maximum acceleration difference was 5.82 × 10⁻¹¹ g and angular rate difference was zero. In the unmodified test recordings, 1,335 early-to-later same-person, same-digit nearest-neighbor pairs on mapped keys were within 4.76 mm in dorsal-frame XYZ. Of these, 81 were at least 9.53 mm apart in keyboard XY, and 70 of those 81 had different keys. Each later physical press was counted once. Near-neighbor disagreements establish observed overlap at this resolution. The frequency of exactly identical IMU waveforms remains unknown. Translation witness (`training/ladder/evidence/translation.json`, private run artifact) · Observed contact neighborhoods (`training/ladder/evidence/geometry.json`, private run artifact)

## What to change

A better decoder can exploit typing habits and temporal context. On the same 179 clean features at three shots, the fixed episodic model recovered 1,921 keys, gradient boosting 1,732 and the validation-selected Fisher head 1,991. Giving the selected R6 model **all** early taps for its three-shot candidate classes raised its count to 2,016. A separate temporal descriptor added 10 signed cosine coefficients and two higher-frequency energy bands per board channel, compressed with 64 training-only PCA components. It also reached 2,016 at three shots but scored lower on validation across shot budgets. The primary estimate remains 1,991. R6 missed a further 656 eligible targets. How many are recoverable from the same inputs remains unknown. Temporal descriptor results (`training/ladder/evidence/temporal-shape.json`, private run artifact) · Matched inputs across all 60 recordings (`training/ladder/evidence/shape-prefix-audit.json`, private run artifact)

For reliable key identity across arbitrary hand placements, **add or periodically establish a surface-referenced horizontal position**. Improving the IMU noise floor alone cannot recover the translation lost by differentiation. As a diagnostic, supplying measured dorsal-board XY at contact raised R6 to **2,141/3,162**, a gain of **150 keys or 4.74 points** (paired 95% interval 2.05 to 9.92). Negative emissions rose from 1,180 to 1,300 of 3,600. Dorsal XY by itself recovered 2,154, so the fusion gain over that anchor alone was unresolved. Supplying acting-tip XY at the **start** of the reach raised R6 to 2,067, a gain of 76 keys (2.40 points, interval 0.84 to 5.18). The latest raw contributor to that start anchor was available by press minus 200 ms on the released marker clock. These exploratory controls use actual optical signals unavailable on the wearable and retained the same R6 support and test rows. A known and periodically refreshed home pose or a surface-relative palm or tip measurement addresses the missing state. The six-person result calls for checking that observable on a physical wearable. Anchor-only and combined results (`training/ladder/evidence/anchors.json`, private run artifact)

## Reproduction

Independent regeneration of all 60 recordings reproduced every descriptor and validity mask on 73,072 rows per rung and the complete score JSON byte for byte. The Crabbox passed all 18 twin contract tests and three scoring-protocol tests. Execution record (`training/ladder/evidence/execution.json`, private run artifact)

Use a disposable Crabbox with Node 22.14+, Python 3.12, NumPy 1.26.4, pandas 2.2.3, scikit-learn 1.6.1, Clang 14 with LLD 16, and Bazel 9.2.0. For the integration result, mount `ik-recorded-sessions-v3` read-only at `/frozen`. All scratch paths below are private and outside the checkout. The original execution record above predates the 200 Hz BMI270 profile.

```sh
export W=/scratch/j TWIN_MOCAP_DIR=/scratch/j/library TWIN_FIRMWARE=/scratch/j/firmware.wasm
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
D=training/ladder
E=/frozen/examples
L="$TWIN_MOCAP_DIR/sessions-v1"
mkdir -p "$W"
python twin/mocap/fetch.py "$W/motion.zip"
python twin/mocap/build-sessions.py "$W/motion.zip"
python "$D/verify.py" /frozen --archive "$W/motion.zip" --library "$L" > "$W/inputs.json"
bash twin/build-firmware.sh "$TWIN_FIRMWARE"
python "$D/poses.py" "$E" "$L" "$W/poses" --anchors
python "$D/sensor_features.py" "$E" "$L" "$W/sensors" --jobs 5 --split test --split val --split train --audit
python "$D/merge.py" "$E" "$W/poses" "$W/sensors" "$W/all"
python "$D/evaluate.py" "$E" "$W/all" "$W/results.json"
python "$D/boost.py" "$E" "$W/all" "$W/results.json" "$W/boost.json"
python "$D/calibrate_posterior.py" "$E" "$W/all" "$W/results.json" "$W/posterior-calibration.json"
python "$D/anchors.py" "$E" "$W/sensors" "$W/poses" "$W/anchors.json"
python "$D/geometry_audit.py" "$E" "$W/poses" "$W/geometry.json"
node "$D/translation.mjs" "$E/splits.json" "$L" "$W/translation.json"
```

The other sensitivity analyses use the same participant split and the published physical keyboard coordinate table.

```sh
python "$D/poses.py" "$E" "$L" "$W/early" --frames-early 4
python "$D/evaluate.py" "$E" "$W/early" "$W/early-r3.json" --rungs R3
python "$D/sensor_features.py" "$E" "$L" "$W/shapes" --jobs 5 --temporal-shape
python "$D/shape_projection.py" "$E/splits.json" "$W/sensors" "$W/shapes" "$W/shape-pca"
python "$D/evaluate.py" "$E" "$W/shape-pca" "$W/shape-result.json" --rungs R4 R5 R6
python "$D/episodic_control.py" "$E" "$W/all" training/key-identity/metric.py "$W/episodic.json"
coordinates='https://zenodo.org/records/4047775/files/keyboard_flat_coordinates.csv?download=1'
python -c 'from urllib.request import urlretrieve; import sys; urlretrieve(*sys.argv[1:])' "$coordinates" "$W/keyboard.csv"
python "$D/keyboard_reference.py" "$E" "$W/poses" "$W/keyboard.csv" "$W/keyboard-reference.json"
python -m unittest discover -s training/ladder
bazel test //:twin-contract-test
```
