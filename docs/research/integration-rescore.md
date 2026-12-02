# Integration rescore

The continuous decoder reached **3.05 modeled WPM**, up from 2.64 in the original experiment. With the tap time and finger supplied, the oracle decoder reached **9.29 WPM**, up from 9.22. Changing from keyboard-frame to hand-frame fingertip coordinates produced the largest accuracy drop in the fitted ladder. That comparison changes both position and orientation. Neither experiment measures typing on a physical wearable.

## Three-shot claims

The decoder scores use six held-out people, two mounts, 3,162 mapped targets and 3,600 negative contacts. The mounts replay the same 1,581 distinct mapped presses. The correction-speed clock is 1,675.528 seconds. Intervals below are 95% percentile intervals over whole typists, retaining both mounts.

| Claim | Originally published | Merged replay | Verdict |
|---|---|---|---|
| E, continuous | 645 exact (20.4%); 1,857 unmatched | 746 (23.6%; 13.3% to 31.4%); 1,912 unmatched | Changed from the annotation-conditioned result. Reproduces the review fix exactly. |
| E, conservative | 66 exact; 135 unmatched | 111 (3.5%; 1.2% to 6.3%); 104 unmatched | Changed. Reproduces the review fix. |
| I, oracle time and finger | 1,915 exact (60.6%); 1,073 negative emissions | 1,921 (60.8%; 47.0% to 68.0%); 1,062 negative emissions | Changed. Earlier impacts could enter pre-contact windows. |
| J, absolute versus dorsal tip | 99.2% versus 81.8% on 2,647 common eligible targets | 99.3% versus 81.8% on 2,825; paired loss 17.5 points (9.5 to 28.6) | Holds. The matched panel changed. |
| J, ideal / native / firmware | 76.1% / 75.4% / 75.2% on 2,647; firmware 1,991/3,162 overall | 74.9% / 74.8% / 74.8% on 2,825; firmware 2,113/3,162 overall | Changed. Current BMI270 is 200 Hz. Historical J already generated inertial streams without labels. |
| J, translation by 19.05 mm | No gyro change; maximum acceleration difference 5.82 × 10⁻¹¹ g | Same across 26,784 scalar comparisons | Holds on the 12 tested hands. |
| J, giving the decoder the dorsal position at contact | +150 exact keys versus firmware alone | +162 (2,275 versus 2,113); +5.12 points (2.12 to 11.12) | Holds versus firmware alone. Dorsal position alone reached 2,300; fusion did not establish a gain over that anchor. |
| K, common-wrist renderer parity | 3,158 equal firmware packets | 3,158 equal packets and receipts; zero count or header differences | Holds on the eight-second Rev-A control. |
| K, Rev-A dorsum versus wrist | 2,033 versus 1,541 exact at the primary seeds | 2,044 versus 1,532; dorsal gain 16.19 points (11.1 to 23.7) | Direction holds for the refitted pair. The six-seed average of +10.87 points across reference pairs was not rerun. |
| K, 200 Hz middle/dorsum BMI270 versus Rev-A | 2,103 versus 2,033 exact | 2,100 versus 2,044; +1.77 points (−3.8 to +5.2) | The three refitted configurations do not establish which chip is better. The full 432 cells and the continuous-model grids were not refitted. |
| L, continuous and oracle WPM | 2.64 / 9.22 | 3.05 (0.97 to 5.78) / 9.29 (3.66 to 16.66) | Changed; both remain below 20 WPM. Replayed frozen weights, not just the published counts. |
| L, three-shot alphabet floor | 205/3,162 unsupported (6.48%) | 205/3,162; zero early Backspace examples | Holds. The floor is not a measurement of residual error in user typing. |
| L, strict three-shot fitter | 0/24 test hand-condition fits accepted | 0/24 in the v3 calibration records | Holds for this fitter and corpus; it does not establish a population admission rate. |
| L, pose-only integrated control | 100 exact; 317 unmatched | 107 exact, 56 wrong, 2,999 abstentions; 360 unmatched and 131 negative emissions | Changed with the current replay and encoder. Restoring later labels changed zero thresholds or emissions on 12 recordings. |
| Integrated diagnostic | 105 exact; 318 unmatched | 106 exact; 353 unmatched; 23,154 native owner decisions checked | Changed. This partial-fit diagnostic does not authorize output. |

The E/I rerun verified the SHA-256 digest of `ik-recorded-sessions-v3/MANIFEST.json` (`25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07`) and all 265 listed files. It used the released weights and dense streams or pre-contact histories, including their original 400 Hz BMI270 acquisition. It did not fit a new shared model or choose a threshold on test. J regenerated 60 recordings with the merged profiles, including the 200 Hz BMI270. The J and I firmware rows therefore do not describe the same input.

J verified the optical archive and all 150 library files. Changing or deleting annotations left all 17 trace files unchanged. Its native-to-firmware audit matched all six channels in 4,506 sensor rows. These checks do not remove the dataset's use of the known key to annotate the oracle finger. They also do not measure real contact vibration.

E, I and L counts and intervals (`training/usability/integration-rescore.json`, private run artifact) · J counts, panels and paired intervals (`training/ladder/evidence/integration-rescore.json`, private run artifact) · Prior corrected scores and fit counts (`training/evidence/recorded-session/review-findings.json`, private run artifact)

