# Joint causal hand model

At three calibration taps per slot, the joint decoder recovered **746 of 3,162 keys (23.6%; participant-bootstrap 95% interval 13.3% to 31.4%)** in continuous optical-only replay. It produced **1,912 unmatched emissions**. The conservative policy recovered **111 keys with 104 unmatched emissions**. Both use weights trained on the corrected v3 streams and the original operating points. [Integration rescore](../research/integration-rescore.md)

The joint decoder learns when to emit and which Core-28 slot to emit from the same 16 frames of six-board IMU counts. Six held-out participants contribute 1,581 distinct mapped presses, replayed under two virtual mounts. Targets with missing support or unusable windows stay in the denominator. The corrected twin derives its recorded IMU signals from optical poses alone. Physical wearable accuracy remains unmeasured.

The tables, weight digest and latency below describe the historical annotation-conditioned run.

## Historical data and fitting

The frozen `ik-recorded-sessions` volume contains 60 NPZs, each with contact-aligned windows and the original detector's commit windows. It omits intervening sensor samples. Scoring only those two kinds of windows would use the answer to decide when to run the replacement detector, or would inherit the old detector's misses. We recovered every firmware hand frame directly from the same recorded-session generator using the original split, layout, profiles, surfaces and mount seeds. The supplemental streams stay in private storage.

The downloader verifies the pinned manifest and all 65 entries. Each supplemental stream is bound to its frozen NPZ by SHA-256. Before admission, the loader checks the optical library hash, contact labels, fingers, times, valid flags, raw counts at every usable labeled endpoint, receipt and retained window for every valid native commit, and per-hand valid, quiet and ordinary exposure. The frozen detector supplies no proposals at inference. The model receives the hand identity through the slot layout mask. It receives no source text, annotated finger, press time or optical quiet flag.

The network uses the 96 raw counts and 90 adjacent differences per board in an 80 ms window. Every board passes through the same 186-to-64-to-40 projection. For each of the five digits, the model concatenates that board's features, the mean finger features and the dorsal features. A shared 120-to-48 projection feeds a digit event score and a 24-component slot embedding. A learned readout ranks slots. Pooling the five digit scores produces the hand tap logit. The output confidence is the tap probability multiplied by the maximum conditional slot probability.

Only the 20 training participants and their two mounts enter Modal. Training starts with 1,800 AdamW updates on balanced samples of frozen valid mapped presses, unmapped presses and baseline commit windows more than 75 ms from any press. It then uses 3,600 updates on 200 Hz streams. Each dense batch of 192 draws half its windows at mapped presses, one eighth at noncanonical presses, one quarter in nearby hand motion and the rest farther from same-hand contacts. Contact windows jitter by up to one frame during dense fitting. Training combines binary mapped-tap loss and conditional slot cross-entropy. Every fourth update adds a personal classification episode on one training mount and digit with early support and later queries.

For a new mounting session, each supported slot supplies the first 1, 3 or 5 valid taps whose press time plus 12 ms precedes 40% of the recording. The personal head averages the corresponding digit embeddings by slot and centers them within digit. Its int8 directions add a cosine similarity term to the global slot logits. The validation search allows either masking unsupported slots or leaving the global prediction available. All three shot counts share one frozen operating point. The middle threshold block supplies no additional personal training taps.

The shared model has 22,451 trainable parameters. We quantize linear weights per output to int8, biases to int32, and hidden activations to an eight-bit grid. The per-axis count and difference scales come from training warm-up windows. Dense training windows supply the ranges for the final activation export. The reference uses signed int32 dot products. The faster path packs the same integers into float32 matrix multiplies and checks each layer's bound against the exact integer range. Normalization, scale conversion and probability calculation use floating point.

## Streaming protocol

One 200 Hz hand receipt advances one prediction. A confidence peak can emit on the next receipt, incurring one real frame of confirmation delay. A per-hand refractory interval suppresses repeated outputs. Discontinuous input clears pending state. All slots compete within the enabled positions for that hand. Two hands may emit independently.

