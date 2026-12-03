# Tiny causal joint decoder: three taps per key

**The validation winner traded errors for misses. It did not establish a speed gain.** On six held-out typists, the decoder produced **686 correct keys out of 3,162** and **3.08 effective WPM**. Lane E, rerun on the same annotation-blind streams, produced 746 correct and 3.05 WPM. The paired difference was **+0.03 WPM** (95% interval **−0.41 to +0.36**). V2 removed 447 insertions and 49 substitutions at the cost of 60 correct keys and 109 additional misses.

## What the wearer would see

The clock covered 1,675.528 seconds, or 22.65 offered WPM. Each row uses three early taps per supported key. Parentheses are 95% participant-bootstrap intervals. An insertion includes both a key at a negative contact and a key unmatched to any annotated contact; the unmatched column is a subset.

| Frozen policy | Correct | Substituted | Missed | Inserted | Unmatched | Effective WPM |
|---|---:|---:|---:|---:|---:|---:|
| Lane E, primary | 746 (420–995) | 107 (71–155) | 2,309 (2,027–2,646) | 2,267 (1,515–3,864) | 1,912 (1,380–2,946) | 3.05 (0.97–5.78) |
| **V2, primary** | **686 (376–889)** | **58 (43–78)** | **2,418 (2,218–2,710)** | **1,820 (1,212–2,977)** | **1,540 (1,054–2,405)** | **3.08 (1.04–5.70)** |
| V2, stricter threshold on the same slider | 118 (45–206) | 13 (6–24) | 3,031 (2,934–3,109) | 196 (72–471) | 140 (52–299) | 0.79 (0.28–1.36) |
| V2, separately fitted precision preset | 88 (24–172) | 4 (0–10) | 3,070 (2,986–3,136) | 166 (63–403) | 118 (48–265) | 0.60 (0.17–1.03) |
| Lane E, conservative | 111 (39–198) | 3 (0–9) | 3,048 (2,959–3,117) | 136 (55–247) | 104 (41–168) | 0.76 (0.18–1.60) |

Lane E's historical **2.64 WPM** was for the older renderer and its 645-correct run. The published v3 counts of 746 and 111 correct both reproduced exactly. For V2 primary, 280 insertions hit negative contacts and another 1,540 went unmatched. Only **26.8% of its emitted keys** were exact, versus 23.9% for E. The separate precision preset gave up 23 correct keys and added 30 insertions versus E conservative. Its paired difference was −0.16 WPM (95% interval −0.75 to +0.29).

![All held-out confidence thresholds, showing correct keys against unmatched outputs. The primary model produced 686 correct and 1,540 unmatched; Lane E produced 746 and 1,912.](../../training/joint-v2/operating-curve.svg)

[All 102 selectable settings, counts, WPM and intervals (CSV)](../../training/joint-v2/operating-curve.csv) · [Held-out evidence and calibration bins](../../training/joint-v2/held-out.json) · [Frozen validation decisions and comparisons](../../training/joint-v2/validation.json)

The slider rounds confidence to a whole percent and accepts proposals at or above the setting. The CSV covers 0 through 100%; the final row, 101, means always abstain. At 0, accepting every proposal gives 775 correct and 1,796 unmatched. Raising the threshold to 30 gives 284 and 465; at 50 it gives 35 and 40. These points describe the tradeoff. The presets in the table were fixed on validation.

## What changed at the same size

The budget was fixed before training: **22,451 shared encoder parameters**, up to **16 shared confidence scalars** and up to **1,024 personal scalars per hand**, including online copies. All six encoders used the same six-board network and int8 export. Each network below has 22,451 parameters and needs an estimated 24,044 bytes of packed flash before adding the confidence readout. The shared-head RAM column uses the same three-shot prototype for a like-for-like comparison.