The five research directories contained 58 Python files. Each imported or started its argument parser in an isolated process. Ten key-identity tests, three ladder tests and seven hardware-sweep tests passed. E also reconstructed a training stream and checked frame-by-frame decisions against batch inference. I regenerated pre-contact histories for all 12 held-out recordings and compared the valid 16-frame overlap against the frozen captures. Those checks do not claim new latency measurements or reproduce every optional fitting sweep.

On the seven-parent Phase 1 commit `f9e29d35`, Paris aarch64 passed all 41 non-manual Bazel host tests. Two x86_64 runs on Phase 1 sources each passed 39/41. The first runner lacked an exclusive-TTY operation; its unchanged controller test passed 8/8 separately on Debian Linux 6.1. On the second runner the CLI passed all 77 cases, the controller guest lacked `libm.so.6`, and the twin ran on Node 18 without global `crypto`. A retry after checking all 965 committed paths stopped at sandbox shutdown (exit 137). Both hands’ Zephyr ELF, HEX and UF2 images built in Phase 1. None of these runs verifies the nine-lane merge on x86_64.

## What the nine follow-up studies establish

These are the lanes’ completed results available at the 16:12 UTC handoff. The six held-out people and two mounts are shared; the 2,647 and 2,825 eligible panels are not interchangeable. No private cohort was rescored in Phase 2 integration.

| Study | Result and limit |
|---|---|
| [N: position sensing](position-sensing.md) | Historical J: perfect dorsal XY plus firmware gave 2,141/2,647 (80.88%, 95% CI 72.80 to 85.62%). Crossed pose, reset, flow, rail and camera arms have no held-out scores. |
| [P: hand-relative keys](hand-relative-decoding.md) | On the 2,647 eligible targets, tracking gained 7.71 optical points (2.59 to 15.15) when allowed to emit more. At fixed emission decisions, firmware changed by −0.30 points (−1.01 to +0.70). The all-mapped denominator is 3,162. The earlier-observation timing control was not scored. |
| [O: language prior](language-prior-and-alphabets.md) | Continuous decoding with the best assisted point estimate reached 2.98 modeled WPM (0.92 to 5.69). With oracle contact and finger the word-end prior reached 9.54 (3.70 to 17.32). Neither established usable typing. |
| [S: joint model v2](joint-model-v2.md) | 686 exact, 1,540 unmatched, 3.08 modeled WPM (1.04 to 5.70). The paired gain over E was +0.03 WPM (−0.41 to +0.36). Even perfect key choice at those emission times would give at most 3.38 WPM. Held-out palm XY was not scored. |
| [R: calibration](calibration-acceptance.md) | Restoring reserved positions filled 26 of 804 missing fit taps. All 24 held-out hand fits still failed. The remaining mean deficit was 32.42 taps per hand (27.33 to 37.58); the strict decoder emitted no keys. |
| [T: one-hand rig](../hardware/one-hand-trial-protocol.md) | A €320.13 Rev-A parts estimate and a protocol for 1,530 contacts and 63 minutes of negatives. There is no physical capture, measured alignment error or wearer WPM. |
| [U: independent review](review-lane-u.md) | Changing wrist sensor orientation at the same point improved the ideal-signal score by 12.18 points. Moving the hand-following sensor to the dorsum changed it by −0.41. K’s result alone does not establish a mounting-site effect or chip equivalence. |
| [Q: sim-to-real audit](sim-to-real-audit.md) | Index-finger vibration contrast was 3.16 dB (1.75 to 4.37) in the twin versus 16.94 dB (13.06 to 20.19) in an independent equal-force experiment. Different tasks and placements preclude a gain correction. |
| [V: contact recall](contact-recall.md) | The 0.90 shape gate excluded 2,595/3,162 targets (82.1%, 59.0 to 93.2%). A train-selected 0.75 threshold gained 143 exact keys and added 680 unmatched keys. Product threshold: 0.90. |

Build one wired measurement hand with independent contact timing and surface-referenced fingertip and dorsal pose. Compare sensor configurations on the same taps at a fixed false-key rate before changing the decoder or funding a second hand.

## Reproduce

Keep the CC BY-NC 4.0 How We Type archive, participant files, sidecars and weights in private storage outside the checkout. Credit Anna Maria Feit, Daryl Weir and Antti Oulasvirta, CHI 2016.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python training/frozen.py "$FROZEN"
python training/usability/compare.py "$FROZEN"
bazel build -c opt //training:ownership-replay //training:session-segments
python training/integration-score.py "$FROZEN" \
  bazel-bin/training/ownership-replay "$PRIVATE/integrated.json" \
  --captures "$V3_CAPTURES" --segmenter bazel-bin/training/session-segments
```

`$FROZEN` is the release root; `$V3_CAPTURES` is the private directory of retained IKS3 captures, with one subdirectory per recording. These streams are not among the 265 release payloads. If regenerating them, use the release’s corrected renderer and profiles at `8f97c70d`, including the original 400 Hz BMI270; use the **merged** segmenter to score them. The 200 Hz setting for aggregate frames did not change.

For the merged J results, follow the [ladder reproduction](information-ladder.md#reproduction) with the current 200 Hz BMI270 profile and a fresh optical cache. The release manifest authenticates the archived inputs. It does not imply a newly rendered 200 Hz stream is byte-identical to a 400 Hz capture.