Scoring starts 100 ms after the midpoint. The few-shot head sees only its early support. The detector sees every subsequent valid causal window, with up to 100 ms of warm-up before scoring starts. For each contact in source order, the original scorer takes the nearest unused emitted key on the same hand within 15 ms of press plus 12 ms. Negative targets can consume an emission. Unmatched emissions within 250 ms of any recorded press count as near. Outside this interval optical stillness separates quiet from ordinary motion. Press-to-receipt delays below refer to exact keys matched by this rule. [Canonical scorer](../../training/session-score.py)

## Held-out continuous results

The primary operating point maximizes exact-key F1 on three-shot validation. We compute F1 as `2 × exact / (mapped targets + all emissions)`. Wrong keys and emissions on negative targets count in the denominator. A second operating point maximizes validation exact keys with at most 201 unmatched emissions, the baseline’s validation total. Both choices were fixed before scoring test participants.

| Decoder | Shots | Exact / 3,162 | Exact % | Abstained on mapped | Keys on 3,600 negatives | Unmatched | Quiet | Ordinary | Near |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Energy + CNN | 1 | 30 | 0.9% | 3,126 | 77 | 476 | 3 | 126 | 347 |
| Joint | 1 | 602 | 19.0% | 2,488 | 384 | 1,690 | 0 | 263 | 1,427 |
| Energy + CNN | 3 | 28 | 0.9% | 3,128 | 84 | 421 | 4 | 100 | 317 |
| Joint | 3 | 645 | 20.4% | 2,440 | 431 | 1,857 | 0 | 333 | 1,524 |
| Energy + CNN | 5 | 30 | 0.9% | 3,123 | 81 | 348 | 0 | 86 | 262 |
| Joint | 5 | 652 | 20.6% | 2,444 | 456 | 1,984 | 0 | 344 | 1,640 |
| Joint, validation extras cap | 3 | 66 | 2.1% | 3,096 | 22 | 135 | 0 | 4 | 131 |

The validation winner used prototype weight 6, only supported slots, confidence threshold 0.85 and a 40 ms refractory interval. It recovered 611 of 2,606 validation keys and produced 1,470 unmatched emissions. The constrained policy used prototype weight 6, all enabled slots on the hand, confidence threshold 0.97 and a 40 ms refractory interval, recovering 98 with 180 unmatched emissions on validation.

Quiet and ordinary negative exposure cover 122.5 and 612.4 valid hand-seconds respectively. The six people contributed 2,982 valid mapped-key windows. All 180 mapped targets on the BMI270 condition remain in the denominator. The three-shot model recovered keys for all six people. Two participants supplied 444 of the 645 exact outputs.

### Latency and export

| One pinned x86_64 vCPU | p50 (ms) | p95 (ms) | p99 (ms) |
| --- | ---: | ---: | ---: |
| Baseline, one active window | 0.085 | 0.097 | 0.128 |
| Joint, one valid window | 0.200 | 0.219 | 0.276 |
| Joint, complete online frame call | 0.208 | 0.235 | 0.277 |

Each row contains 2,000 warm calls. The baseline times an active window after segmentation. The joint window time includes raw-count preprocessing, the network, personal head and output decision. The online frame call also updates the rolling buffer and checks sequence continuity. All rows exclude wire decoding and OS injection. On exact three-shot matches the joint press-to-emission delay was 14.79 ms at p50 and 24.87 ms at p95, versus 7.61 and 17.05 ms for the baseline. These replay delays are conditional on matching within the scoring interval.