| Encoder | History, receipts | Private export, bytes | Estimated RAM with prototype, bytes | Best validation WPM with the original five head choices |
|---|---:|---:|---:|---:|
| Released v3 Lane E | 16 | 28,497 | 7,669 | **4.01** |
| Continued training | 16 | 28,452 | 7,669 | 3.84 |
| Same continuation with augmentation | 16 | 28,434 | 7,669 | 3.79 |
| Contact-versus-nearby-motion loss | 16 | 28,443 | 7,669 | 3.69 |
| Same loss, longer history | 48 | 28,455 | 9,973 | 3.58 |
| Longer history with rotation, noise and bias | 48 | 28,454 | 9,973 | 3.62 |

The two matched continuations started from the v3 weights. Each trained for 2,400 updates on all 20 training typists, with the same batches and personal episodes. Each window had a 75% chance of augmentation: a board displacement of up to 2 mm per axis with rigid-body acceleration, board rotation up to 10°, sensor bias and noise, a smooth time warp and jittered sample intervals. Resampling kept the endpoint fixed and never read a future receipt. These ranges are a model of variation, not measurements from a wearable. The other three fits trained for 3,600 updates, contrasting the contact with motion 20 or 30 ms away. The longer models sampled 16 positions from a 48-receipt causal history. Neither more training nor a longer history beat the released encoder on validation.

**Learning a wearer's contact shape helped most on validation.** With the released encoder, the best validation WPM was 3.37 without a personal head, 3.98 with supported-slot prototypes, 4.00 with a shrunk personal feature scale, 3.84 with fitted slot biases and 4.01 when unsupported slots retained their global scores. The personal event-shape head reached **4.38**. The same head operating on the change in embedding over three receipts reached 3.52.

For each digit, the winning head fits 24 coefficients and an intercept. Its positive examples come from that digit's known calibration taps. Negatives come from neighboring motion 30 or 55 ms away and from other digits at the calibration centers. It receives **no additional labeled presses**. At inference all digits compete on every valid hand receipt. The head adjusts the tap and slot scores, and the next receipt confirms a peak. The primary raw proposal gate was 0.93; the calibrated display threshold was 16%. A proposal reserves 40 ms on its hand even when the display rejects it. The precision preset used a 0.97 gate and a 42% display threshold.

The primary setting maximized validation effective WPM: **4.38 versus 3.98** for E, with 612 correct and 1,042 unmatched versus E's 628 and 1,495. The conservative rule instead maximized correct keys within 201 unmatched validation outputs. On the primary slider that selected 40% (154 correct, 178 unmatched). Allowing a different gate on the same encoder selected the separate precision preset (173 correct, 181 unmatched). Neither decision used test labels.

| Personal head, 16-receipt encoder | Personal scalars, max per hand | Estimated inference RAM, bytes |
|---|---:|---:|
| Lane E reference | 509 | 7,665 |
| Global only | 0 | 7,136 |
| Supported or open prototypes | 510 | 7,669 |
| Scaled prototypes | 534 | 7,765 |
| Fitted slot biases | 526 | 7,733 |
| **Personal event shape** | **635** | **8,169** |
| Personal event slope | 635 | 8,229 |
| Event shape with online copies | 1,019 | 8,553 |
| Event shape with palm XY, no online copy | 673 | 8,321 |

Each V2 preset uses eight shared confidence coefficients, giving **22,459 shared scalars and 24,076 bytes of packed flash** for one preset. Keeping both preset coefficient vectors adds 32 bytes. The selected personal state takes 1,033 bytes of the 8,169-byte inference RAM estimate; saving it across power cycles would also require persistent storage. Add 2,304 RAM bytes for a 48-receipt ring. The estimates include layer buffers, the largest int32 accumulator, the raw ring and personal state. The support-embedding/logit cache alone can take another 7,872 bytes during calibration; fitting the covariance and buffering samples use additional memory. Executable code, stack, BLE and acquisition are excluded. The reference evaluates about 126,000 multiply-accumulates per hand frame, about 25 million per second at 200 Hz. Neither memory use nor the 5 ms deadline has been measured on an nRF52840.

