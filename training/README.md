# Adaptive keyboard training

See [the measured results and limitations](../docs/implementation/adaptive-model-training.md). This experiment reads the twin recorder's identity-bound IKS3 samples. The encoder reads 16 frames with 12 sensor channels per candidate finger.

## Train on recorded sessions

The motion fit is a generated prerequisite for the digital twin and its Bazel contract test. Generate it in your disposable research checkout with the command below. Archived weights, source bundles and participant-level evidence paths in the research reports refer to private reproduction artifacts.

The current experiment uses the continuous How We Type v2 optical recordings. Run these commands inside a disposable Crabbox with Node 22 or newer, Bazel 9.2.0, Clang, LLD, Python 3.11 or newer, NumPy, pandas and CPU PyTorch. Keep the source archive, session library, examples and model bytes in private storage outside the checkout. Only aggregate evaluation results and checksums belong in the repository.

```sh
export TWIN_MOCAP_DIR=/tmp/how-we-type
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p "$TWIN_MOCAP_DIR"
python3 twin/mocap/fetch.py "$TWIN_MOCAP_DIR/motion.zip"
python3 twin/mocap/fit.py "$TWIN_MOCAP_DIR/motion.zip" twin/mocap/motion-fit.json
python3 twin/mocap/build-sessions.py "$TWIN_MOCAP_DIR/motion.zip"
bazel test //:twin-contract-test
bazel build //:twin-bridge //:twin-firmware //training:session-segments
python3 training/session-admission-test.py
python3 training/session-data.py "$TWIN_MOCAP_DIR/examples"
python3 training/recorded.py "$TWIN_MOCAP_DIR/examples" "$TWIN_MOCAP_DIR/model"
python3 training/session-score.py "$TWIN_MOCAP_DIR/examples" "$TWIN_MOCAP_DIR/model" "$TWIN_MOCAP_DIR/results.json"
```

The examples directory contains one NPZ per participant and mounting condition. The first condition is wood with the Rev-A IMU. The second cycles through four profiles and five surfaces across people. Each condition has its own fixed board placement. Both recordings belong to the same participant split. A snapshot of the source hashes binds resumed generation to its inputs. `splits.json` identifies the 20 training participants, four validation participants and six test participants.

Each example stores a 16-frame hand window from the production IKS3 capture, its host time, hand and validity. The offline target and acting finger are separate fields. Each candidate input to the network has 12 channels. It contains the candidate finger minus dorsal counts and the six dorsal channels. The acting-finger variant applies the same encoder to each of the five candidates and classifies their 80 concatenated embedding components. The baseline methods share a contact threshold, an energy-ratio rejection and a slot-distance margin. The personal ridge comparison replaces the energy-ratio rejection with the calibrated ownership margin.

The first 40% of the recording supplies nested 1/3/5-tap support. The next 10% supplies a separate threshold block. Scoring starts 100 ms after the midpoint. For each shot count a position needs that many usable early taps. A nonmatching key can train one negative prototype per hand and digit. A digit needs at least two supported candidate classes to produce a key. The scorer includes unsupported targets and acquisition faults in the denominator.

The native helper runs recorded wire frames through the Rust `CausalPipeline`. It fits personal tap shapes from the first three usable early windows of each supported slot and supplies equal slot centroids so that key choice cannot affect segmentation. Python scores the window ending at each commit. The archived results at commit `3fe183d6` used the earlier energy-gated segmenter, which retained the last active window during its decision delay. Use that revision to regenerate the frozen baseline examples and recorded-session encoder.

`encoder.bin` uses AKB1. The 432-byte `acting.bin` starts with ASCII AKF1, two little-endian float32 scales (embedding and weight), 5 by 80 signed int8 weights in output-major order and five little-endian int32 biases. Round each embedding divided by its step to nearest even and clamp to [-127,127]. The largest integer accumulator wins. The scorer compares exported encoder arithmetic with the int32 reference and measures warm batch-one scoring on one pinned Crabbox core.