The exported network occupies 28,389 bytes. SHA-256 is `b2bc419d04b01d1c1c712b5bab9a8d360edd13e9121020e6fa26907f9f0e176a`. Packed inference matched the int32 reference on 1,152 sampled validation and test windows. The one-frame API reproduced the batched replay after a dropped frame, a dirty frame and a sequence rollover on a training recording. The two training apps and private archive transfer cost USD 0.04094041 in total. Aggregate counts and run evidence (`training/joint/results.json`, private run artifact)

### Batch-one interface

Create a decoder for each hand. The calibration windows are chronologically ordered, valid raw int16 counts of shape [taps, 16, 6, 6]. The labels are the frozen layout indices. Each call returns a slot index or -1 at the current receipt.

```python
from training.joint.decoder import HandDecoder
from training.joint.runtime import Int8Joint

encoder = Int8Joint(private_weight_path)
decoder = HandDecoder.calibrate(encoder, layout, hand, windows, labels, shots, results["selected"])
slot = decoder.push(frame, receipt_seconds, sequence, clean)
```

## Reproduce the corrected score

Use the [v3 replay command](../research/integration-rescore.md#reproduce). The release contains the dense streams and corrected weights. Rebuilding the training inputs uses `reproduce/README.md` in that release.

### Historical setup at `f843b298`

Run setup and scoring on the disposable Linux VM. The two ephemeral Modal functions fit the same network in sequence. The private directory must be outside the checkout. The commands assume Python 3.11 or later, NumPy, pandas, Node, the authenticated Modal Python package, Clang and a compatible wasm-ld. The measured dense replay used Node 24.21.0. The detector runs with NumPy alone.

```sh
export PRIVATE=/tmp/ik-joint
export TWIN_MOCAP_DIR="$PRIVATE"
export TWIN_FIRMWARE="$PRIVATE/firmware.wasm"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p "$PRIVATE"
python3 training/joint/frozen.py "$PRIVATE/frozen" --fetch
python3 twin/mocap/fetch.py "$PRIVATE/motion.zip"
python3 twin/mocap/build-sessions.py "$PRIVATE/motion.zip"
bash twin/build-firmware.sh "$TWIN_FIRMWARE"
EX="$PRIVATE/frozen/examples"
J=training/joint
python3 "$J/sidecars.py" stage "$EX" "$PRIVATE/staged" "$PRIVATE/dense" --workers 3
python3 "$J/sidecars.py" verify "$EX" "$PRIVATE/staged" "$PRIVATE/dense"
python3 "$J/modal_train.py" "$EX" "$PRIVATE/dense" "$PRIVATE/model" --warmup
python3 "$J/modal_train.py" "$EX" "$PRIVATE/dense" "$PRIVATE/model"
python3 "$J/evaluate.py" "$EX" "$PRIVATE/dense" "$PRIVATE/model/joint.npz" "$PRIVATE/results.json"
python3 "$J/check_online.py" "$EX" "$PRIVATE/staged" "$PRIVATE/model/joint.npz" "$PRIVATE/results.json"
python3 training/session-score.py "$EX" "$PRIVATE/frozen/model" "$PRIVATE/baseline.json"
python3 "$J/score.py" --check-baseline "$PRIVATE/frozen" --baseline-report "$PRIVATE/baseline.json"
```

The frozen manifest SHA-256 is `281071fcca5ffa0a77fe1a4fb299538b3b9e4729a5c75b4e264eb34219c8d091`. The published motion ZIP hash is `fd512974de6852ccedb2c18b25601936283fe307e5d4c7041a9fee9430633881` and the reconstructed optical library manifest hash is `f7e75c509e065406048c85c3a7b2497af08a30a624b8a6e2c00679fdc3b2e152`. Raw mocap, dense replays, calibration examples and trained weights are private. The repository contains the code and aggregate measurements.

Motion data by Anna Maria Feit, Daryl Weir and Antti Oulasvirta, *How We Type: Movement Strategies and Performance in Everyday Typing*, CHI 2016, CC BY-NC 4.0. [Dataset](https://doi.org/10.5281/zenodo.4047775)
