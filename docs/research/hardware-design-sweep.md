# Hardware design sweep on recorded finger motion

The v3 integration refit the three primary comparisons at render seed 3109 and model seed 1703. Rev-A recovered **2,044/3,162** exact keys with its reference on the dorsum and **1,532** on the wrist. The paired gain was **16.19 percentage points** (95% interval 11.1 to 23.7). The middle/dorsum BMI270 recovered **2,100**; its advantage over Rev-A was unresolved (+1.77 points, −3.8 to +5.2). These are oracle-time and oracle-finger comparisons. The full historical sweep below used a different numerical environment and was not refitted. [Integration results](integration-rescore.md)

## Original 72-design sweep

**Keep the wired Rev-A tier for the first hand.** Use five proximal LSM6DS3TR-C boards, a sixth reference on the dorsum, 208 Hz sensor conversions and the existing 200 Hz aggregate. In the matched comparison the dorsum gave 2,033/3,162 exact keys (64.3%). Moving the reference to the wrist gave 1,541 (48.7%). Every held-out participant lost exact keys. Moving the finger boards to the distal phalanges added 41 exact keys on test, with a paired 95% interval of −2.1 to +6.0 percentage points, and lost 79 on validation. For a second carrier position on the same boards, prioritize the middle phalanges with a proximal thumb. That site led the six-seed oracle ranking, while the proximal site recovered more continuous key events. [Hardware tiers and bill of materials](hardware-tiers.md) · [Rev-A assembly](../implementation/rev-a-assembly-baseline.md)

**The budget challenger is a BMI270 at 200 Hz on the middle phalanges, with the thumb proximal and the reference on the dorsum.** Among 48 configurations within the bus-clock budget, it won on the four validation participants (1,555/2,606). On the six test participants it led all 72 configurations at the primary seeds with 2,103/3,162 exact (66.5%, 95% CI 55.0–71.3), 465 same-finger substitutions, 594 abstentions and 1,319/3,600 negative emissions. Compared with Rev-A it gained 70 exact keys, reduced substitutions by 74 and emitted 84 more keys on negatives. The paired accuracy change was +2.2 pp [−3.2, +5.6]. That makes a qualified BMI270 lot a reasonable lower-cost comparison. The marketplace tier uses a Pico and shared SPI. The simulation retains Rev-A bus timing for every profile, so its Pico/SPI wiring and Bosch driver still need bench qualification. [All 72 ranked configurations and confusion intervals](../../training/hardware-sweep/ranking.md)

![Exact-key percentages across four IMUs, three sensor rates, three finger sites and two reference sites. The dorsal reference leads every middle-rate matched wrist configuration.](../../training/hardware-sweep/accuracy-grid.png)

Averaged over the 12 matched chip-and-finger-site pairs at the middle native rate, the dorsum gained **13.1 pp** over the wrist [9.4, 17.2] and reduced same-finger errors by **10.6 pp** [8.1, 12.6]. With the dorsum fixed, moving from proximal to middle averaged +1.0 pp [−2.8, +3.4] across the four chips. Moving from proximal to distal averaged +0.2 pp [−2.0, +3.4]. All 24 low-rate configurations abstained on all 3,162 targets. In each of the six 100 Hz BMI270 configurations, four mapped windows passed quality and none had an eligible prediction. The 104 and 120 Hz trials had zero valid mapped windows. Counts by configuration, finger and participant (`training/hardware-sweep/results.json`, private run artifact)

## How stable is the ranking?

All 72 designs were evaluated with two sensor seeds (3109, 3110) crossed with three fitting seeds (1703, 1704, 1705), giving 432 results. The six scores per design reuse the same people and presses. The BMI270 middle/dorsum configuration won the bus-feasible validation comparison in four of six seed pairs and also won on the pooled validation results. Its mean held-out accuracy was **65.49%** (seed range 64.58–66.51) vs **64.65%** (64.20–64.96) for proximal Rev-A. The paired difference was +0.83 pp [−1.96, +3.21]. Mean same-finger error rates were 15.34% and 16.91%.

