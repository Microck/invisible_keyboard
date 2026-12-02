# What does a hand-position sensor buy?

Even perfect horizontal hand position missed the target with Lane J's decoder. Giving the
firmware decoder **perfect dorsal XY at each press** recovered 2,141 of 2,647
eligible keys (80.88%, participant-bootstrap 95% CI 72.80 to 85.62%). Measuring
the **acting fingertip** in keyboard coordinates recovered 2,627 (99.24%, CI
98.88 to 99.62%). These are [Lane J's measured controls](information-ladder.md),
on its historical 2,647-target panel, not measurements of a proposed wearable.
The [integration rescore](integration-rescore.md) uses a different, 2,825-target panel. A mouse attached to a wrist measures
wrist travel, not where the fingertip landed.

## What counts as success?

Use the six test typists, both mounts, oracle press time and digit, and three
early support presses per class. Of 3,162 mapped query observations, 2,647 are
eligible on Lane J's matched support and input panel. Both mounts replay the
same motions. Count missing candidate observations as misses on this panel;
do not make a faulty sensor look better by shrinking its denominator. Also
report exact keys over all 3,162 and false emissions on all 3,600 negatives.
The three-shot support rule alone caps the all-press score at 89.4%.

The hardware target is `0.95 × 2627 / 2647`, or **94.28%** (at least **2,496**
correct). The separate reset-cadence question asks for **95.00%** accuracy.
Measure gap closure as `(correct − 2166) / (2627 − 2166)` on the matched panel;
do not clamp negative results. No result here is an end-to-end typing score.

| Existing observation | Correct / 2,647 | Matched accuracy (95% CI) | Gap closed | Correct / all 3,162 | Emissions / 3,600 negatives |
|---|---:|---:|---:|---:|---:|
| R6 firmware | 1,991 | 75.22% (61.24–83.06%) | −38.0% | 1,991 | 1,180 |
| R2 optical tip relative to dorsum | 2,166 | 81.83% (69.65–90.58%) | 0% | 2,310 | 1,138 |
| Perfect dorsal XY on R6 support | 2,154 | 81.38% (75.51–86.51%) | −2.6% | 2,154 | 1,235 |
| Perfect dorsal XY + R6 | 2,141 | 80.88% (72.80–85.62%) | −5.4% | 2,141 | 1,300 |
| R1 optical tip in keyboard frame | 2,627 | 99.24% (98.88–99.62%) | 100% | 2,806 | 560 |

Sources: ladder counts and intervals (`training/ladder/evidence/results.json`, private run artifact)
and anchor controls (`training/ladder/evidence/anchors.json`, private run artifact). The measured
gain from perfect dorsal XY over R6 is 150 keys, or 4.74 points on **all**
mapped presses (paired 95% CI 2.05 to 9.92 points). This is an achieved
decoder result, not an upper bound on every possible hand-position decoder.
The best possible reset cannot supply an unmeasured finger pose. If the
*optical* dorsal-relative fingertip vector `u` and the full dorsal pose
`(p, R)` were available simultaneously, `p + R u` would reconstruct R1 by
definition. R6 supplies neither `u` nor a direct distal-joint measurement.
The dorsal-XY-plus-R6 control still needs **355 more correct keys** to pass.

## What actually accounts for the 17 points?

**The 17.42-point contrast is a change of reference frame with the optical
fingertip already known.** R1 measures `p + R u`; R2 measures `u`. Neither
arm estimates a fingertip from an IMU. The contrast is evidence for the
importance of the hand's *pose* in this decoder. It does not separate
horizontal translation from heading, tilt or height.

| Hand information at contact | Hand measurement alone | With firmware | With optical relative fingertip |
|---|---:|---:|---:|
| None | No hand input | 75.22% | 81.83% (R2) |
| XY | 81.38% | 80.88% | Unmeasured |
| XY and yaw | Unmeasured | Unmeasured | Unmeasured |
| Full translation and attitude | Unmeasured | Unmeasured | Reconstructs R1, whose measured score is 99.24% |

These are matched accuracies; intervals for the observed arms are above.
The last cell is a geometric identity, not an independent experiment.

| Published controls compared on 2,647 eligible observations | Net correct | Difference, points (paired 95% CI) |
|---|---:|---:|
| Keyboard-frame optical fingertip minus dorsal-frame optical fingertip | +461 | **+17.42** (+8.83 to +29.27) |
| Dorsal-frame optical fingertip minus firmware | +175 | **+6.61** (+0.89 to +10.93) |
| Perfect dorsal XY + firmware minus firmware | +150 | **+5.67** (+2.56 to +11.63) |
| Perfect dorsal XY + firmware minus perfect dorsal XY alone | −13 | **−0.49** (−10.08 to +3.84) |

These are paired differences of the already published exact counts (`training/ladder/evidence/position-control-contrasts.json`, private run artifact), not a
new run on contact data. The first two use the J ladder's common panel; the
last two use its anchor comparison. Each interval enumerates the 46,656
ordered resamples of the six typists, with both mounts kept together. The
5.67 points here and 4.74 points above describe the same 150 keys divided by
2,647 eligible observations and 3,162 mapped observations, respectively.

There is no contradiction in getting 80.88% with perfect hand XY: that
experiment supplies `p_x,p_y` alongside firmware, **not** `R` or `u`.
Subtracting 80.88% from 99.24% is not a measurement of finger-reach error.
Adding 5.67 to 6.61 does not decompose the 17.42 points either: those
interventions start from different inputs. The translation ambiguity in the
IMU equations still holds. Whether translation is the largest *recoverable*
component, and how much error persists with perfect hand pose, remain open.

The [oracle comparison](../../training/ladder/poseoracle.py) holds different
parts of `p + R u` fixed in two experiments:

1. **Keep the optical fingertip reach `u`.** Restore any subset of hand XY,
   yaw, tilt and height. Unobserved translation is zero; an unobserved heading
   points forward; unobserved tilt is flat. Tilt is computed from the body's
   gravity direction without using world yaw. All 16 combinations produce a
   3D vector. The scorer averages each component's paired gain across the 24
   possible restoration orders. This splits interactions evenly rather than
   giving all the credit to whichever component was added last. It reports
   the residual effects of the neutral coordinate basis and the reconstructed
   endpoint separately. Full restoration is checked against the actual optical
   fingertip within 0.0001 mm; the same R1 head is also applied to both inputs.
2. **Keep the hand measurement fixed.** Compare XY alone, XY plus yaw, and
   full hand pose, both alone and appended to R6. Then hold the *exact* full
   pose fixed: compare optical `u` to a ridge estimate of `u` from R6 trained
   on the 20 training typists, separately for each hand and digit. Both
   estimates use the same rigid transform. The scorer reports the resulting
   key-accuracy difference and median/p95 planar fingertip error. An estimation
   error here would be a limitation of that readout, not proof that no IMU
   model can recover the reach.

The published counts contain no outcomes for the intermediate yaw or full-pose
arms. Their individual contributions cannot be inferred from the four measured
contrasts above.

## Candidate hardware, one-off US prices

| Measurement and fixture | Added cost | Power while measuring | What the part actually measures |
|---|---:|---|---|
| Deliberate home reset, existing dorsal IMU | $0 per hand | No added sensor current | Starting XY only. Yaw needs a known alignment; velocity needs a stationary hold. Bias, gravity leakage and initial velocity accumulate into displacement. |
| PixArt PMW3360 and LM19-LSI lens, downward-facing palm heel | [$25 per hand](https://smallrun.net/shop/randware/pmw3360-breakout-board), before skid, cable or regulator losses | [PixArt, table 5](https://epsglobal.com/Media-Library/EPSGlobal/Products/files/pixart/PMW3360DM-T2QU.pdf?ext=.pdf): 16.3–37.0 mA across four run modes at 1.9 V, about 31–70 mW including LED | Relative XY counts. Working height is 2.2–2.6 mm, lift settings 2/3 mm, typical resolution error 1%. A tilted or lifted heel, clear glass or a glossy surface can lose motion; reacquisition does not recover the distance missed. |
| ST VL53L4CD facing one or two perpendicular matte desk rails | [$13.95 for one, $27.90 for two per hand](https://www.pololu.com/product/3692), rails extra | 25 mA typical active per carrier, about 83 or 165 mW at 3.3 V | One range measures one projection; two supply independent projections if both rails are seen. [ST, table 17](https://www.st.com/resource/en/datasheet/vl53l4cd.pdf) gives ±7 mm at 1–100 mm, ±8 mm at 101–200 mm and ±3% beyond 200 mm for a full white target indoors at 33 ms. At least 90% of readings fall in those limits. The 1 mm output step is not 1 mm accuracy. Tilt, partial targets or the other hand can select the wrong return. |
| TI TMAG5273 A1 at wrist plus fixed magnet | [$5.95 sensor](https://www.adafruit.com/product/6489) + [$2.50 reference magnet](https://www.adafruit.com/product/9) = $8.45 per hand, fixture extra | [2.3 mA active](https://www.ti.com/product/TMAG5273), about 7.6 mW at 3.3 V | Three field components with ±40/80 mT settings. A field reading jointly depends on position and orientation. Doubling distance cuts a small magnet's far field to about one eighth. A steel desk, a moved magnet or unmodeled height changes the field map. There is no datasheet XY accuracy across a keyboard. |
| Qorvo DWM3000 wrist module and surveyed desk anchors | [$23.62 per module](https://www.digikey.com/en/products/detail/qorvo/DWM3000TR13/24367995). Two tags and three shared anchors: $118.10, or $59.05 per hand, before controllers | 40–45 mA TX, 50–55 mA RX; duty cycle sets average | [Qorvo](https://www.qorvo.com/products/p/DWM3000) quotes 10 cm precision and <15 cm 2D location accuracy. A 19.05 mm key pitch is much smaller. Body shadow, reflections and poor anchor angles worsen it. |
| Arducam B0332 fixed over the desk, passive nail marks | [$49.99 shared](https://www.arducam.com/arducam-100fps-global-shutter-usb-camera-board-1mp-720p-ov9281-uvc-webcam-module-with-low-distortion-m12-lens-without-microphones-for-computer-laptop-android-device-and-raspberry-pi.html), about $25 per hand for two hands, before marks, stand, lighting and host | No wearable electrical load; USB 5 V × 200 mA max, 1 W shared | The moving fingertip in a desk-fixed image. The specified 1280 × 800 at 100 Hz is MJPEG; raw YUY2 at full resolution is 10 Hz. Occlusion, wrong digit association, parallax, blur, light and USB delay are not specified as millimetres of tracking accuracy. |

Price sources checked on 2026-12-02. They are module prices before shipping,
not quotations for a finished device. Sensor error limits apply only under
the vendor's stated conditions. The motion archive has neither desk texture
nor camera images.

Reset and heel flow are compatible in principle with the [wearable-only
product](../../CONTEXT.md). The rails, reference magnet, UWB anchors and
overhead camera need a desk fixture. The latter four compare what an absolute
measurement buys; they are not drop-in upgrades for an arbitrary unmarked desk.

## What a reset can and cannot buy

For orientation held exactly known, an uncorrected horizontal acceleration
error `b` from zero initial velocity produces `|b| t² / 2` position error.
A 1° tilt error projects about 171 mm/s² of gravity onto the plane. A
constant 40 mg offset acts like 392 mm/s². The
[Rev-A profile](../../twin/profiles/lsm6ds3tr-c.json) uses the
[ST LSM6DS3TR-C](https://www.st.com/resource/en/datasheet/lsm6ds3tr-c.pdf).

| One uncorrected error at a time | At 0.125 s | At 0.25 s | At 0.5 s | At 1 s | Time to half a key pitch |
|---|---:|---:|---:|---:|---:|
| 1° tilt | 1.3 mm | 5.3 mm | 21.4 mm | 85.6 mm | 0.334 s |
| 40 mg horizontal offset | 3.1 mm | 12.3 mm | 49.0 mm | 196.1 mm | 0.220 s |

These are sensitivity calculations, **not** measured drift, reset cadences or
probabilities of a correct key. Tilts and biases can change sign, and an
initial velocity error contributes another term proportional to elapsed time.

## Frozen experiment

The [sensor models](../../training/ladder/position.py) use surveyed keyboard
axes in millimetres. They generate observations from continuous motion without
key labels or an acting digit. The [extractor](../../training/ladder/position-sensing.py)
joins the frozen contact clock afterwards. Marker-derived sensor readings wait
for the two future raw rows needed by the source smoother. The existing J IMU
generator retains its four-row delay. Published motion already contains
offline filtering; the experiment cannot recover real contact vibration.

| Arm | Measurement given to the decoder | Fixed assumptions to test on a rig |
|---|---|---|
| Reset plus dead reckoning | Clean R6 features plus integrated dorsal XY, once from the first admitted sample. A fixed-clock sweep repeats XY resets at 0.125, 0.25, 0.5, 1, 2, 4 and 8 s. | Reset XY noise: 2 mm RMS per axis. Start velocity: zero. Gravity initializes tilt; ordinary resets assume the hand initially points forward and **do not reveal yaw**. A separate keyed-start arm supplies yaw with 5° RMS error once. Integrate firmware counts at receipt time. A missing interval loses position until an explicit reset. |
| Heel flow + R6, with and without a starting reset | Gyro rotates planar increments into keyboard axes; a known lever arm maps surface-patch travel back to the dorsal die. Acceleration carries velocity between valid counts. | Lens 30 mm proximal and 24 mm palmar of the die; desk 25 mm below Escape. At 1,600 CPI one count is 0.0159 mm. Use a fixed 1% RMS gain error and one count RMS read jitter. Reject standoffs below 2.2 mm, lifts ≥2 mm above 2.4 mm, and tilt >20°. The inverse-height gain, off-focus tracking and tilt cutoff are assumptions, not PixArt guarantees. An untrackable desk gives no optical updates. |
| One or two ranges + R6 | Forward range alone, or forward and side ranges to perpendicular, finite rails. Both arms share the same simulated forward reading; the one-range arm can still emit if the side beam misses. No perfect yaw or solved XY enters the decoder. | Rails 150 mm high, sides at −60 and +340 mm, far edge at +70 mm. Require the complete 18° cone to hit at three points in the 33 ms integration. Allow 2 ms readout; quantize to 1 mm. Split ST's 90% error envelope equally in variance between device bias and per-reading Gaussian noise. Model assumes matte indoor targets and no inter-sensor interference. |
| Absolute fingertip XY, alone and with R6 | Fixed monocular camera, all ten marks projected to pixels; only after delivery does oracle routing select one mark. | 350 mm camera height, 70° horizontal field, 100 Hz, 0.8 pixel RMS jitter, integer pixel output. Project back onto one fixed plane **without ground-truth depth**. Drop out-of-view marks and pairs closer than 6 pixels. Compare 10 and 30 ms delivery delay on identical frames. Digit identity of separable marks is optimistic; the model has no images, palm occluders, exposure blur or false detections. |

The clock sweep grants a position fix at the recorded location, independently
of the next press. The underlying typist does not pause to return home. The
reset-frequency result would therefore describe a tracking requirement, not
proof that a person can execute it at typing speed. Without a starting fix
the optical origin is arbitrary. Three supervised early taps can absorb a
constant offset; they cannot restore unobserved displacement during a lift.
Only displacement error, not absolute position error, is defined for that arm.

The [scorer](../../training/ladder/positiongrade.py) uses Lane J's train-only
encoders, validation-selected heads and participant bootstrap. It fixes the
original panel **before** reading a candidate's availability. A lost
calibration reading cannot be replaced by a fourth tap in the matched result.
For each elapsed-time bin it emits key accuracy with CI, the denominator,
number of usable position readings, median and p95 XY error, and yaw RMSE at
the matched query presses. Single-start test queries begin after the midpoint;
short-age evidence comes from the scheduled-reset arms. To claim a cadence
keeps accuracy above 95%, the lower confidence limit must clear 95% overall
and in each age bin, with at least two contributing typists per bin. An empty
expected bin cannot certify that interval. Validation picks the slowest
passing interval after every faster interval passes; test checks that choice.
The scorer withholds gap estimates if R1, R2 or R6 fails to reproduce.

### Reproduction

For this historical comparison, run the commands below at `2d690199`,
with the [Lane J toolchain and optical-library build](information-ladder.md#reproduction)
and SciPy 1.14.1. Its controls require the historical 400 Hz BMI270 profile
and Lane J firmware bytes. Mount **`ik-recorded-sessions-v3` read-only** at `/v3`.
The extractor rejects other manifests. Use private scratch storage outside the
checkout for the archive, library, continuous streams and contact sidecars.
Only an aggregate JSON may leave it. The source is
[How We Type v2, CC BY-NC 4.0](https://doi.org/10.5281/zenodo.4047775).

```sh
export TWIN_FIRMWARE=/scratch/j/firmware.wasm
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
D=training/ladder
python "$D/test-position-sensing.py"
python "$D/position-sensing.py" extract /v3 /scratch/j/library/sessions-v1 /scratch/n/positions
python "$D/position-sensing.py" score /v3 /scratch/n/positions /scratch/n/summary.json
```

## Evidence status

The crossed oracle, reset, heel-flow, rail and camera arms have **not** been run. There are no
new accuracies, CIs, gap shares or measured reset intervals to report. Only
the controls at the top are empirical. Paris aarch64 passed all 11 public
position-sensing fixtures at `2d690199`. They exercise geometry, timing and
missing-data handling; they do not score a proposed sensor on the cohort.

**Recommendation:** No priced option has demonstrated 95% of the keyboard-frame
ceiling. Before buying a wrist sensor, use a shared optical reference to record
**both the acting fingertip and the dorsal hand pose** on the same rig. Use nail
marks and a rigid dorsal tag of known dimensions; calibrate the camera against the desk and record
an independent contact clock. Measure pose and fingertip error separately,
along with capture-to-host age, misses and digit swaps during occlusion and
repositioning. The matched panel permits **151 misses out of 2,647**, only 131
more than R1. Count misses before judging any wearable or desk accessory.