Credit Anna Maria Feit, Daryl Weir and Antti Oulasvirta, *How We Type: Movement Strategies and Performance in Everyday Typing*, CHI 2016. CC BY-NC 4.0. [Dataset](https://doi.org/10.5281/zenodo.4047775)

## Compare tap detectors on the frozen recording split

Keep a copy of the baseline `examples/` and `model/` directories from `3fe183d6`. The private Modal volume `ik-recorded-sessions` contains both and a SHA-256 manifest. The comparison checks the split, baseline pipeline and helper sources, library, firmware, and encoder. It fits each supported slot's personal template from the first three usable taps in the original early calibration block.

Use revision `139b288f` for this historical comparison. Build its native helper and retain the IKS3 streams during generation. The examples, captures, and model belong outside the checkout. Run inside a disposable test guest with the dependencies listed above.

```sh
bazel build //:twin-bridge //:twin-firmware //training:session-segments
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3 training/session-data.py /private/current --keep-captures
python3 training/onset-study.py /private/frozen/examples /private/frozen/model /private/validation.json \
  --captures /private/current/captures --native bazel-bin/training/session-segments
python3 training/onset-study.py /private/frozen/examples /private/frozen/model /private/test.json \
  --captures /private/current/captures --native bazel-bin/training/session-segments --split test
```

Validation compares energy hysteresis, first- and third-difference transients, and personal tap-shape peaks. Selection requires at least the baseline's exact key count and at most its total unmatched key emissions. Among eligible settings, the highest 15 ms event F1 wins. Each commit belongs to the most recent annotated press on its hand, and a press needs exactly one commit in the interval to earn credit. F1 uses all annotated contacts and all commits. The reported coverage and latency use mapped contacts. Latency p95 uses exactly-once detections within 50 ms.

Freeze the chosen settings in `src/pipeline.rs` before running the test command. Test scoring compares the baseline with the production binary. At both splits the scorer checks the Rust commit indices against an independent array calculation. Key accuracy and unmatched emissions retain the published matching interval of ±15 ms around contact plus 12 ms.

## Reproduce the v2 run

Use a disposable Linux Crabbox for generation, extraction, scoring and benchmarking. Inspect the configured provider before leasing it. The measured run used the external Paris provider, Node 22.23.1, Python 3.10 and NumPy 1.26.4. The commands below assume the repository is the current directory inside the box. Use new output directories.

Use revision `3fe183d6` for the capture reader, training scripts and Rust sources. Its archive at `training/evidence/v2/twin-source.tar.gz` contains the twin tree used in this run. For an exact rerun, unpack it over `twin/` **in the disposable checkout** before building. This matters when the simulator changes. The experiment uses the standard bridge compiled with the repository's Rust sources. The measured box compiled it with Cargo in a temporary manifest using the repository's dependency versions because that box lacked Bazel.

```sh
bazel build //:twin-bridge
python3 -m pip install --user -r training/requirements.txt
export OPENBLAS_NUM_THREADS=1
python3 training/generate.py captures
python3 training/captures.py captures examples
```

The single CPU training job uses Modal CLI 1.6.2, Python 3.11, PyTorch 2.5.1+cpu and NumPy 1.26.4. Copy the examples directory from the Crabbox to the operator machine first. From the repository root on the operator machine, run

```sh
PYTHONPATH=training modal run training/modal-app.py --examples examples --output encoder.bin
```

The launcher uploads only users 00 through 39 and the layout. The ephemeral function stops when training returns the weights. Copy those weights back into the Crabbox. To score the recorded run, use the weights in `training/evidence/v2/encoder.bin`. Both historical weight files are private reproduction inputs.

```sh
export OPENBLAS_NUM_THREADS=1
python3 training/evaluate.py captures examples encoder.bin results.json
python3 training/benchmark.py captures examples encoder.bin latency.json
python3 training/benchmark.py captures examples encoder.bin latency-packed.json --packed
```

The scorer writes sparse target/output counts, per-user, finger, surface and profile counts, strict fit failures, aligned classification counts and continuous replay metrics. In result keys, `held-out` means the balanced same-mount session, `remount` the balanced changed-mount session, and `query` and `query-2` the randomized sessions on two distinct changed mounts. The 1/3/5 settings take nested prefixes of each slot's five fit examples. A fitting quality fault disables the diagnostic head for that hand. See the report for the two fit vetoes relaxed in the diagnostic comparison.

## AKB1 binary layout

All multi-byte fields use little-endian order. There is no alignment padding. The 12-byte header holds ASCII `AKB1`, then float32 accelerometer and gyro raw-count steps. For each triad, divide by its step, round to nearest even, clamp to [-127,127]. The normalized input activation step is 1/127. The first three relative channels are acceleration, the next three gyro, followed by dorsal acceleration and gyro. Time increases from row 0 to row 15.

Five layer records follow in execution order. Each record contains two float32 values (weight step and output activation step), signed int8 weights in contiguous [output,input,kernel] order and signed int32 biases. The convolution shapes (input, output, width, dilation) are (12,24,2,1), (24,24,3,1), (24,24,3,2) and (24,24,3,4). The projection is (24,16,1,1). Kernel index zero reads the oldest sample. Left pad with zero. Accumulate products and bias in int32. For each convolution multiply by input step × weight step / output step, round to nearest even and clamp to [0,127]. The projection reads the last frame, multiplies accumulators by input step × weight step, and returns 16 embedding components. Its stored output step is zero and unused. The NumPy reference widens operands to int32 for multiplication. The default benchmark measures that implementation. With `--packed`, the reference packs weights into contiguous matrices and computes only the activations needed for the final embedding. It uses float64 matrix products to sum the int8 products exactly.

The Rust storage budget allows one float32 centroid per physical slot and one floored diagonal variance vector per hand. The Python evaluation constructs these statistics in memory with NumPy float64 arithmetic. Rank only the strongest finger's slots. A second/best squared-distance ratio below 1.25 or a reserved winner produces an abstention. The recorded-session baseline required a per-hand intent threshold and a 1.5 strongest/runner-up energy ratio. The ownership comparison below evaluates the current decoder on the same recordings. Production also requires an admissible calibration. The exported file contains only shared weights and scales.

## Compare finger ownership on recorded contacts

Use the private examples and AKB1 encoder from the recorded-session experiment above. To reproduce the frozen inputs, run the extraction and encoder recipe at commit `3fe183d6`, then use revision `5df41686` for the published ownership selection and test. Run selection first. It fits each hand using the early calibration taps for that participant and mount. On the 20 training participants, each signal blend and classifier keeps the setting with the most correct three-shot decisions within the energy rule's wrong-finger count. Four validation participants choose among those settings under the same criterion. Ties go to the setting with fewer wrong-finger decisions. The selection command reads only the training and validation files.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 training/ownership-score.py select "$TWIN_MOCAP_DIR/examples" /tmp/ownership-selection.json
bazel build //training:ownership-replay
python3 training/ownership-score.py test "$TWIN_MOCAP_DIR/examples" /tmp/ownership-test.json \
  --selection /tmp/ownership-selection.json --encoder "$TWIN_MOCAP_DIR/model/encoder.bin" \
  --native-owner bazel-bin/training/ownership-replay
```

The test command checks the encoder hash and reproduces the published energy-rule CNN counts. It compares every valid later contact and segmenter-commit decision with the Rust ownership model, including abstentions. The native replay restores just the signed counts to a regular frame clock because the NPZ extractor has already applied the wire-quality checks. For the six test participants, the report includes raw winner and accepted-finger confusion matrices, abstentions, wrong-finger counts and exact CNN keys at one, three and five taps per slot. The contact-aligned and continuous results use the original intent threshold, slot head and segmentation endpoints. Missing and invalid contacts stay in the denominator.

## Score tap detection and ownership together

The corrected examples and retrained models live on the private Modal volume
`ik-recorded-sessions-v3`. Its manifest binds the 20/4/6 split, source library,
example files and exports. Mount its root at `/private/v3`. Keep the raw IKS3
captures from `session-data.py --keep-captures` in private storage. For v3
reproduction, generate these at the release revision `8f97c70d` (400 Hz
BMI270, 200 Hz aggregate), then score with the current segmenter. The
scorer re-fits the Rust decoder on their original wire frames and checks the
replay windows against the published examples before scoring any key.

```sh
bazel build -c opt //training:session-segments //training:ownership-replay
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 training/integration-score.py \
  /private/v3 bazel-bin/training/ownership-replay /private/integrated.json \
  --captures /private/v3-replay/captures --segmenter bazel-bin/training/session-segments \
  --hand-table /private/held-out-hand-margins.csv
```

`productionThreeShot` includes all later presses, even when a fit failed.
`partialDiagnostic` scores the frozen research heads with native ownership
parity. The optional hand table contains individual results and belongs outside
the checkout. [Calibration acceptance and rejection margins](../docs/research/calibration-acceptance.md)

The `reproduce/` directory on the volume contains the Lane E and Lane I scoring
drivers and source revision identifiers. Lane E uses its original energy
segmenter for sparse training and its original joint model for dense inference.
Lane I receives the contact and acting finger during scoring. The historical
four-way detector and ownership ablation uses the code at `fc152284` and the
original `ik-recorded-sessions` volume. [Results and limitations](../docs/implementation/adaptive-model-training.md)