The highest six-seed *test* average was **67.06%** for Rev-A middle/dorsum at 208 Hz (seed range 64.74–71.03). It gained 2.40 pp [0.97, 4.03] vs proximal Rev-A and had a 14.00% same-finger error rate. The continuous decoder recovered 577 exact keys there vs 689 on proximal Rev-A. Across all four chips the middle site gained 1.32 pp [−0.86, +3.03] vs proximal on the dorsum. The distal site averaged −1.97 pp [−4.71, +0.91]. Averaged across the 12 matched middle-rate hardware pairs, the **dorsum gained 10.87 pp** [7.61, 14.24] across seeds and reduced same-finger errors by 9.12 pp [7.74, 10.66]. Every seed favored the dorsum, by 9.40 to 13.09 pp. [Ranked six-seed results and intervals](../../training/hardware-sweep/ranking.md)

## Matched comparisons

All nine rows share the same 3,162 mapped targets. Percentages in brackets are 95% participant-bootstrap intervals. A substitution is a wrong key emitted on the correct hand and finger. Missing windows and unsupported slots count as abstentions. Negative emissions use a separate denominator of 3,600 noncanonical or out-of-layout contacts. The three middle sensor rates are each profile's usual bus-compatible setting. Profile comparisons therefore include differences in native rate, filter and scale.

| IMU and sensor rate | Finger site | Reference | Exact | Exact % [95% CI] | Same-finger substitutions | Abstained | Negative emissions | Paired change vs Rev-A, pp [95% CI] |
|---|---|---|---:|---:|---:|---:|---:|---:|
| DS3TR-C 208 Hz | Distal | Dorsum | 2,074 | 65.6 [58.5, 71.3] | 499 (15.8%) | 589 | 1,190 | +1.3 [−2.1, +6.0] |
| DSV16X 240 Hz | Proximal | Dorsum | 2,072 | 65.5 [60.7, 67.7] | 475 (15.0%) | 615 | 1,177 | +1.2 [−1.8, +5.1] |
| DSV80X 240 Hz | Proximal | Dorsum | 2,056 | 65.0 [58.2, 68.1] | 494 (15.6%) | 612 | 1,195 | +0.7 [−2.2, +3.7] |
| DS3TR-C 208 Hz | Middle | Dorsum | 2,047 | 64.7 [57.3, 69.0] | 502 (15.9%) | 613 | 1,252 | +0.4 [−3.5, +3.3] |
| BMI270 200 Hz | Proximal | Dorsum | 2,034 | 64.3 [57.7, 68.7] | 510 (16.1%) | 618 | 1,250 | +0.0 [−1.6, +1.5] |
| **DS3TR-C 208 Hz** | **Proximal** | **Dorsum** | **2,033** | **64.3 [57.3, 68.4]** | **539 (17.0%)** | **590** | **1,235** | **Reference** |
| DS3TR-C 416 Hz, theoretical | Proximal | Dorsum | 2,003 | 63.3 [57.4, 67.0] | 567 (17.9%) | 592 | 1,192 | −0.9 [−3.3, +1.4] |
| DS3TR-C 208 Hz | Proximal | Wrist | 1,541 | 48.7 [39.9, 53.8] | 928 (29.3%) | 693 | 1,142 | −15.6 [−22.9, −10.4] |
| DS3TR-C 104 Hz | Proximal | Dorsum | 0 | 0.0 [0.0, 0.0] | 0 (0%) | 3,162 | 0 | −64.3 [−68.4, −57.3] |

With proximal finger boards at 208 Hz, the dorsal and wrist configurations both admitted all 3,162 windows and had 2,826 eligible targets. Replacing the dorsal reference with the wrist added 389 substitutions and 103 abstentions. In the baseline the most frequent substitution was T to R (107). The distal site reduced overall substitutions by 40 while increasing T to R to 148. The change in placement affected particular reaches differently.

The original BMI270 failure session shows where the rate result comes from. At 104 Hz the DS3TR-C produced 87,920 frames. Of those, 13,448 had an incomplete mask or overrun and another 65,529 full-mask frames exceeded the 5 ms inter-board skew limit. The remaining clean frames yielded zero complete 200 ms windows for its 180 mapped targets. At 208 Hz all 180 qualified. The corresponding BMI270 count was 179/180 at 200 Hz and 0/180 at 400 Hz on the modeled bus. On DS3TR-C the 416 Hz result was 0/180 on that bus and 180/180 with ideal service. Bus diagnostics and parity checks (`training/hardware-sweep/controls.json`, private run artifact)

## Continuous joint decoder

