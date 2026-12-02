# Rev-A wearable digital twin

The twin generates two six-channel hand streams from a seeded subject, mounting session and sequence of gestures. Its browser inspector and Node generator import the same motion and sampling code. Coordinates are millimetres, with X to the typist's right, Y forward and Z above the passive surface. A contact label marks the instant the modeled skin reaches Z = 0. The distal skeletal landmark stays above the surface as the pad compresses. It never comes from the decoder.

The bridge reads the 34 physical centers from the Rust layout. The midpoint
of G and H is the origin. Both axes use a 19.05 mm pitch. A is 4.7625 mm
right of Q and Z is 9.525 mm right of A. The board drawing, fingertip
contact targets and recorded key annotations use those centers in
millimetres. The four thumb sites lie below C, V, N and M on the spacebar
row. The generator with these centers is motion revision 7. Earlier
benchmark tables below report the geometry used in their original runs.
[Core-28 physical layout](reference-architecture.md#core-28-physical-layout)

## Dataset contract, version 3

| File | Contents |
| --- | --- |
| session.json | Schema, source text or schedule, physical assumptions, seed, boot instance, subject and mount IDs, complete IMU profile, duration, layout and acquisition counters including repeats and maximum age |
| events.ndjson | One gesture per line. Times are seconds on the common simulation clock. Each contact identifies its hand, finger, physical slot, key (null for reserved positions), contact and release. Ordinary motion and quiet intervals have null contact and key. |
| frames.ndjson | One aggregate per line, including frames subsequently dropped in transport. Fields include hand, sequence, common time in seconds, controller time in microseconds, receipt time in nanoseconds, valid mask, flags, transport outcome and six sensor rows. Each row is ax, ay, az, gx, gy, gz in raw signed counts followed by source edge minus aggregate in microseconds. |
| left.cobs, right.cobs | Exactly the bytes each hand sends on its wire after transport fault injection, including zero delimiters. |
| capture.iks | IKS3 session written by the production recorder from those same COBS candidates. |
| manifest.json | Acquisition metadata for this synthetic capture. Controller, mount and study identities identify the twin. |

A new CLI run or interactive simulation gets a fresh boot instance. Its ID accepts 1 to 36 letters, digits or hyphens. To reproduce a capture byte for byte, supply its saved `options.bootInstance` with `--boot-instance` and reuse its other settings. The firmware and recorder derive the same wire boot identity from this instance, controller, subject, mount and seed.

The [machine-readable schema](../../twin/dataset.schema.json) describes session metadata and individual NDJSON records. Join a frame to an event by hand and common time. The host clock starts at 1 s. The controller clocks have independent origins and frequencies. Receipt includes 0.6 to 0.7 ms of simulated USB latency. Each frame's valid mask uses thumb, index, middle, ring, pinky and dorsal order. Invalid rows contain seven zeros. A set flag value of 4 records acquisition overrun. A dropped packet leaves its sequence in NDJSON and omits it from the wire and replay.

## Run inside a Crabbox

Use Node 22 or later and the repository's pinned Bazel version. Run the following in the checkout inside the box. Each output path must be new.

```sh
bazel build //:twin-bridge
node twin/cli.mjs generate --out /tmp/twin-data --text 'test ⌫again~' --seed 42
node twin/cli.mjs serve --dataset /tmp/twin-data --port 8080
```

Open `http://127.0.0.1:8080` from a browser inside the box. The server listens on `0.0.0.0`. Ctrl-C stops it. Drag to orbit, scroll to zoom, scrub to a contact, then choose a hand and board to inspect the preceding second of data. When opening a dataset, the inspector reads its recorded frames and labels. Editing the controls starts a fresh browser simulation. The plot uses the selected source-edge timestamps. Gaps show an invalid channel, lost packet or corrupt packet. The layout guides show the staggered targets on the otherwise unmarked surface.

```sh
bazel test //:twin-contract-test //:protocol-contract-test //:transport-contract-test //:decoder-simulation-contract-test
node twin/cli.mjs benchmark --out /tmp/twin-benchmark --seed 42
node twin/cli.mjs serve --dataset /tmp/twin-benchmark/held-out --port 8080
node twin/cli.mjs study --out /tmp/twin-study --seed 42
```

`benchmark` generates separate fitting, threshold-selection and held-out captures for one subject and mount. Fitting has five examples per physical position. Held-out has two, plus quiet and ordinary-motion negatives. The Rust bridge strictly audits each IKS3 capture, takes 16-frame windows ending within 12 ms after labelled contact, then calls `HandDecoder::calibrate_split`. For each fitted hand it feeds the full held-out stream to `CausalPipeline`. The held-out directory contains `decoder.json` with the decisions and their receipt times. The inspector clears these predictions when you generate a new session. The acting-finger diagnostic fits the personal ownership model on the fitting block, then scores individual held-out contact windows including reserved positions. On the staggered layout at seed 42, the ridge model correctly accepted 29/34 contacts on each hand. Both strict hand fits rejected an ambiguous threshold example (left index slot 3, right ring slot 0). [Recorded-participant ownership results](adaptive-model-training.md#personal-finger-ownership-on-recorded-contacts)

`study` uses the production keyboard eligibility rules and frozen surface training plan, with synthetic keyboard down/up events, display acknowledgments and neutral windows. It derives clocks and contact thresholds from the capture, runs calibration, and, if a model fits, generates the artifact-bound held-out surface plan and calls `validate_calibration`. Read `report.json` for admission or the first failed gate. Study folders retain the same frame, truth, wire and replay files as a generated session. All modes run offline without opening a device or injecting OS input.

## Recorded-session replay

Use continuous How We Type sentence recordings for training and evaluation. The arbitrary-text generator uses the revision 5 motion fit with the revision 7 key centers. The cycle library samples individual reaches and cannot recover the timing between them.

Build the motion fit and private session library in a Crabbox. Set PARTICIPANT to an ID from your licensed archive, then select a mount. Both the cache and the output directory belong outside the checkout.

```sh
export TWIN_MOCAP_DIR=/tmp/how-we-type
mkdir -p "$TWIN_MOCAP_DIR"
python3 twin/mocap/fetch.py "$TWIN_MOCAP_DIR/motion.zip"
python3 twin/mocap/fit.py "$TWIN_MOCAP_DIR/motion.zip" twin/mocap/motion-fit.json
python3 twin/mocap/build-sessions.py "$TWIN_MOCAP_DIR/motion.zip"
bazel build //:twin-bridge
node twin/cli.mjs replay-session --participant "$PARTICIPANT" --mount 1 --surface wood \
  --profile twin/profiles/lsm6ds3tr-c.json --out "$TWIN_MOCAP_DIR/replay"
```

The replay keeps the two hands on the same recorded clock across sentence boundaries. A keypress timestamp comes from the matched optical row. Release time is unknown. Replay looks up the recorded physical key by name. A matching finger gives the slot its canonical center. Recorded punctuation keeps its own reserved slot and emits no key. A press by a different finger stays negative and retains the observed symbol and actor. This matters for cross-hand B, left-thumb Space and the ordinary upper-right Backspace. The recorded marker coordinates and clock stay in the archive frame. A press without a hand annotation remains in the session metadata. The replay does not infer a correction's intended letter.

The session library stores the recorded clock, press annotations, filtered landmarks and optically quiet intervals. The builder hashes each participant file and hashes the resulting manifest. The CLI checks the selected participant files before replay. A five-frame binomial filter smooths each uninterrupted optical span. Both hands use the same recorded timestamps for interpolation. The thumb board uses T2 to T3, the other digit boards use the first two markers of the digit, and the dorsal board follows the wrist and knuckles. Finger roll is inferred from the link direction and world up. The mount seed perturbs the two in-plane board coordinates by up to 0.25 mm, the assembly drawing's reference-rectangle tolerance. The simulated die height uses the nominal finger radii and carrier stack.

Session replay derives acceleration and angular velocity from the optical landmarks alone. Annotations label the resulting stream. Revision 2 generated an additional modeled shock at the annotated time, scaled by the annotated finger's descent. On the six held-out participants, removing the shock changed sensor counts in 408,074 of 1,340,885 recorded hand frames. An occluded board or a gap longer than 8 ms withholds hand frames until the filters have had 100 ms of observed input. The event file retains presses in those gaps. The session metadata counts omitted frames per hand. Its `motionSource` object records the participant and source-library digest. The IKS3 acquisition manifest describes the virtual rig. [Controlled comparison and corrected scores](adaptive-model-training.md#corrected-recorded-session-results)

The markers were recorded at 240 Hz on a physical keyboard. Replay models the virtual proximal and dorsal boards, their placement and the electrical response. Each recording retains its assigned surface as metadata. How We Type contains no wearable IMU or passive-surface measurements. Credit Anna Maria Feit, Daryl Weir and Antti Oulasvirta, *How We Type: Movement Strategies and Performance in Everyday Typing*, CHI 2016. The source and derived recordings are for noncommercial research under CC BY-NC 4.0. [Dataset](https://doi.org/10.5281/zenodo.4047775)

## Realism ledger

No recording pairs this wearable with a person typing on a passive surface. The available validation measures optical typing motion and checks the sensor equations. It gives no estimate of real decoder accuracy.

| Component | Evidence and implementation | Remaining uncertainty and measurement needed |
| --- | --- | --- |
| Hand geometry | Per-participant, per-side median distances between adjacent digit markers, wrist midpoint to middle MCP, and index-to-little MCP span. One of 24 training participants lacks thumb-base markers, leaving 23 complete anatomies. | Marker separation includes soft tissue. Measure joint centers, dorsal skin height and package-center offsets on the wearer during flexion. |
| Full keystroke | Both generation and private replay use the same five optical phases. The fit pools simultaneous XYZ motion of five fingertips and the wrist. The acting digit starts in a measured posture and keeps its measured terminal height until its next reach. | The neighboring fingers return to a common layout. A smooth clearance constraint limits coupled motion near the desk. Neither the inter-tap hold nor the neutral sway of an idle wearer was measured on this rig. |
| Key mapping and timing | Replay requires a matching key, hand and acting finger. Free text samples correlated phase durations in native 240 Hz frames, with How We Type inter-key intervals and 136M rollover and error priors. A repeated finger compresses adjoining cycles when there is too little time for both. | The optically inferred low-height interval supplies dwell. The keypress timestamp identifies the event but cannot locate skin contact or key release. Timings under forced same-finger compression need separate validation. |
| Pulp and impact | The distal marker follows the measured depression within the near-bottom interval, bounded by one nominal pad stroke. The incident speed drives a separate surface transient using the exponential load ramp and relaxation modes at 4 ms, 70 ms and 1.4 s. [Pawluk and Howe](https://doi.org/10.1115/1.2835100) | The 1 mm optical contact tolerance, nominal pad stroke, relaxation weights and shock transmission remain assumptions. Measure force, marker position and board acceleration together. |
| Surface response | Wood, laminate, glass, metal and clothed lap each select a frequency, decay and gain. These are five uncalibrated scenarios. The viscoelastic study measures tissue response against a probe. It does not specify the impedance of these surfaces. | Material name cannot determine driving-point impedance. Measure force and acceleration from the same tap at the same point on each target, with actual thickness, supports and fabric tension. Fit the frequency response and repeat at other points. |
| Strap, carrier and pigtail | Proximal mount with distal +X and dorsal +Z. The 25.3 × 17.8 mm board weighs 1.7 g. Nominal offsets include 0.8 mm PETG, 1 mm EVA and 1 mm nylon spacing. The model rotates the offset with mount slip and wobble. [Assembly](rev-a-assembly-baseline.md) | Board midpoint, die height, EVA compression, strap preload, carrier mode, angular play and drift are unmeasured. Five bundled 26 AWG conductors and the service loop can apply torque. Cable torque is omitted and its negligibility is unverified. Track carrier and bone markers during taps with the cable supported and unsupported. Repeat after re-donning and at session end. |
| IMU kinematics | Differentiate board-center position and orientation including the rotating lever arm, subtract world gravity and project into board axes. Four internal ticks per conversion integrate the filter before decimation. | Optical markers at 240 Hz cannot observe all high-frequency shock or identify motion of the die within its carrier. Sweep a reference IMU and laser vibrometer against the mounted board. |
| Rev-A electronics | The firmware boot image configures 208 Hz, ±4 g, ±1000 °/s. With reset filter selection, AN5130 specifies 400 Hz analog XL, 104 Hz digital XL LPF1, bypassed XL LPF2, bypassed gyro LPF1 and 67 Hz overall gyro bandwidth. The twin approximates each active corner with a discrete pole. Noise enters before filtering at the datasheet density. Nominal sensitivities, initial offsets and thermal coefficients come from Table 3. Output clips and rounds to signed counts. [AN5130, Tables 8–11](https://www.st.com/resource/en/application_note/an5130-lsm6ds3trc-alwayson-3d-accelerometer-and-3d-gyroscope-stmicroelectronics.pdf) · [Datasheet](https://www.st.com/resource/en/datasheet/lsm6ds3tr-c.pdf) | The chip's coefficients, internal sample rate, phase and alias rejection remain unknown. The ±180 ppm oscillator spread, uniform device draws and warming curve are scenarios. Record DRDY against a reference clock, sine sweeps, six-face gravity poses and turntable sweeps at multiple temperatures. |
| Long-term noise and alternatives | Nominal profiles apply published noise densities and sensitivities. Optional sensitivity error, cross-axis, nonlinearity, bias random walk and correlated drift allow measured coefficients to be supplied. Unmeasured coefficients default to zero. The proposed replacement parts have no commissioned firmware register image. [Hardware tiers and sources](../research/hardware-tiers.md) | Zero coefficients omit unknown effects. Allan deviation of stationary white noise tests only the simulator. Measure several hours of temperature-logged static data per board and axis, fit drift versus averaging time and measure the alternate boards at their chosen register settings. |
| Ordinary motion and mistakes | Non-contact negatives use a prescribed wrist excursion. Error and dwell rates draw on aggregate keyboard studies. | Daily activity and accidental contact are unrepresented. Collect unprompted movements, resting hands, corrections and remounts under the intended operating conditions. |

### Reproduce the human-motion fit

Feit, Weir and Oulasvirta recorded 30 participants typing sentences, with 52 optical markers across both hands at 240 Hz. The motion archive is 981,077,704 bytes. Zenodo lists CC BY-NC 4.0 and the README requests attribution for noncommercial research. Keep the ZIP and private recorded-reach output outside the checkout. The locally generated motion fit contains median anthropometrics, pooled phase profiles and summary statistics. The raw marker sequences stay in scratch storage. Archive SHA-256 is `fd512974de6852ccedb2c18b25601936283fe307e5d4c7041a9fee9430633881`. [Dataset and file metadata](https://zenodo.org/records/4047775) · [Feit, Weir and Oulasvirta, CHI 2016](https://doi.org/10.1145/2858036.2858233)

Run in a Crabbox with Python, NumPy, pandas, Node and the built twin bridge. The fitter verifies the publisher's MD5 before parsing. It interprets X/Z/Y optical coordinates in metres as right/forward/up in millimetres, samples link distances every 24 frames and uses sorted participant IDs for a fixed six-person holdout.

```sh
python3 twin/mocap/fetch.py /tmp/motion.zip
python3 twin/mocap/fit.py /tmp/motion.zip /tmp/motion-fit.json
cp /tmp/motion-fit.json twin/mocap/motion-fit.json
node twin/mocap/validate.mjs
node twin/mocap/validate.mjs --markers | python3 twin/mocap/ownership.py
python3 twin/mocap/ownership.py --archive /tmp/motion.zip
python3 twin/mocap/replay.py /tmp/motion.zip "$PARTICIPANT" /tmp/reaches.json --count 6
node twin/cli.mjs generate --recording /tmp/reaches.json --out /tmp/private-replay
node twin/cli.mjs serve --dataset /tmp/private-replay
```

### Revision 5 cycle fit and held-out checks

The split uses 24 participants for fitting and six for comparison. The segmenter filters all marker coordinates at 240 Hz with a five-sample binomial kernel (about 31 Hz at half power). It searches for the low point within eight frames of the keypress, then takes the contiguous interval within 1 mm of that low point as the contact proxy. The pre- and post-contact peaks bound descent and lift. The preceding and following troughs bound preparation and return. A second crossing of the near-bottom region bounds the peak search, preventing a later lift from being spliced onto the current one. The outer search ends at 72 frames or halfway to another press by the same digit. Each of the five phases needs at least four and at most 60 frame intervals, finite marker coordinates and a continuous clock. This selects complete, optically resolvable cycles from sentence typing.

The fitter groups cycles by hand, digit, phase duration and RMS speed. It samples joint durations from training cycles. For each side of contact it averages the displacements of three neighboring training strokes, selected by timing, speed, acceleration and acting-tip shape. All five fingertips and the wrist share the same clock. Paths keep millimetres and optical frame counts, avoiding separate estimates of normalized height and time. For the acting digit, a sine series describes deviation from each phase's straight endpoint-to-endpoint displacement. The fitter uses the pooled coefficient signs and estimates coefficient power across the neighbors. It selects the amount of curvature restoration using training RMS speed and acceleration after the optical filter. Restoration and compensation for the filter stop at 31 Hz. Shape-preserving cubic interpolation supplies subframe poses. The acting fingertip keeps its observed terminal height into the next reach. The layout fixes horizontal key positions. When a key lies outside a digit's reach on the recorded palm path, the model extends the distal joint and applies the smallest common palm translation needed to reach the surface along the approach envelope. The fit does not observe how long a typist would hold still between prompted taps.

Validation samples 500 isolated taps per hand and digit using the generated schedule, articulated joints and all assigned slots. Both measured and simulated distal-marker heights pass through the same optical filter and two-frame derivative operator. The reported values are the 10th, 50th and 90th percentiles of per-tap RMS vertical speed and acceleration. A 400-draw participant bootstrap samples the training cohort with replacement, matching the number of contributing held-out people in each hand/digit cell. Cohort bands are pointwise central 95% intervals. Right thumb has 48 held-out cycles from one participant. A broad interval there provides little evidence about generalization. The six comparison participants also appeared in earlier revision audits. An independent replication would require new participants.

The height check measures the acting marker at the initial rest, pre-contact apex, maximum contact depression, post-contact apex and terminal rest, respectively. Non-acting coupling uses the signed least-squares gain of each other fingertip's vertical velocity against the acting fingertip over simultaneous samples. The evidence file also contains signed vertical displacement. Its per-phase counts distinguish a sampled skin-plane intersection from the separate sensor-based detector. Optical markers cannot resolve the impact transient. [Per-hand, per-digit validation output](../../twin/mocap/cycle-validation.ndjson)

The selection yielded **9,272 training and 2,422 held-out cycles**. All 5,000 simulated taps had exactly one connected contact interval on the acting digit at 960 Hz. Every sampled interval agreed with labelled onset and release. No non-acting fingertip reached the plane at the 240 Hz check. The contract test also covers same-hand rollover. Sustained idle motion remains unvalidated.

For speed, acceleration, duration and height, each entry gives two counts out of ten hand/digit combinations. The first counts synthetic medians within ±10% of the held-out median. The second counts comparisons where all three synthetic and all three held-out quantiles fell inside their corresponding training bands. Coupling counts use the band criterion across four neighboring digits for each of the ten combinations.

| Phase | Speed (median, bands) | Acceleration (median, bands) | Duration (median, bands) | Height (median, bands) | Coupling gains in band |
| --- | --- | --- | --- | --- | --- |
| Preparation | 4/10, 10/10 | 4/10, 8/10 | 6/10, 8/10 | 5/10, 10/10 | 20/40 |
| Descent | 6/10, 10/10 | 5/10, 10/10 | 2/10, 7/10 | 4/10, 10/10 | 24/40 |
| Contact | 8/10, 8/10 | 5/10, 9/10 | 3/10, 6/10 | 10/10, 4/10 | 32/40 |
| Release | 8/10, 8/10 | 2/10, 5/10 | 9/10, 10/10 | 7/10, 8/10 | 24/40 |
| Return | 6/10, 10/10 | 4/10, 9/10 | 4/10, 9/10 | 4/10, 6/10 | 20/40 |

Signed median errors below are relative to the held-out participants. Each pair gives RMS vertical speed and acceleration. Values are rounded for presentation. The gate counts above use unrounded relative errors.

| Hand and acting digit | Preparation | Descent | Contact | Release | Return |
| --- | --- | --- | --- | --- | --- |
| Left thumb | +15% / -16% | +5% / -13% | -8% / -13% | +8% / -4% | -22% / -23% |
| Right thumb | -23% / -51% | +0% / -10% | -15% / -13% | -8% / -34% | -19% / -34% |
| Left index | +1% / +4% | +19% / +18% | -4% / -2% | +4% / -14% | +9% / -5% |
| Right index | +15% / -9% | +16% / +17% | -2% / -2% | -2% / -8% | +3% / -6% |
| Left middle | +13% / +2% | +7% / +11% | -7% / -9% | -8% / -22% | +9% / -5% |
| Right middle | -15% / -22% | +3% / -1% | +5% / +14% | -2% / -21% | +1% / +18% |
| Left ring | 0% / -12% | -1% / -4% | -5% / -12% | -5% / -17% | +3% / +12% |
| Right ring | +1% / -14% | +5% / +8% | +3% / 0% | -23% / -31% | -8% / -3% |
| Left pinky | -10% / -34% | +14% / +1% | -10% / -20% | -15% / -31% | -22% / -35% |
| Right pinky | +7% / -9% | +21% / -3% | +4% / +9% | +3% / -15% | +12% / +23% |

All ten descent comparisons passed the speed and acceleration quantile-band check. Five descent acceleration medians met the tighter ±10% criterion. Release acceleration met it in only two combinations. Even among the four release combinations whose measured training and held-out acceleration medians were within 10% of each other, only one generated median passed. The gap includes a modeling error. Pooling still removes some curvature and the fixed layout changes optical displacements. Variation between participants also limits agreement. Revision 4 used censored descents and a different filtering protocol, so its percentage errors do not form a paired estimate of improvement on these full cycles.

### Matched ownership differential and rejected revision 6

**Historical energy-rule result.** On recorded human typing motion, the peak-energy rule selected the labelled digit on **977 of 1,245 windows (78.5%)**. These six held-out participants typed on physical keyboards. The input to the rule came from 240 Hz optical markers, virtual boards on the recorded segments, simulated electronics, production firmware and host receipt-time windowing. The study did not record wearable IMU signals, strap dynamics or taps on this project’s passive surface. Its raw peak winner gives the historical confusion matrix below. The newer personal ownership rule has a separate comparison on all eligible keypresses from the continuous recordings. [Personal finger ownership on recorded contacts](adaptive-model-training.md#personal-finger-ownership-on-recorded-contacts)

| Labelled digit, both hands | Thumb won | Index won | Middle won | Ring won | Little won | Correct / scored |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Thumb | 46 | 1 | 1 | 0 | 0 | 46/48 |
| Index | 16 | 401 | 69 | 57 | 34 | 401/577 |
| Middle | 3 | 32 | 328 | 11 | 14 | 328/388 |
| Ring | 1 | 7 | 2 | 152 | 19 | 152/181 |
| Little | 0 | 1 | 0 | 0 | 50 | 50/51 |

Each row uses only exact hand, digit and key matches. All thumb examples here come from the right hand and all little-finger examples from the left. The hand-specific counts are in the [layer report](../../twin/mocap/ownership-layers.ndjson).

The first observed discrepancy is already in fingertip motion. In 1,245 held-out cycles the labelled fingertip had the largest peak dorsal-relative acceleration in 1,119 recordings and 978 generated reaches. The paired difference was −11.3 percentage points. Its 95% whole-participant bootstrap interval was −18.8 to −6.6 points. Replaying each cycle's measured fingertip and wrist paths through revision 5 restored 1,102 fingertip wins. With those same paths, reconstructing the proximal boards from the articulated hand still lost 258 optical-board wins relative to mounting on the recorded segments (757 versus 1,015). The matched training recordings credited the fingertip on 4,253/5,409 cycles (78.6%), almost exactly the generated 78.6%. Weighting training rates by the held-out hand/digit mix gives 77.9%. The six held-out people had clearer fingertip ownership than the fitting cohort. The measured-path comparison isolates an additional loss in the conversion from fingertip positions to board poses.

The comparison uses the 24/6 training/held-out split. It retains complete five-phase cycles with the labelled key, hand and acting digit in the production layout, finite markers and an uninterrupted window. This gives 5,409 training windows and 1,245 held-out windows. No held-out left-thumb or right-little-finger cycle has an exact layout match. The left-thumb recordings used Space. The right-little-finger recordings used the Finnish layout's ä, ö and right Shift. Those two rows have zero support. The training cohort includes all 24 people and the comparison includes all six. The participant, key and window pair the two recording-based arms. The independent generator draws one stroke for that key, hand and digit, with subject 7 and mount 1 as in the sweep.

| Measurement | Recording | Revision 5, measured-path replay | Revision 5, generated | Revision 6 candidate, generated |
| --- | ---: | ---: | ---: | ---: |
| Fingertip acceleration in world axes, relative to wrist | 1,119 | 1,102 | 978 | 953 |
| Segment-center acceleration in world axes, relative to dorsal midpoint | 1,038 | 982 | 906 | 443 |
| Mounted board at optical bandwidth | 1,015 | 757 | 905 | 650 |
| Ideal mounted IMU at its native modeled bandwidth | 1,015 | 723 | 744 | 527 |
| Sensor conversions after electronics | 999 | 791 | 596 | 566 |
| Firmware aggregates, device-time window | 980 | 797 | 622 | 582 |
| Firmware aggregates, host receipt-time window | 977 | 798 | 622 | 579 |

Each entry is the number of correct winners out of 1,245. The decision takes the largest squared finger-minus-dorsal norm observed in 16 samples. The optical proxies use three acceleration components. The IMU stages use all six axes in Rev-A counts or count-equivalent units, with unbounded values at the ideal stage. All arms end the decision window 12 ms after the optical contact proxy. Before aggregation, the grid is 200 Hz relative to that endpoint. The conversion stage selects the latest conversion from each independently clocked sensor. The last two stages use the actual 16 selected firmware frames according to their device and receipt times. Equal diagonal totals can conceal changes in off-diagonal cells.

For the recording arm the same virtual carrier offsets and rotations as the generated hand place the die 48% along each marked phalanx and above the dorsal midpoint. The longitudinal segment direction and world up fix the inferred finger roll, matching the simulator's mounting convention. Knuckles and wrist define the dorsal basis. A five-tap binomial position filter precedes the 240 Hz central differences. Specific force includes gravity and the rotating lever arm. The optical recordings resolve neither skin-carrier motion nor the impact spectrum above their passband. Recording columns after ideal IMU replay those virtual signals through the real modeled electronics and firmware. They represent predictions from recorded landmarks.

The full 5 × 5 counts are split by hand, revision, source and stage in the evidence file. Matrix rows name the acting digit and columns the winning digit, both in thumb, index, middle, ring, little order. Each supported layer A/B row includes pointwise 95% bands from 2,000 resamples of whole training participants, drawing as many people as contributed to that held-out hand/digit. A separate paired interval resamples the six held-out participants jointly across both hands. On the native ideal comparison the generated hand trails the recording by 21.8 points (95% interval −31.6 to −6.1). The gate also has sampling limits. The held-out recordings themselves place 32/40 fingertip cells and 35/40 optical-board cells inside the training bands. [Full confusion matrices and intervals](../../twin/mocap/ownership-layers.ndjson)

The earlier 27/488 and 11/599 figures count a particular competing finger on censored pre-contact windows. The former uses baseline subtraction and the latter uses the production peak ranking. The corresponding baseline-subtracted right-thumb count was 24/599. The new table compares all five winners on contact-relative windows.

**Mechanical and sampling controls.** Each control starts from the same pose or labelled optical cycle.

| Control | Correct / 1,245 | What changed |
| --- | ---: | --- |
| Native revision-5 ideal | 744 | Full six-axis simulated signal |
| Remove impact acceleration | 748 | Retain strap dynamics and board offsets |
| Rigid carrier without impact or wobble | 750 | Retain installation angles and slow drift |
| Remove the rotating mount offset | 756 | Retain surface load |
| Remove gravity before projection | 833 | Test orientation-induced relative acceleration |
| Remove dorsal subtraction | 866 | Test the influence of the common reference |
| Clip the ideal at configured full scale | 742 | 271/358,560 accelerometer components and 143/358,560 gyro components exceeded range |
| Substitute the wearer's link lengths in recorded forward kinematics | 1,011 | Compare to 1,015 at optical board bandwidth |
| Feed revision-5 optical-board reconstruction through electronics and firmware | 939 | Compare to 622 at host receipt with the native subframe derivatives |

The last control uses both the optical observation bandwidth and its rigid-board reconstruction. It measures the effect of replacing that input while holding the sensor chain, firmware and window rule fixed. It cannot identify a physical accelerometer cutoff. The thumb is especially sensitive to pose reconstruction because its board rides on the second link. On right-ring cycles, the optical thumb won 1/143 recordings and 20/143 replays of the measured paths. Assigning the same fingertip position does not specify the metacarpal position, proximal orientation or gravity projection. The link-length control retains the recorded directions and changes only the wearer's lengths. [Matched-cycle extraction](../../twin/mocap/matched-cycles.py) · [Layer comparison](../../twin/mocap/layers.mjs) · [Mechanical controls](../../twin/mocap/mechanics.mjs)

**Candidate disposition.** The tested revision-6 candidate retained the fitted vertical phase profiles. It pooled whole-stroke horizontal paths and bone directions on one smooth clock, used donor resting geometry, and solved the remaining two links subject to the fingertip constraint. This addressed velocity discontinuities at phase joins and replaced the fixed distal-bend assumption. Every one of 5,000 isolated taps still had exactly one connected contact interval, with zero early, late, missed or passive contacts at the validation sample rates. Every passing revision-5 phase band check continued to pass. The Bazel twin contract passed. The optical board, ideal board and receipt-time ownership gates failed. Revision 5 supplied the retained motion fit. The sweep identifies the eleven rejected runs with a separate status field. The tested candidate fit has SHA-256 `fc533923d098b055fff7180ee5c239ae68eaf6663f3d86d8a53e486ed1091071`.

A further kinematic experiment fitted wrist-relative knuckles and all three segment directions. On one held-out left-index tap, substituting the solved thumb board origin increased its peak relative segment acceleration from 0.56 g to 8.99 g despite keeping the recorded direction. The same-direction thumb can occupy different positions because its metacarpal moves the board center. Preserving the free thumb's metacarpal as well as its proximal phalanx raised segment ownership from 439 to 1,064/1,245 and host ownership from 544 to 808/1,245 compared with the otherwise identical solver. Native ideal IMU ownership still had only 27/40 cells in the training bands. All 5,000 contacts passed the geometry check, but 44 previously passing phase-band checks failed, including return-phase acceleration for both thumbs. This experiment failed before the release sweep. Its improved aggregate ownership cannot qualify the model.

| Outcome, seed 42 and seeds 1–10 | Revision 3 | Revision 4 | Revision 5 | Revision 6 candidate |
| --- | ---: | ---: | ---: | ---: |
| Thumb | 88/88 | 88/88 | 64/88 | 63/88 |
| Index | 264/264 | 227/264 | 163/264 | 94/264 |
| Middle | 132/132 | 98/132 | 62/132 | 46/132 |
| Ring | 123/132 | 105/132 | 50/132 | 44/132 |
| Little | 132/132 | 111/132 | 85/132 | 53/132 |
| All ownership | 739/748 | 629/748 | 424/748 | 300/748 |
| Fitted hands | 11/22 | 0/22 | 0/22 | 0/22 |
| Exact keys across all labels | 273/616 | 0/616 | 0/616 | 0/616 |
| Production calibration completed | 0/11 | 0/11 | 0/11 | 0/11 |

The revision-3 fits emitted 273 correct keys out of 352 scored on fitted hands. Later revisions had no fitted-hand denominator. Revisions 3–5 use the retained paired sweeps. The candidate reran both public CLI workflows for all eleven seeds. These results establish a simulator discrepancy and leave physical decoder performance unresolved. [Per-seed production and diagnostic reports](../../twin/mocap/ownership-sweep.ndjson)

To reproduce the current staged comparison inside a Crabbox, use the verified motion archive and a built twin bridge. The gzip stream contains private markers and belongs in scratch storage outside the checkout. The outputs from the last two commands contain counts or winning digit indices.

```sh
set -o pipefail
python3 twin/mocap/matched-cycles.py /tmp/motion.zip | gzip -1 > /tmp/matched-cycles.ndjson.gz
gzip -dc /tmp/matched-cycles.ndjson.gz | node twin/mocap/layers.mjs | python3 twin/mocap/layer-report.py --revision 5
gzip -dc /tmp/matched-cycles.ndjson.gz | node twin/mocap/mechanics.mjs > /tmp/mechanics.ndjson
```

### Recorded-segment motion library trial

The library contains **8,844 complete cycles from 23 training participants**. It uses the same 24-person training split and six-person held-out split as revision 5. Each cycle needs a complete thumb base, all five marker chains and a wrist midpoint on the same 240 Hz clock. Each record retains the five phase durations, acting finger, key, preceding key and finger, inter-key interval and the pre-contact frames used to warm the filters. The builder translates the positions to the acting fingertip at contact and stores millimetres as little-endian float32 values.

Build the library in a Crabbox with NumPy and pandas installed. Use a fresh cache directory outside the checkout. The builder checks the archive against Zenodo's published MD5 before reading the training participants.

```sh
export TWIN_MOCAP_DIR="$(mktemp -d)"
python3 twin/mocap/fetch.py "$TWIN_MOCAP_DIR/motion.zip"
python3 twin/mocap/build-library.py "$TWIN_MOCAP_DIR/motion.zip"
```

The output is `cycles-v1.ndjson.gz`, about 256 MiB. The uncompressed stream has SHA-256 `f6ab202302012283cc0b781e0cf2351645daa3aaed09ae4612a731a038384c28`. The archive README permits noncommercial research with attribution. The publisher identifies the work as CC BY-NC 4.0. Section 2(a)(1)(B) grants permission to produce, reproduce and share adaptations for noncommercial purposes, subject to the attribution and modification notices in section 3. The trial keeps both the archive and the derived library in the local cache. Source data by Anna Maria Feit, Daryl Weir and Antti Oulasvirta, *How We Type: Movement Strategies and Performance in Everyday Typing*, CHI 2016. [Dataset](https://zenodo.org/records/4047775) · [License text](https://creativecommons.org/licenses/by-nc/4.0/legalcode.en) · [Paper](https://doi.org/10.1145/2858036.2858233)

The candidate sampled complete same-hand, same-finger training clips. Selection favored nearby layout positions, matching previous keys and fingers, and similar inter-key intervals. It scaled each link from its measured direction, aligned the hand to the target, and mounted each finger board on the resulting segment. It blended whole-hand landmark positions between successive taps and evaluated the carrier orientation from the blended segments. The electronics received native-rate optical derivatives and a separate contact transient.

With unrestricted selection, the first trial produced 140,935 passive fingertip contact samples in 5,000 isolated taps. The second trial excluded clips whose retargeted passive fingertips came within 0.3 mm of the plane at unit hand size. It bounded pad compression during the optically defined dwell. All 5,000 isolated taps then passed the contact checks, but 76 of the 1,929 previously passing phase-quantile checks failed. These included nine velocity and eight acceleration checks. Overlapping taps also failed. In the W/A/W contract, the ring fingertip was 6.0 mm above the plane while its key was still held.

The candidate scored **904/1,245** on the matched host windows. It placed **29/40** supported confusion cells in the training participant bands. The recordings placed **36/40** in those same bands. Replaying the selected donors without retargeting or contact edits gave **1,029/1,245**. The paired 95% whole-participant interval for the candidate minus recording score was −16.3 to +8.2 percentage points. The aggregate interval includes zero, but it hides the off-diagonal errors. For example, the right thumb won 21/143 generated right-ring taps and 1/143 recorded taps.

On free text from eight simulated typists, the held-out recordings' within-cycle 99th percentile board-center acceleration was 9.46 m/s² across 833,562 board samples. At 240 Hz, 5,662/14,472 stitch endpoint samples exceeded that threshold. The worst acceleration anywhere in the transitions was 3,780 m/s². The transition could collapse to a single optical frame when contacts overlapped. Independent single-key clips could each satisfy the contact test yet require incompatible hand poses during that overlap.

The two-tap comparison used the 402 held-out events with a preceding key on the same hand that also matched the layout and labelled digit. It used the recorded inter-press interval as the spacing between optical contact proxies. The recordings scored **313/402**, while the stitched candidate scored **165/402**. Across 512 seeded typists and 75,670 free-text intervals, the mean typist IKI was 231.64 ms and the between-typist standard deviation was 107.04 ms. The Aalto reference values are 238.66 and 111.60 ms. No equivalence margin was specified for those summaries.

| Outcome across seeds 42 and 1–10 | Revision 3 | Revision 5 | Earlier revision 6 fit | Revision 6 recorded library |
| --- | ---: | ---: | ---: | ---: |
| Thumb ownership | 88/88 | 64/88 | 63/88 | 57/88 |
| Index ownership | 264/264 | 163/264 | 94/264 | 191/264 |
| Middle ownership | 132/132 | 62/132 | 46/132 | 93/132 |
| Ring ownership | 123/132 | 50/132 | 44/132 | 89/132 |
| Little ownership | 132/132 | 85/132 | 53/132 | 87/132 |
| All ownership | 739/748 | 424/748 | 300/748 | 517/748 |
| Fitted hands | 11/22 | 0/22 | 0/22 | 0/22 |
| Exact keys across all labels | 273/616 | 0/616 | 0/616 | 0/616 |
| Production calibrations completed | 0/11 | 0/11 | 0/11 | 0/11 |

The recorded-library column reruns both public CLI workflows for every seed. Earlier columns use their paired historical sweeps. The candidate passed 13/16 Bazel contract cases. The three failures covered same-hand rollover geometry, a missing rollover in the seeded free-text scenario, and the retired fingertip-path replay fixture. The revision 5 contract passed all 16. In a Chromium replay of the candidate’s seed-42 “hello world” capture, the viewer loaded 3,512 aggregates, displayed the ten source participants and advanced the time cursor. The CLI and viewer retained the revision 5 motion fit. [Library trial evidence](../../twin/mocap/recorded-library-trial.ndjson)

### Historical descent comparison for revisions 3 and 4

The participant split contains 28,872 training descents and 6,959 held-out descents. To isolate the source of the acceleration loss, a paired ablation fit the revision-3 cubic to each held-out tip trace using that stroke's own height and duration. Thus the comparison excludes changes in participant, anatomy, binning and contact mechanics. At 240 Hz the recorded versus cubic median RMS accelerations (mm/s²) were 7,209/2,829 for thumb, 9,527/3,862 for index, 8,894/3,278 for middle, 8,949/2,976 for ring and 7,344/2,008 for little. The single cubic removed much of the change in velocity within each descent. Recording noise contributes to the one-frame differences. Widening the difference interval to 8.33 ms still leaves the cubic 55% to 68% below the recorded median. These differences use only samples within the censored descent. Neither calculation needs a modeled impact.

The table compares the 10th, 50th and 90th percentiles of per-stroke RMS vertical speed and acceleration. Both sides use 240 Hz positions and the same two-frame difference operator. Speed is the height change divided by 8.33 ms. Acceleration is the difference between consecutive, non-overlapping 8.33 ms slopes divided by 8.33 ms, evaluated at every possible starting sample. This operator attenuates high frequencies. The revision-4 validator also measured the raw one-frame differences. Synthetic measurements use the articulated skin tip in 1,000 isolated strokes per digit with training anatomies and unit hand size. Each simulated hand receives the weight it had in that digit’s held-out sample. The before and after columns use the same seeds and layout.

| Digit | Recorded speed (mm/s) | Before | After | Recorded acceleration (mm/s²) | Before | After |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Thumb | 86 / 156 / 243 | 122 / 126 / 220 | 57 / 142 / 307 | 3,263 / 5,968 / 10,279 | 2,455 / 2,698 / 6,563 | 3,568 / 6,620 / 11,521 |
| Index | 75 / 176 / 358 | 120 / 180 / 236 | 92 / 204 / 361 | 3,722 / 8,304 / 17,924 | 2,235 / 4,947 / 8,539 | 4,989 / 10,417 / 18,737 |
| Middle | 64 / 165 / 357 | 118 / 176 / 227 | 79 / 195 / 337 | 3,712 / 7,660 / 15,756 | 1,934 / 4,787 / 8,673 | 4,703 / 10,447 / 18,644 |
| Ring | 66 / 161 / 293 | 101 / 138 / 199 | 72 / 166 / 322 | 3,644 / 7,666 / 15,024 | 1,785 / 3,105 / 7,012 | 4,802 / 9,610 / 17,758 |
| Little | 39 / 107 / 233 | 78 / 120 / 190 | 40 / 141 / 304 | 2,772 / 5,814 / 12,759 | 1,325 / 2,588 / 7,219 | 2,971 / 7,192 / 16,602 |

The revised model restores much of the observed spread in speed and acceleration. Its median acceleration now exceeds the six-person holdout by 11% to 36%. Its largest median speed error is little finger, at 141 versus 107 mm/s. The corresponding training data have a median little-finger speed of 137 mm/s and a median middle-finger acceleration of 9,838 mm/s². The model’s fit and bin selection use training participants only.

In 1,000 draws of six contributing training participants with replacement per digit (seed 4271), both the recorded and synthetic 10th, 50th and 90th percentiles fell inside all 30 pointwise central 95% ranges for speed and acceleration. Each draw includes all of the selected participants’ strokes. The ranges describe person-to-person variation. They support population-level agreement at this resolution while leaving sizeable errors for a specific cohort, especially little-finger speed.

As a separate shape check, choosing a training curve by nearest log duration and height and applying each held-out stroke’s measured duration and drop yielded median speeds of 165, 185, 171, 165 and 103 mm/s in digit order. Median accelerations were 8,021, 9,671, 8,825, 8,950 and 5,931 mm/s². Matching duration and drop explains much of the speed error, while thumb curvature still differs.

### Recorded acting-finger ownership and the revision 3/4 comparison

The 240 Hz recordings have segment markers and key labels. To estimate a Rev-A board signal, the audit places each board at the midpoint of its marked proximal phalanx (thumb markers 2–3, other fingers 1–2) and the dorsal board between wrist and middle knuckle. The wrist-to-knuckle direction and transverse knuckle span define the palm plane. Each board's +X points along its segment and its inferred +Z follows the palm normal projected perpendicular to +X. A five-tap binomial position filter has a −3 dB corner near 31 Hz. The audit differentiates midpoint and axes, adds gravity, projects acceleration and angular velocity into the respective board frames, and uses the Rev-A count scales and ranges. It interpolates onto a common 200 Hz grid. Its final 16 samples span 75 ms and end three optical frames before the local minimum tip height. The centered derivative/filter can use marker positions as late as that minimum. The archive has no carrier twist, skin slip, die motion, passive-surface impact or synchronized first-touch observation. [Dataset](https://zenodo.org/records/4047775) · [Board placement and axes](rev-a-assembly-baseline.md) · [Reconstruction](../../twin/mocap/ownership.py)

At the revision evaluated here, calibration picked the finger with the largest squared six-axis finger-minus-dorsal norm anywhere in the window. Runtime decoding also required a 1.5 strongest-to-runner-up energy ratio. Calibration’s separate first-contact detector subtracts the first relative vector in its window before measuring its peak and applies a neutral-derived threshold, debounce and rearm. The optical comparison below evaluates both rankings on identical labelled windows. The recordings lack the rig's neutral block and cue schedule needed to replay the first-contact state machine. [Ownership and runtime decoding](../../src/decoder.rs) · [Causal contact matching](../../src/calibration_capture.rs)

| Acting digit | Windows | Wrong peak winner | Wrong winner after baseline subtraction | Peak ratio below 1.5 |
| --- | ---: | ---: | ---: | ---: |
| Thumb | 405 | 108 | 46 | 148 |
| Index | 2,788 | 384 | 533 | 595 |
| Middle | 1,966 | 625 | 816 | 948 |
| Ring | 1,031 | 229 | 208 | 377 |
| Little | 769 | 103 | 93 | 192 |
| All | 6,959 | 1,449 (20.8%) | 1,696 (24.4%) | 2,260 (32.5%) |

In the next table, drop is the neighbor’s vertical tip displacement divided by the acting tip’s drop. The wrist-relative column first subtracts wrist translation from the numerator. Both columns give median ratios. The last two columns count how often the named neighbor wins the optical board reconstruction.

| Acting digit → neighbor | Data | World drop ratio | Wrist-relative ratio | Peak wins | Baseline-subtracted wins |
| --- | --- | ---: | ---: | ---: | ---: |
| Left little → ring | Recording | 0.106 | 0.228 | 6/488 | 27/488 |
| | Revision 3 | 0.073 | 0.106 | 0/501 | 0/501 |
| | Revision 4 | 0.356 | 0.401 | 0/501 | 0/501 |
| Right ring → thumb | Recording | 0.077 | 0.089 | 11/599 | 24/599 |
| | Revision 3 | 0.217 | 0.235 | 42/499 | 0/499 |
| | Revision 4 | 0.139 | 0.159 | 22/499 | 0/499 |

The training recordings contained 1,696 left-little descents with median ring drop ratio 0.339 and 2,355 right-ring descents with median thumb drop ratio 0.156. Across contributing training participants the 10th to 90th percentiles of individual medians were 0.063 to 0.688 and −0.037 to 0.522 respectively. Revision 4’s fingertip ratios are close to the training medians. Those ratios alone do not determine the winning proximal board.

**Left little finger.** The original seed-42 A cue triggered ring at 86.852323 s, 117.7 ms before the labelled contact. Only 8.2 ms of the twin’s prescribed 30 ms preparation had elapsed. The ring’s squared dynamic energy reached 1,141,418 and the little finger’s reached 668,948. This event came from preparation before the fitted descent. The recordings demonstrate a separate, plausible risk during descent: ring won 6 of the 180 baseline-subtracted A-key windows and 1 of the peak windows. Moving the endpoint 12.5 ms earlier for all 488 left-little descents gave 25 baseline-subtracted and 3 peak ring wins. The simulated ring can travel farther than the recorded ring while its reconstructed proximal board still loses the endpoint comparison.

**Right ring finger.** At 7.860 s in the original seed-42 fitting capture, the thumb’s pre-preparation norm was already 4,837 counts. The thumb peaked at 5,425 and ring at 5,265. The three thumb gyro differences at peak were −46, −14 and 16 counts. That 1.06 squared-energy ratio rejected the calibration example and would fall below the runtime ambiguity threshold. Subtracting the first frame’s relative vector made ring the winner in both failing fitting windows.

Human thumb wins also occur. Among 130 recorded L-key presses, thumb won 2 peak windows and 13 baseline-subtracted windows. Moving the endpoint 12.5 ms earlier on all 599 recorded right-ring descents yielded 14 and 32 thumb wins. Revision 3 exaggerated peak-thumb wins and produced them with comparatively little thumb movement. The median winning thumb norm was 5,435 counts in the simulated optical comparison versus 14,445 in the recording reconstruction. The corresponding median peak gyro differences were 215 versus 7,826 counts.

Across all digits the peak ranking was wrong on 150/5,000 isolated simulated windows before the change and 204/5,000 after, compared with 1,449/6,959 recorded windows. Free sentence typing, the target mix, mounting and optical bandwidth limit comparisons with isolated simulated taps. Actual wearable error rates require paired IMU and contact measurements.

Median inter-key intervals in the six held-out participants' keylogs were 125, 155 and 186 ms for other hand, same hand/different finger, and same finger. The generated pangram over 100 subject seeds gave 129, 157 and 189 ms. The original timing priors include those six participants, so this timing comparison is descriptive.

In a 600-second simulated stationary Rev-A record, 10 Hz PSD was 1.03 × 10⁻⁸ g²/Hz and 3.26 × 10⁻⁵ (°/s)²/Hz. One-second Allan deviations were 74.1 µg and 0.00420 °/s. The corresponding unit test compares these values with the aliased filter/noise model, including quantization. All 14 revision-4 twin tests passed in an arm64 Crabbox using the production Rust bridge and firmware WASM. A six-reach replay produced 956 aggregates, one bounded repeat and zero invalid channels or overrun frames. With the sweep’s subject and mount, all 34 targets reached the labelled contact point at 80%, 100% and 125% hand size in each of the 11 seeds.

Before the firmware scheduling change, the seed-42 motion benchmark fitted the left hand and recognized 27/32 labelled left keys. Right-hand calibration failed because the thumb dominated a ring-finger window. This measures simulated decoder behavior only.

- The browser and Node load the same clang-built Wasm module. Each hand runs the production sensor initialization, status polling, GPIO admission, timer policy, cache and frame encoder. Virtual peripherals supply pulsed INT1 edges and one serialized 400 kHz I²C bus. Mux write and readback cost 18 clocks each, status reads cost 36 each, and the motion burst costs 135. The board charges 10 µs for mux settling and firmware charges 10 µs between failed status polls. An exhausted poll budget remains a fault. Absolute timer targets run at microsecond resolution in the twin. MCU instruction timing, RTC tick quantization, electrical waveforms and USB scheduling remain unmeasured.
- A repeat carries the original source-edge time and six axis values for at most 10 ms. The window feature extractor compares raw axes against a baseline on the aggregate grid. It does not divide by the elapsed time between repeated source edges. The normal 5 ms skew check still sees the actual edges. The 197.6 Hz operating point can produce 2.4 repeats/s/sensor even with uniform service, and falls outside Gate 0A’s provisional ±3% ODR band.
- `registerImage()` in `twin/firmware.mjs` returns the 128-byte virtual IMU image after the firmware reset, configuration and arming sequence. Index by register address. CTRL1_XL, CTRL2_G and CTRL3_C are 0x58, 0x58 and 0x44. CTRL4_C, CTRL6_C, CTRL7_G and CTRL8_XL retain reset zero. `twin/sensor.mjs` reads this image to select the Rev-A filter response.
- The bridge uses the production COBS encoder, transport decoder, frame parser and IKS3 writer. It compares every clean wire round-trip with the generated frame. Synthetic manifests identify the subject, mount and controller. Physical rig and axis commissioning require actual measurements.

## Configure a session

Pass a JSON object via `--config path.json`. Fields overlay the defaults. To reproduce a generated run, use the `options` and `profile` objects in its metadata. Keep the simulator revision and JS runtime fixed for byte comparisons across machines. A new seed creates another performance. A new mount with the same seed isolates remount effects.

| Parameter | Default | Meaning |
| --- | --- | --- |
| seed, subject, mount | 42, 7, 1 | Three unsigned 32-bit seeds for performance, anatomy/device and mounting |
| size, surface | 1, wood | Linear hand-size multiplier (0.8 to 1.25) and contact material |
| noise, warmingC | 1, 5 | White noise and bias-wander multiplier, asymptotic temperature rise in °C |
| clockOffsetUs, clockPpm | [80000,137000], [-19,32] | Left and right controller origins in µs and frequency errors in ppm |
| odrPpm | 180 | Maximum absolute oscillator error per sensor, ppm |
| serviceDelayUs, jitterUs | 25, 25 | Queue dispatch overhead and uniform jitter half-width in µs, clipped at zero |
| statusRetries, odrBiasPpm | 0, 0 | Failed status polls before ready and a common signed ODR shift in ppm |
| dropRead, stale | 0, 0 | Probability per read of a burst failure and of exhausting the status poll budget |
| dropPacket, corrupt | 0, 0 | Loss probability per aggregate and corruption probability conditional on delivery |

Select a built-in IMU in the inspector, load a custom JSON file, or pass a bundled operating point such as `--profile twin/profiles/bmi270.json` to the CLI. All four share the six-board mux and 200 Hz aggregate for electronics comparisons. The LSM6DSV80X profile samples its low-g accelerometer and gyro. Its separate high-g FIFO and the future tier's wireless transport fall outside the current six-axis wire format.

| Operating point | Raw Hz | Accel range / sensitivity | Gyro range / sensitivity | Accel / gyro noise density |
| --- | ---: | --- | --- | --- |
| BMI270 | 200 | ±8 g / 0.244 mg | ±1000 °/s / 30.49 mdps | 160 µg / 7 mdps per √Hz |
| LSM6DS3TR-C | 208 | ±4 g / 0.122 mg | ±1000 °/s / 35 mdps | 90 µg / 5 mdps per √Hz |
| LSM6DSV80X | 240 | ±4 g / 0.122 mg | ±1000 °/s / 35 mdps | 60 µg / 3.8 mdps per √Hz |
| LSM6DSV16X | 240 | ±4 g / 0.122 mg | ±1000 °/s / 35 mdps | 60 µg / 2.8 mdps per √Hz |

The alternative profiles use ODR/4 as their assumed equivalent noise bandwidth. Rev-A selects its filters from the boot configuration. The BMI270 profile uses the datasheet’s 20 mg zero-g offset and 0.25 mg/K and 0.015 °/s/K temperature coefficients. Alternate profiles leave other unspecified bias and thermal terms at zero. Production calibration admits Rev-A settings. The current BMI270 profile uses 200 Hz conversions and 50 Hz assumed equivalent noise bandwidth. Six sensors at this rate need 62.1% of the 400 kHz bus clocks before mux settling, dispatch or status retries. The historical 400 Hz profile needed 124.2%. On the frozen held-out BMI270 session, 179 of 180 mapped presses had a clean 200 ms window at 200 Hz and zero qualified at 400 Hz on the modeled bus. [Profile data and silicon modes](../research/hardware-tiers.md#simulator-imu-profiles) · [Hardware design sweep](../research/hardware-design-sweep.md)

Each frame row now includes the 160 firmware-encoded bytes as hexadecimal in `wire`. The Rust bridge checks them against the row and manifest. New metadata includes `modelRevision` and `motionSource`. Events include a stroke-bin index and can carry private `recorded` reach data when replaying an optical recording. A substitution and its corrective Backspace can carry an optional event field, `intended`, containing the requested letter. The actual label and key still describe the physical press. Training runs should record the model revision alongside the seed. The inspector accepts datasets with the current schema and canonical physical centers. Regenerate datasets produced on the old grid. Pose playback requires the matching motion revision.

## Firmware-in-the-loop results for motion revision 5

On seed 42, the production study stopped at the first surface Q prompt. The left index crossed the contact threshold for a left-pinky tap. The diagnostic benchmark credited 18/34 left and 19/34 right contacts to the labelled digit. Both diagnostic fits failed. A separate reconstruction of the neutral-referenced detector over all 112 surface cues found 94 windows with one detection and 18 with zero. At the W tap labelled 91.410 s, the reconstruction found one left-thumb detection 47.6 ms before the ring contact. Revision 4 had counted two ring detections there. Counting one geometric contact in the motion model does not guarantee one correctly timed sensor detection.

The Bazel twin contract passed all 16 tests in an arm64 SSH Crabbox. A private six-cycle replay ran through the CLI and firmware with 8,836 conversions, one repeated selection and no invalid channels or overrun frames. The ownership audit reran on the six held-out recordings using the historical descent selection. Ring won 27/488 baseline-subtracted left-pinky windows and thumb won 11/599 peak right-ring windows.

Across seeds 42 and 1 through 10, revision 5 credited 424/748 ownership windows to the acting finger (56.7%). Every study stopped on left pinky slot 0. Five attributed the first detection to index, two to ring, two to thumb and one to middle. One study found no detection. No hand fitted in the independent benchmark. Seed 42 produced identical study and benchmark summaries on arm64 and x86-64. [Per-seed results, including historical revisions](../../twin/mocap/ownership-sweep.ndjson)

| Outcome | Revision 3 | Revision 4 | Revision 5 |
| --- | ---: | ---: | ---: |
| Thumb ownership | 88/88 | 88/88 | 64/88 |
| Index ownership | 264/264 | 227/264 | 163/264 |
| Middle ownership | 132/132 | 98/132 | 62/132 |
| Ring ownership | 123/132 | 105/132 | 50/132 |
| Little ownership | 132/132 | 111/132 | 85/132 |
| All ownership | 739/748 | 629/748 | 424/748 |
| Diagnostic hands fitted | 11/22, all left | 0/22 | 0/22 |
| Exact keys on fitted hands | 273/352 | No scored keys | No scored keys |
| Exact keys across all labelled keys | 273/616 | 0/616 | 0/616 |
| Production calibration completed | 0/11 | 0/11 | 0/11 |

## Firmware-in-the-loop results for motion revision 4

The seed-42 production study stopped on left ring slot 0 (W). The detector counted two ring contacts. The synthetic tip had one labelled contact at 91.410 s. The first detection occurred 152.6 ms before contact during the prescribed preparation and the second 132.4 ms after contact, about 9.9 ms after release. The optical descent comparison leaves the 30 ms preparation and post-release trajectory unvalidated. These two detections establish sensitivity to the simulated approach and lift. They do not establish two physical impacts.

The seed-42 diagnostic accepted 32/34 left and 23/34 right ownership windows. Thumb dominated left index slot 4 and right little slot 1, so both independent fits failed. In revision 3, left had fit successfully and decoded 27/32 true key contacts. Acquisition, decoder, layout, subject 7 and mount 1 were fixed across revisions. Subject and mount stayed fixed across seeds. The sweeps measure repeat performances by the same simulated wearer. To reproduce a revision in a Crabbox, run the following from its checkout. The script exercises the public CLI, verifies its per-finger totals against the Rust bridge and removes each temporary capture after reading its report.

```sh
python3 twin/mocap/sweep.py 42 1 2 3 4 5 6 7 8 9 10 > /tmp/ownership-sweep.ndjson
```

Across seeds 42 and 1–10, each benchmark evaluated 68 labelled ownership windows, including reserved slots. Counts below pool both hands. The machine-readable report includes each hand’s per-finger counts, fit errors, exact-key counts and production-study outcome for every seed and revision. [Paired study and benchmark results](../../twin/mocap/ownership-sweep.ndjson)

| Acting finger | Revision 3 ownership | Revision 4 ownership |
| --- | ---: | ---: |
| Thumb | 88/88 (100%) | 88/88 (100%) |
| Index | 264/264 (100%) | 227/264 (86.0%) |
| Middle | 132/132 (100%) | 98/132 (74.2%) |
| Ring | 123/132 (93.2%) | 105/132 (79.5%) |
| Little | 132/132 (100%) | 111/132 (84.1%) |
| All | 739/748 (98.8%) | 629/748 (84.1%) |

Production calibration completed in **0/11 studies in both revisions**. Revision 3 stopped eight times on a wrong first finger and three times on two detected contacts. All eleven revision-4 studies stopped on two detected contacts. In the diagnostic benchmark, revision 3 fitted all 11 left hands and no right hands. It got 273/352 scored key windows correct (77.6%). Revision 4 fitted 0/22 hands, leaving exact-key accuracy undefined on fitted hands. Across all 616 labelled keys, counting an unavailable decoder as emitting no key, operational coverage and accuracy combined were 273/616 (44.3%) before and 0/616 after. These rates describe the frozen simulator and one mount.

## Historical firmware-in-the-loop results (motion revision 3)

With subject 7, mount 1 and seed 42, the fitting capture contained 134,218 valid aggregates. Fourteen sensor selections repeated, the oldest at 6,852 µs. There were no missing channels, collisions or overrun frames. Calibration reached the production contact check, which attributed the first contact for left pinky slot 1 to the ring finger. No production model qualified for held-out validation.

The separately trained diagnostic recognized 27 of 32 labelled left keys and produced no false left keys on nulls. The right fit failed because the thumb dominated right ring slot 1. The held-out diagnostic stream had three repeated selections and no overrun frames.

Run `node twin/cli.mjs stress --seed 42 --out /tmp/new-timing-sweep` to compare fixed ODR deviations from −5% through +5% in 1% steps over two seconds per hand. The clean bus case had 57 repeats at −5% (2.375/s/sensor) and nine at −4%. With ±100 µs dispatch jitter and one extra status poll per read, −5% produced 73 repeats (3.04/s/sensor). Across these 22 cases the maximum repeat age was 6,869 µs. Each case had zero fault frames and zero skew rejections in 772 complete 16-frame windows. Forcing every read to exhaust the status budget at nominal ODR faulted all 802 frames. These are simulated timing results. Gate 0A needs a decisive analyzer capture from each physical rig.

| ODR deviation (%) | −5 | −4 | −3 | −2 | −1 | 0 | +1 | +2 | +3 | +4 | +5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Clean bus repeats | 57 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Jitter and retry repeats | 73 | 38 | 19 | 17 | 5 | 1 | 0 | 0 | 1 | 0 | 0 |
| Skew rejections per 772 windows, each bus condition | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Historical seed-42 comparison (motion revision 2)

A Linux arm64 Crabbox ran the default profile with subject 7, mount 1 and seed 42. All four Bazel targets listed above passed. The nominal cadence test counted 4,992 conversions in two seconds across 12 sensors. It verified advancing edge timestamps and the expected decimation (within one conversion per sensor at the observation boundaries). The stationary noise test measured 30,000 samples and checked the two RMS values against density × √bandwidth with quantization variance included. Kinematic tests covered all 34 targets at 80%, 100% and 125% hand size.

### Why the previous acquisition model stopped

At record 327 (right-hand sequence 163, thumb, controller time 952,000 µs), the previous edge and commit preceded the snapshot by 5,857 and 5,301 µs. The next edge arrived 1,049 µs before the snapshot, but the shared queue completed its read 61 µs after it. Consecutive commits were 5,362 µs apart. One 5,000 µs interval contained no fresh commit. Setting service-time jitter to zero still missed the same snapshot by 60 µs. The 208 Hz nominal period leaves only 192.3 µs of margin against changes in service latency.

The Zephyr ISR submits each admitted edge to one work queue. The worker stamps the edge, selects the mux channel, reads and commits. In that revision a snapshot consumed each pending cache slot once. Firmware invalidated an absent or nonfresh sample and set the acquisition-overrun flag. In the no-injection study there were **zero read collisions**, 12 empty selections in 134,218 delivered frames, and zero dropped or corrupt packets, both before and after the motion revision. Calibration stopped at the same gate. This is a reproducible Rev-A scheduling risk. Its incidence on a manufactured rig requires a trace of DRDY, commit and snapshot edges. The modeled clock error, starting phases and service times do not establish a field failure rate. [Zephyr edge admission and work queue](../../firmware/zephyr/main.c) · [Cache commit and snapshot](../../firmware/zephyr/controller.c) · [Acquisition validity contract](../../firmware/acquisition.c)

### Why index taps looked like thumb taps

The original fit misattributed left F at 2.420 s and right J at 1.780 s. Both windows contained a thumb accelerometer axis at −32,768 counts. The thumb was airborne. The old motion equation applied the striking tip’s instantaneous velocity stop to every coupled digit. The second derivative of the thumb board position turned that stop into an artificial impact. The original resting thumb was also sharply flexed relative to the dorsal board. Thumb-to-dorsal neutral magnitudes were 9,184 and 9,678 raw counts versus 3,715 and 2,722 for the resting index. The energy rule in that revision took the largest raw finger-minus-dorsal vector norm in the window. Static gravity therefore contributed to its decision. Correcting the carrier axis convention alone cannot resolve this: the same signed permutation of both vectors preserves their difference's norm. [Production feature and ownership check](../../src/decoder.rs)

Controlled reruns held the original seed, subject, mount, electronics and decoder fixed. Each intermediate row changes only the named motion terms. The final row includes the full revision.

| Motion model | Left ownership / 34 | Right ownership / 34 | Benchmark hands fitted |
| --- | ---: | ---: | ---: |
| Original | 28 | 17 | 0 |
| Smooth airborne flexion only | 34 | 17 | 0 |
| Thumb base geometry only | 27 | 28 | 0 |
| Both changes | 34 | 34 | 2 |
| Full revised twin | 34 | 34 | 2 |

In the final label-aligned benchmark, left correctly identified **19 of 32** key contacts and right **7 of 24**, or **26/56 (46.4%)** overall. The decoder also emitted keys on 3 reserved or negative windows, all on the right. The continuous pipeline emitted 28 keys. Only 12 of 56 true key contacts had a matching emitted key within ±100 ms of contact. The labelled-window fit can therefore identify the acting finger while still choosing the wrong slot or abstaining. The production study produced no admitted artifact and could not run its artifact-bound held-out validator.

All four listed Bazel targets passed in the arm64 Crabbox. The CLI produced data for each bundled profile. Two independent default-profile generations with identical text, subject, mount and seed produced byte-identical directories. Headless Chromium replayed the held-out benchmark at 1280 px and 390 px, showed the contact, trace and decoder outputs, and regenerated a new session with the LSM6DSV80X profile.