## Confidence and unlabeled adaptation

The confidence target was **an exact emitted key**, so missing the contact, hitting a negative or choosing the wrong slot counted against the probability. Logistic calibration left out both mounts of each validation typist together. On the 2,923 held-out primary proposals, ten-bin mean absolute calibration error fell from **70.1 to 4.7 percentage points**, and Brier score fell from **0.684 to 0.197**. These measurements apply to proposals, not to all 200 Hz frames. Of 25 proposals with unrounded calibrated probability at least 0.60, only 11 were exact. The high-confidence tail is too sparse to promise a reliable high-precision keyboard.

Online adaptation changed only a predicted slot's personal direction after the prediction. Each update moved 7% toward the current embedding, with a radius of 0.30 about the immutable three-shot direction before int8 rounding. On validation, confidence floors of 0.35 and 0.60 triggered 460 and 11 updates; neither changed a proposed key or improved the selected rate. The chosen policy therefore keeps its head fixed.

The prespecified, more active held-out diagnostic made **372 updates**. Its largest direction displacement was **0.306**, including rounding. It changed no proposed key identity, but confidence crossed the display threshold on some proposals. Correct keys stayed at 686; insertions increased from 1,820 to 1,826. The WPM change was −0.003 (paired 95% interval −0.006 to +0.002). First-to-last-quarter WPM was 3.42 to 2.64 with either policy. This experiment bounds movement on these recordings; it does not demonstrate stability over days, remounts or unfamiliar activities.

## Position oracle, reported separately

The active oracle adds only the **true horizontal palm position over the keyboard** to slot ranking. It gets neither tap time, finger identity nor fingertip position. The palm center is halfway between the wrist midpoint and the base of the middle finger. The oracle reads the latest unsmoothed optical sample at or before the IMU output, and only if it is less than 8 ms old. Its per-key position likelihood uses the same three taps. It keeps emission times and accept/reject decisions fixed, so it tests identity and cannot recover missed events.

All **1,879 validation emissions** had an eligible XY observation. Position gains 0, 0.5 and 1 each gave **612 correct, 56 substitutions, 1,938 misses, 1,211 insertions and 4.38 WPM**. Gains 2 and 4 fell to 609 and 604 correct. The validation tie rule kept position off. The separate active diagnostic froze gain 0.5, the smallest best positive setting. **Held-out position oracle: unrun.** The original workspace refused the job at its spend limit. The replacement v3 copy never published its manifest, and the wait was cancelled before another app launched. [Oracle validation evidence](../../training/joint-v2/oracle-validation.json)

At the primary operating point, only **744 of 3,162 mapped targets (23.5%)** received an output. For those 744 contacts the key was correct 686 times (92.2%). Even perfect key selection at those same emission times could reach **at most 744 correct and 3.38 effective WPM**, with all 1,820 insertions remaining. This ceiling applies only to changing a key after detection. Shifting a whole hand sideways by a constant offset leaves ideal IMU readings unchanged while changing which keys lie below it. A sensor that uses position to *detect* contacts, or Lane J's oracle that supplies the tap time and finger, answers a different question.

## Protocol and reproduction

The only IMUs, calibration labels, split and scoring targets come from `ik-recorded-sessions-v3`, manifest SHA-256 `25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07`. The old generator injected a shock using the **annotated finger and press time**. V3 removed it. The runner checks the manifest, split inputs, dense-stream bindings and released weight digest before use. It never uses sparse contact windows to propose an output. Only the position oracle reads raw optical geometry from the original archive. It checks the archive digest and reads no key, annotation or fingertip columns to construct XY.