On the recommended Rev-A build, Lane E recovered **689/3,162 exact keys (21.8%)**, made 98 same-finger substitutions, emitted on 547/3,600 negative contacts and produced **2,042 unmatched emissions**. The historical joint result was 645 exact and 1,857 unmatched on a different mix of sensor streams. The oracle advantage does not carry directly into continuous typing.

| Configuration | Matched-fit exact / 3,162 | Same-finger substitutions | Negative emissions / 3,600 | Unmatched | Exact-key F1 |
|---|---:|---:|---:|---:|---:|
| DSV80X middle, dorsum, 240 Hz | 702 (22.2%) | 66 | 391 | 2,242 | 21.3% |
| Rev-A proximal, dorsum, 208 Hz | 689 (21.8%) | 98 | 547 | 2,042 | 21.0% |
| DSV16X proximal, dorsum, 240 Hz | 680 (21.5%) | 69 | 417 | 2,011 | 21.4% |
| **Validation winner** BMI270 middle, dorsum, 200 Hz | 665 (21.0%) | 48 | 367 | 2,042 | 21.1% |
| BMI270 proximal, dorsum, 200 Hz | 653 (20.7%) | 69 | 349 | 1,852 | 21.4% |
| Rev-A proximal, wrist, 208 Hz | 431 (13.6%) | 133 | 335 | 1,679 | 15.0% |

Among the 24 designs at ordinary native rates, DSV80X middle/dorsum recovered the most exact keys. It added 13 exact keys (+0.41 pp, paired 95% CI −1.65 to +3.06) and 200 unmatched emissions vs Rev-A. The BMI270 middle-site follow-up was triggered by the four-person Lane I validation ranking. Its continuous exact-key difference from Rev-A was −0.76 pp [−5.35, +3.93], with the same unmatched count. The cheap tier remains worth testing. For the first purchase, the existing wired driver, the dorsal-reference gain and the absence of a repeatable advantage over Rev-A favor the current tier. [Joint rankings and error counts](../../training/hardware-sweep/joint-ranking.md)

Lane E ran on every eligible stream window with no oracle at inference. The three-shot personal head used early calibration only. We trained on the 20 training participants, using 1,800 sparse and 3,600 dense updates with seed 63183. Sparse warm-up background came from a regular subsample of valid motion-only frames more than 75 ms from every annotated press. The original validation operating point was fixed at weight 6, supported slots only, confidence 0.85 and 40 ms refractory time. One comparison transferred the same Rev-A encoder across all 72 designs. A second evaluated all 72 with configuration-specific training. It fitted 54 encoders and retained the 18 configurations without a usable training window as all-abstain rows. The six 100 Hz BMI270 configurations had usable training samples but emitted no exact mapped test keys. The largest matched exact count at any rate was 718 on BMI270 proximal/dorsum at 400 Hz, which requires ideal bus service. With fixed weights, moving Rev-A boards to the middle or distal site gave 281 and 137 exact keys. Matched fitting recovered 577 and 532 respectively. Model transfer and hardware separability answer different purchasing questions. The rank tables report participant-bootstrap intervals using 10,000 draws, seed 4271, and preserve both mount replicates.

## What was simulated

The source is the How We Type v2 **240 Hz optical recording of physical keyboard typing**. Five-frame binomial smoothing acts within uninterrupted spans. Finger orientation comes from segment direction with inferred roll. For each non-thumb digit, consecutive marker pairs 1–2, 2–3 and 3–4 define the proximal, middle and distal phalanges. The proximal and middle sites use 48% of link length and the nail-side distal site uses 70%. On the thumb, T2 to T3 serves both proximal and middle comparisons and T3 to T4 serves the distal comparison. We kept the twin's carrier height and mount offsets fixed across sites. The wrist reference follows the Win/Wout midpoint and distal forearm markers Ain/Aout. The dorsal reference follows the wrist-to-middle-knuckle segment and the across-knuckle direction. A full sweep row moves all five finger boards on both hands together. Credit Anna Maria Feit, Daryl Weir and Antti Oulasvirta, CHI 2016, CC BY-NC 4.0. [Source and marker diagram](https://zenodo.org/records/4047775)

Position and orientation give board-frame specific force and angular rate. The renderer uses the twin's electrical noise, conversion timing, quantization, carrier lever arm, and the native C implementation of its firmware admission and frame builder. The 208 Hz DS3TR-C uses the register-derived filter. Other settings use a one-pole equivalent noise-bandwidth approximation. All six sensors share a modeled 400 kHz bus with a 207-clock minimum per read. At 104, 208 and 416 Hz that occupies 32.3%, 64.6% and 129.2% of its clocks before delays. The high-rate tier (BMI270 400, DS3TR-C 416, DSV 480 Hz) uses ideal zero-duration service to measure an upper-bound transport assumption. The high-rate comparison changes sensor rate, modeled filtering and transport together. Higher rates sample the same filtered optical trajectory more often. The recording supplies no new high-frequency impact measurements. Gate 0A and real board timing still require the wired rig. [Bus and hardware specifications](hardware-tiers.md#parts-and-costs) · [Acquisition contract](../implementation/wire-protocol-v2.md)

The BMI270's historical 400 Hz setting needed 124.2% of those clocks. The default profile now uses 200 Hz and 50 Hz equivalent bandwidth. A loaded-bus regression gave zero clean 200 ms windows at 400 Hz and usable windows at 200 Hz. Lane I's archived byte-parity extractor explicitly retains the historical 400 Hz profile. Across all six held-out people and both mounts, the 208 Hz Rev-A accelerometer reached a terminal code on 290 of 24,135,258 clean distinct axis readings (0.00120%). The gyro reached one on 74 (0.00031%). The optical kinematics rarely exhausted the modeled range. The DSV80X score uses its low-g six-axis stream. Its separate high-g channel, PCB clearance, thermal behavior under wear, strap slip, comfort and the effect of a board on finger motion lie outside this experiment. [Bosch BMI270](https://www.bosch-sensortec.com/en/products/motion-sensors/imus/bmi270) · [ST LSM6DSV80X](https://www.st.com/en/mems-and-sensors/lsm6dsv80x.html)

## Inputs, calibration and uncertainty

The frozen volume manifest SHA-256 was `281071fcca5ffa0a77fe1a4fb299538b3b9e4729a5c75b4e264eb34219c8d091`. All 65 listed file hashes, the layout and the original 20 training, four validation and six test participants were verified in the Crabbox. The source optical ZIP matched SHA-256 `fd512974de6852ccedb2c18b25601936283fe307e5d4c7041a9fee9430633881` and the authors’ published MD5 `03e27cb33b946b66217c93915babd68f`. The wrist and forearm marker diagram also matched its published MD5 `7511817b97668250315a3007c9ae499b`. Only the frame clock and named optical XYZ columns enter pose extraction. Neither press markers nor actor, key, surface impulse or contact time enters sensor generation. Frozen press time and hand select a window *after* continuous rendering, and the oracle finger routes the original Lane I descriptor and candidate set. The oracle uses the recorded keyboard press as its timing proxy. The dataset has no direct passive-surface skin-contact timestamp. [Publisher’s file inventory](https://zenodo.org/records/4047775#files)

Changing all 90 press annotations in 4,800 optical rows for one held-out participant, moving their times by 17 optical rows and rewriting their keys and fingers gave **identical IMU bytes and receipt timestamps across all 72 configurations**. The comparison covered 572,832 paired hand frames and 96,235,776 bytes. The optical preprocessing uses centered smoothing and differentiation. The decoder receives only frames available by contact, while the simulator's optical reconstruction can use subsequent camera frames. The historical Lane I result of 1,915/3,162 included annotation-conditioned impact, mixed profiles and one over-budget BMI270 session. The difference from Lane K combines several changes. [Prior oracle study](../implementation/key-identity.md) · [Mutation audit](../../training/hardware-sweep/audit.py)

An independent join matched 2,210,738 archived camera timestamps and all 73,072 frozen annotated rows across 60 recordings, with zero time, hand, finger or key discrepancies. In an eight-second held-out Rev-A parity check, the native and original JS/WASM twins agreed on all 3,158 sequences, receipts, header fields and 18,948 sensor time offsets. The legacy cache rounds one wrist midpoint, while Lane K stores both wrist markers. That difference changed 718/113,688 axis counts by one least-significant bit. Supplying the same rounded midpoint made all 3,158 complete packets byte-identical. Alignment and simulation checks (`training/hardware-sweep/controls.json`, private run artifact)

Each configuration fits the same Lane I episodic 179-to-64-to-16 model for 700 updates using the 20 training participants only. Three valid early taps per class fit each personal head before 40% of duration. Query starts 100 ms after the midpoint. The input has 40 consecutive clean 200 Hz frames ending at or before contact with endpoint freshness under 6 ms. A hand and finger need two supported classes including an optional rejection bucket. Margin is zero. The two mount settings perturb the board offsets and replay the same 1,581 unique mapped held-out presses. Within a rendering seed, paired configurations share the optical trajectories and device random streams. The primary rendering seed is 3109, model seed 1703 and augmentation seed `7907 + 2 * participant + mount`. Intervals enumerate all 46,656 ordered resamples of six participants with replacement and keep both mounts and all presses together. Ranking several models on the same six participants is descriptive. Paired intervals against Rev-A are unadjusted for multiple comparisons. [Lane I protocol](../implementation/key-identity.md#evaluation-boundary) · [Sweep implementation](../../training/hardware-sweep/sweep.py)

## Reproduction in a Crabbox

The published run used x86_64 Linux, Python 3.12.10, NumPy 2.5.5, pandas 3.1.2, Matplotlib 3.11.2 and GCC 12.2.0. To run the merged code, set `$FROZEN` to the verified `ik-recorded-sessions-v3` release and `$MOTION_ZIP` to the publisher's Motion Capture.zip. Keep `$PRIVATE` outside the checkout. The renderer uses the optical archive; it uses the release for splits, labels and timing. [Integration parity check](integration-rescore.md)

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export IK_SWEEP_RENDERER="$PRIVATE/ik-k-renderer"
K=training/hardware-sweep
python training/key-identity/verify.py "$FROZEN"
python "$K/prepare.py" --archive "$MOTION_ZIP" --out "$PRIVATE/poses" --jobs 4
python "$K/check_alignment.py" "$MOTION_ZIP" "$FROZEN" "$PRIVATE/poses"
bash "$K/build-renderer.sh" "$IK_SWEEP_RENDERER"
python "$K/test_renderer.py"
python "$K/audit.py" "$MOTION_ZIP" --participant "$PARTICIPANT" --all-configs > "$PRIVATE/annotation-audit.json"
for render_seed in 3109 3110; do
  python "$K/sweep.py" "$FROZEN" "$PRIVATE/poses" "$PRIVATE/grid" --factorial --jobs 6 \
    --render-seed "$render_seed" --model-seeds 1703 1704 1705
done
python "$K/publish.py" "$PRIVATE/grid" "$PRIVATE/published"
python "$K/plot_grid.py" "$PRIVATE/published/results.json" "$PRIVATE/published/accuracy-grid.png"
```

The admission and saturation controls use the same prepared poses and frozen contacts. The parity check also requires Node, Clang and a WebAssembly linker. An independent clean checkout recompiled the renderer and regenerated every input window and fit for primary Rev-A proximal/dorsum and BMI270 middle/dorsum. Both complete trial JSON files reproduced byte for byte.

```sh
python "$K/diagnose_bus.py" "$PRIVATE/poses/${OVERRUN_PARTICIPANT}.npz" "$FROZEN"
python "$K/saturation.py" "$PRIVATE/poses" "$FROZEN"
export TWIN_FIRMWARE="$PRIVATE/twin-firmware.wasm"
bash twin/build-firmware.sh "$TWIN_FIRMWARE"
python "$K/compare_twin.py" "$PRIVATE/poses/${PARTICIPANT}.npz"
python "$K/compare_twin.py" "$PRIVATE/poses/${PARTICIPANT}.npz" --common-wrist
```

The Lane E stream comparison uses CPU PyTorch 2.5.1 and the fitter, integer inference and one-to-one contact matcher in `training/joint`. Use a fresh private directory for a rerun.

```sh
for action in stage warm dense matched factorial; do
  python "$K/joint.py" "$action" --poses "$PRIVATE/poses" --frozen "$FROZEN" \
    --work "$PRIVATE/joint" --jobs 2
done
python "$K/joint.py" selected --poses "$PRIVATE/poses" --frozen "$FROZEN" \
  --primary "$PRIVATE/grid/results" --work "$PRIVATE/joint" --jobs 2
python "$K/joint.py" full-matched --poses "$PRIVATE/poses" --frozen "$FROZEN" \
  --work "$PRIVATE/joint" --jobs 2 --parallel-configs 4
python "$K/joint_report.py" "$PRIVATE/joint" "$PRIVATE/published"
```