The first 40% of each wear supplies the first three usable taps per supported slot. Scoring begins 100 ms after the midpoint. The four validation typists provided 2,606 targets; their two mounts always stayed in the same confidence fold. All 320 candidate configurations and both threshold choices are in the validation receipt. The six held-out people supplied 1,581 distinct physical mapped presses across two virtual mounts, giving **3,162 scored targets** and **3,600 negative contacts**. Missing support and acquisition gaps stayed in the denominator. The canonical scorer consumes at most one same-hand output per contact, within 15 ms of contact plus 12 ms, in source order. The primary's all-proposal, selected and strict thresholds were replayed with the canonical scorer on all 12 recordings (36 recording/policy pairs). Counts agreed for each typist with both mounts pooled.

For `N` targets, `T` wall seconds, `C` correct, `W` substitutions and `X` insertions, Lane L's effective WPM is **`(12 N / T) × C / (N + W + X)`**. It assumes immediate recognition, a successful Backspace costing one average target interval, and retries with the same error mix. It does not measure live typing or final character error. The intervals enumerate all 46,656 ordered bootstrap resamples of six whole typists, keeping both mounts together. Count intervals are standardized to 3,162 targets; paired WPM intervals use the same resample for both decoders. Six people give limited precision.

The selected private encoder is `model/joint.bin` on the v3 volume, SHA-256 `9508204c32be13bf112cd5d4b13d6f468341b1865f66f614cb17a3183f1dd774`. Coefficients and thresholds are in `validation.json`. Secondary training exports and per-wear data stay private.

Four focused tests passed on an x86_64 Raft box, including repeated contradictory pseudo-labels and shifting only the oracle hand position. Python compilation and Ruff's F checks passed there. The final edits to the chart labels and oracle interval report were not rechecked in a second box. All nine lane Modal apps stopped, the early runtime probe was released, and the Raft box was destroyed. No task app or box started in the replacement workspace. The nine apps metered **USD 0.06205**. At the full 15-minute reservation the testing box adds an estimated USD 0.04748, for about **USD 0.11** in compute against the USD 10 cap. All study files are new relative to Lane E. App IDs, final states, costs and training digests (`training/joint-v2/execution.json`, private run artifact)

```sh
J=training/joint-v2
PRIVATE=/path/outside/checkout
modal run "$J/modal-fit.py" --output "$PRIVATE"
modal run "$J/modal-fit.py" --output "$PRIVATE" --timing
modal run "$J/modal-score.py::main" --weights "$PRIVATE" --output "$PRIVATE/validation.json"
modal run "$J/modal-score.py::main" --weights "$PRIVATE" --frozen "$PRIVATE/validation.json" --output "$PRIVATE/held-out.json"
python "$J/publish.py" "$PRIVATE/validation.json" "$PRIVATE/held-out.json" "$PRIVATE"

modal run "$J/oracle-geometry.py::prepare"
modal run "$J/modal-score.py::with_position" --weights "$PRIVATE" --frozen "$PRIVATE/validation.json" --output "$PRIVATE/oracle-validation.json"
# Held-out oracle command for reference; no result was produced for this study.
modal run "$J/modal-score.py::with_position" --weights "$PRIVATE" --frozen "$PRIVATE/validation.json" --oracle-lock "$PRIVATE/oracle-validation.json" --output "$PRIVATE/oracle-held-out.json"
```

Motion: Anna Maria Feit, Daryl Weir and Antti Oulasvirta, *How We Type* (CHI 2016), [original data, CC BY-NC 4.0](https://doi.org/10.5281/zenodo.4047775). This is a digital twin of typing on a physical keyboard, not a measurement of a wearable on a passive desk. There were no mapped Backspace targets in the held-out recordings.

## What the best tiny model can do

Three calibration taps per supported key can teach this model which motions to reject. The best validation-selected policy recovered **21.7% of intended keys**, with **19.5% fewer unmatched outputs** than Lane E. It still missed more than three quarters of targets, and its modeled corrected speed remained near **3 WPM**. It did not meet the 20 WPM product target or demonstrate less than 5% uncorrected error. The immediate limit is getting an output at the right contact at all. The next experiment should record one physical hand with independent contact timing and synchronized palm XY, then score event timing separately from key identity before increasing the network or enabling self-training.
