# Adversarial review: information, hardware and typing speed

**Fund one measurement hand. Keep the language-free keyboard behind its physical
test gate.** The current decoder is far below the proposed typing target even
when edits are free. The replay does not rule out a better decoder. The
dorsal reference is a sensible first mounting site; the sweep does not establish
which IMU to buy for production.

I reviewed J `5151f93070bd`, K `4598cdb19b8b`, L `77007f17e530` and the
corrected twin `8f97c70dfc6b`. The common protocol uses three early taps per
supported slot, 20 training people, four validation people and six test people.
The 3,162 mapped observations are **1,581 distinct physical presses replayed
twice**. Unless labeled otherwise, intervals are 95% percentile intervals over
all 46,656 ordered resamples of the six people. A draw retains both mounts,
all presses and, for K, all six seed cells. Rates pool counts; they do not
give every typist equal weight. These intervals do not include simulator error.

## Findings, highest consequence first

| Rank | Status | Claim and consequence |
|---|---|---|
| 1. High | **Wrong** as a current score or measured speed | L's 2.64 and 9.22 WPM reproduce on the historical counts. On v3 they are **3.05** and **9.29 modeled WPM**. No wearer performed edits. |
| 2. High | **Unproven** | J shows the largest point-estimate drop for its fitted decoders. It does not show that absolute position accounts for the most information, or that a language-free product cannot work. |
| 3. High | **Unproven** | The BMI270 comparison lacks a prespecified equivalence margin. The recommendation also changes the finger site. Neither cheaper operation nor accuracy equivalence on a physical hand has been demonstrated. |
| 4. High | **Confirmed in the twin; wrong as a site-only rule** | The simulated dorsum gains **10.87 pp** over K's forearm-following wrist model. On recorded ideal signals, changing the axes at the same wrist center gained **12.18 pp**; moving a hand-following board to the dorsum gained **−0.41 pp**. |
| 5. Medium | **Confirmed, with limits** | A constant displacement is invisible to an IMU in uniform gravity. Acceleration and rotation can reveal a reach. J bypassed the historical label leak despite branching before the fix. |
| 6. Decision | **Confirmed** | Strict calibration admits **0/24** hand fits on this test; the current exact-key decoder misses the screen. The **20 WPM / <5% residual CER** target is a product choice, not a result of the replay or literature. |

### 1. L: the editing model does not measure a wearer's speed

I replayed both frozen v3 encoders and refit the three-shot personal heads.
Contact time and finger were available only to oracle I. The 12 query clocks
sum to 1,675.528 s, so the offered cadence is 22.65 WPM [13.03, 33.55].
The clock includes pauses and bad windows. The target count is not the physical
typing cadence: only 3,162 of 5,726 physical Core-key presses qualified under
the prescribed key/hand/finger mapping. E's extras include **both** 1,912
unmatched emissions and 355 emissions on negative contacts. My replay matched
the published target, exact and total-emission counts for both decoders.

| Three shots | Exact | Wrong | Abstain | Extras | L's modeled WPM [95% CI] |
|---|---:|---:|---:|---:|---:|
| E continuous, historical | 645 | 77 | 2,440 | 2,288 | 2.64 [0.88, 5.09] |
| E continuous, v3 | 746 | 107 | 2,309 | 2,267 | **3.05 [0.97, 5.78]** |
| I oracle, historical | 1,915 | 467 | 780 | 1,073 | 9.22 [3.65, 16.39] |
| I oracle, v3 | 1,921 | 459 | 782 | 1,062 | **9.29 [3.66, 16.66]** |

**Falsification: change the cost of a deletion while holding every output
fixed.** Let `N` be mapped attempts, `C` exact keys, `M` total emitted keys,
`T` wall seconds, and `k` the cost of one successful deletion in mean attempt
intervals. L's expression is `(12N/T) C / (N + k(M − C))` at `k=1`.
It counts the original bad attempt once, pays for deleting a wrong or extra
key, and treats retries as further draws from the same attempt distribution.
Algebraically this is consistent. It requires immediate discovery, a working
delete action, and a stable mix of retries, pauses and extras. A retry of a
specific unsupported letter is not a fresh draw from the pooled alphabet.

| Successful deletion cost | E v3, WPM | I v3, WPM |
|---|---:|---:|
| Free | 5.34 [1.95, 9.00] | 13.76 [7.06, 21.24] |
| One attempt interval | 3.05 [0.97, 5.78] | 9.29 [3.66, 16.66] |
| Two attempt intervals | 2.14 [0.63, 4.25] | 7.01 [2.47, 13.55] |

With the same error mix at `k=1`, reaching 20 would require offered cadences
of 148.4 WPM (E) or 48.8 (I). These are sensitivity calculations, not a forecast
of what happens if someone types faster. Free edits do not bring either pooled
point estimate to 20 on this workload.

**Counterexample to usable corrected output.** In all 12 v3 conditions E's
supported-slot mask lacks Backspace. On their own conditions, 205/3,162 mapped
characters (6.48%) have no enabled output for their symbol. No amount of retry
can spell those strings exactly with that mask. The 6.48% floor is exact for
this workload, not for new users: its participant-bootstrap interval is
[0.00%, 24.12%]. As a sensitivity check only, excluding the one over-budget
BMI270 replay condition leaves 25/2,982 unsupported targets, **0.84%
[0.00, 3.63]**. That does not fix those decoders or pass the error gate.
The primary result retains every mount. The independent v3 fit records also
confirm 0/24 strict hand fits accepted at three shots.

I sorted both hands' outputs by time, applied
any emitted Backspaces, and computed Levenshtein distance to each recording's
mapped reference before pooling: **2,265/3,162 = 71.63%** for E [54.42,
112.55], and **1,994/3,162 = 63.06%** for I [45.77, 97.22]. These are
no-feedback replay errors, not natural manual-correction errors. A
reference-length error rate can exceed 100% because of insertions.

**Literature check.** [MacKenzie's speed note](https://www.yorku.ca/mack/RN-TextEntrySpeed)
defines speed from characters and elapsed entry time. When the clock starts at
the first character, subtract one character; L instead starts at a fixed
recording boundary. The five-character-word conversion is appropriate.
[Soukoreff and MacKenzie, CHI 2003](https://www.yorku.ca/mack/chi03.html)
distinguish correct input, incorrect fixed input, fixes and uncorrected errors.
Keystrokes per character cannot identify time spent noticing or repairing an
error. [Arif and Stuerzlinger, CHI 2010, pp. 3–4 of the paper](https://vvise.iat.sfu.ca/user/data/papers/errorcostmodel.pdf)
found that 49.71% of correction efforts were word-level in a short-phrase
physical-QWERTY study of 12 experienced typists; 6.68% of errors arose during
correction. This directly challenges immediate discovery and infallible repair.
Those percentages are not estimates for this wearable. [TapType, CHI 2022](https://siplab.org/projects/TapType)
measured 19 WPM at 0.6% character error after 30 minutes using an n-gram prior.
That is a comparator for prose, not a minimum usable speed for arbitrary strings.

**Decision.** L actually recommends holding the LM-free product and funding a
hand, not terminating LM-free research. The existing [Gate 3](usable-text-entry-feasibility-contract.md#gate-3---live-uncorrected-text)
uses a one-sided 95% lower bound of 15 WPM, upper bound of 10% UER and ≥95%
completion in a two-session study with at least ten people. Residual CER and
UER use different denominators. Predeclare which screen applies. Measure
completion, time to notice and repair, final text and the real Backspace;
record failures and timeouts. Neither replay metric establishes a physical pass.

### 2. J: a large measured gap is not a limit on key information

| Input, oracle finger and time | Exact / 2,647 matched eligible [95% CI] | Exact / all 3,162 |
|---|---:|---:|
| R1: keyboard-frame tip | 2,627: 99.24% [98.88, 99.62] | 2,806: 88.7% |
| R2: dorsal-frame tip | 2,166: 81.83% [69.65, 90.58] | 2,310: 73.1% |
| R3: five proximal orientations | 1,940: 73.29% [64.55, 79.00] | 2,060: 65.1% |
| R4: ideal IMU history | 2,014: 76.09% [61.24, 84.02] | 2,116: 66.9% |
| R5: sensor conversions | 1,995: 75.37% [60.94, 83.09] | 2,110: 66.7% |
| R6: firmware aggregates | 1,991: 75.22% [61.24, 83.06] | 1,991: 63.0% |

These are reductions of J's archived counts. On the common panel J refits the
personal heads using the same valid early rows. The all-target column keeps
unusable and unsupported attempts. The other 3,600 negative contacts matter:
R1 and R6 emitted 560 and 1,180 keys on those contacts, respectively.

**Wrong premise: one fixed classifier.** `training/ladder/evaluate.py:select`
selects separately on four validation people. R1 won with nonlinear Fisher
and nearest tap; R2/R3 with shrinkage LDA and translated centroids; R4 with
nonlinear Fisher and translated centroids; R5/R6 with linear Fisher and
translated centroids. None of those achieved scores bounds what another
estimator can recover. R3 is one instant; R4 gets 200 ms. R4 already outscores
R3. Even on J's own matched panel, its exploratory temporal descriptor at R6
got **2,016**, versus **2,014** on primary R4. Two keys are not a reliable
advantage, and the temporal model lost validation; they refute treating the
reported R4 point score as an upper bound on R6. No tested IMU model here
beat the primary dorsal-frame fingertip score. J's separate estimate of about
99% optimal optical accuracy assumes its fitted density is correct and uses
a different known-mapped task with more early data. It supplies no IMU bound.

**Falsification: rank the losses, not just each loss against zero.** R1 minus R2
is +17.42 pp [8.83, 29.27]. Paired within the same six people, its lead over
the *next* drop, R2 minus R3, is **+8.88 pp [−4.25, +26.88]**. The first
drop is the largest in the sample; which drop is largest in other typists is
unresolved. R2 simultaneously subtracts a moving origin and rotates the axes.
There is no unique allocation of the 17.42 pp to translation, rotation or
estimation error. A more direct diagnostic in J added optical dorsal XY to R6:
+4.74 pp [2.05, 9.92] on all targets but 120 more emissions on negatives.
The fusion did not establish a gain over dorsal XY alone.

**Separate origin and orientation on the original motion.** I rebuilt all
30 optical sessions, matched their library digest to v3, and held the classifier
family (shrinkage LDA, translated centroids), three-shot support and query
panel fixed. Each model saw only its own coordinate representation.

| What the head received | Exact / 2,647 | Accuracy [95% CI] |
|---|---:|---:|
| World tip coordinates | 2,612 | 98.68% [96.01, 99.61] |
| Tip minus dorsal origin, axes still fixed to keyboard | 2,234 | 84.40% [74.60, 89.42] |
| Same difference, rotated into dorsal axes (J's R2) | 2,166 | 81.83% [69.65, 90.58] |

Removing the origin first cost **14.28 pp [9.23, 23.97]**; rotating the axes
next cost **2.57 pp [−3.96, +9.59]**. This supports a substantial origin
effect for this model and decomposition. It does not measure bits of
information or cover a different order of ablation.

**Fixed-input estimator check on v3.** I fitted J's fixed R6 Fisher/translated
head on the 20 training people using the v3 179-component, 200 ms IMU
descriptor. It recovered **2,030/3,162 = 64.20% [49.44, 71.77]**, or
**76.69% [63.07, 84.40]** of 2,647 eligible targets. The frozen episodic
model on those same v3 histories got 1,921. The 109-key advantage was
+3.45 pp [−0.75, +7.27] over all targets. Neither model used later labels
to fit a personal head. This exposes estimator dependence, not population
superiority or the true attainable accuracy.

### 3. K: what survives 72 designs, and what the wrist means

**Falsification: compare all designs to Rev-A at once.** I reduced the 432
seed/configuration cells independently. For each of 71 non-reference
contrasts I used the same six-person bootstrap, divided the centered bootstrap
deviation by that contrast's bootstrap SD, and took the 95th percentile of
the largest absolute deviation (2.932). The resulting simultaneous bands
condition on these six people, seeds and simulator; they are approximate.
Among 71 contrasts one was above zero and 47 below. Among the 23 alternatives
at ordinary native rates, one was above and 12 below. The many all-abstaining
low-rate designs do not tell us how to rank otherwise usable chips.

| Six-seed oracle difference, percentage points | Paired marginal 95% | Simultaneous 95% vs Rev-A |
|---|---:|---:|
| Validation-selected BMI270 middle/dorsum vs Rev-A proximal/dorsum | +0.83 [−1.96, +3.21] | [−3.22, +4.89] |
| Test-leading Rev-A middle vs proximal, same chip/dorsum | +2.40 [+0.97, +4.03] | [+0.20, +4.61] |

As a small-sample check, a two-sided participant sign-flip test has only 64
assignments; even unanimous contrasts cannot achieve `p < 0.03125`. No
individual design beats a Holm threshold of `0.05/71` by this test. The tests
assume symmetric paired differences under their null; the placements were
simulated, not randomly assigned to people. The apparent winner is sensitive
to the inferential method and to the objective: under the continuous decoder,
the middle-site Rev-A got 577 exact events versus 689 at proximal. Single-seed
test ranks are not a purchasing rule. Selecting a challenger on *validation*
is more defensible than picking the maximum over 72 test numbers.

**Wrong inference: no significant loss means equivalence.** The challenger
changes chip and finger site together. At fixed proximal/dorsal placement,
BMI270 minus Rev-A is +0.86 pp [+0.21, +1.50] at their native rates. Averaged
over all three dorsal finger sites the chip contrast even changes sign:
−0.95 pp [−1.74, −0.06] in K's published contrasts. For the actual purchase
comparison the unadjusted 90% interval is [−1.73, +2.95]. It would not pass
a ±2 pp equivalence test; it would fit a ±3 pp band *if chosen in advance*.
The owner specified neither margin. The 95% interval also rules out large
losses for this oracle under the model. The uncertainty is not unlimited.
K's budget BOM itself calls the generic board price an unverified estimate.

**Confirmed site contrast, unproven hardware law.** Across 12 matched
chip/site pairs at ordinary rates, keeping each person's two mounts and all
six seed cells together, dorsum minus wrist was **+10.87 pp [7.61, 14.24]**.
All six people favored dorsum; exact two-sided sign-flip `p=0.03125`. This
one pooled contrast is a different question from picking the best design.
The continuous BMI middle/dorsum configuration got 665 exact versus 689 on
proximal Rev-A (−0.76 pp [−5.35, +3.93]) and 2,042 unmatched emissions on
both. Oracle similarity alone would not demonstrate equivalent typing.
`training/hardware-sweep/render.py:board_signals` places the wrist die at
the measured wrist midpoint, oriented by distal forearm and wrist markers.
The dorsal die sits halfway toward the middle knuckle and follows the palm.
Both point and attitude change; the wrist is not a fictitious fixed sensor.

**Falsification on recorded motion: change the center and the axes separately.**
I used K's original marker-to-board code for both natural placements and
verified that the crossed implementation reproduces both original streams
before feature extraction. All four cells use identical five-finger IMU
signals and the same valid early and later contacts. The middle two cells
are mechanical counterfactuals, not measured straps. The four settings each
fit J's locked ideal-IMU estimator on the 20 training people. This isolates
pose geometry before electronics rather than rerunning K's chip grid.

| Virtual reference center | Axes follow | Exact / 3,162 | Accuracy [95% CI] |
|---|---|---:|---:|
| Dorsum | Hand | 2,116 | 66.92% [58.00, 71.53] |
| Dorsum | Forearm | 1,774 | 56.10% [47.55, 60.72] |
| Wrist | Hand | 2,129 | 67.33% [57.54, 72.26] |
| Wrist | Forearm | 1,744 | 55.15% [47.18, 59.67] |

The two natural models differed by **11.76 pp [8.81, 14.72]**. At a fixed
wrist die center, making its axes follow the hand rather than the forearm
gained **12.18 pp [8.25, 15.66]**. Holding the hand-following axes fixed
and moving the die from wrist to dorsum gave **−0.41 pp [−1.23, +1.01]**.
The dorsal/hand cell also reproduced J's full-denominator R4 count exactly.
The strong recommendation is to **measure hand attitude**. Dorsal mounting
is one practical way to do that. Test whether a hand-side wrist mount can
track it as well; the crossed cells do not establish that it can.

**Kinematic check.** I ran K's renderer on a synthetic 26-marker hand with
unchanged fingers, then moved the palm and forearm independently. For a common
one-pitch translation, the dorsal and wrist accelerations differed by less
than `2e-17 g`. Pitching only the hand by 10° produced peak dorsal/wrist gyro
rates of **78.48/0.00 °/s**; pitching only the forearm reversed them to
**0.00/78.48 °/s**. These deterministic controls show what each modeled
strap measures. They do not predict how much a real strap follows either
segment. Mount both references simultaneously on one hand before excluding
a wrist option.

**Which differences were modeled?** Ranges, count scale, ODR, filter,
white-noise density and selected offsets/temperature terms differ. Most
profiles use a one-pole bandwidth approximation; only 208 Hz Rev-A gets its
register-derived filter. All use the same modeled bus; the highest rates
also switch to ideal transport. A 240 Hz smoothed optical recording cannot
compare real contact vibration spectra. For example, the BMI profile sets
gyro base offset and gain-temperature drift to zero. [Bosch BMI270, tables
2–3](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmi270-ds000.pdf)
lists typical ±0.5 °/s zero-rate offset, 0.02%/K sensitivity drift and 1%
accelerometer cross-axis sensitivity. K's renderer rejects nonzero cross-axis
parameters. [ST's DSV80X](https://www.st.com/resource/en/datasheet/lsm6dsv80x.pdf)
has a dedicated ±32/64/80 g channel; K scores only low-g data. It also
doesn't measure carrier mass, strap slip, mechanical filtering, actual bus
timing or the BMI tier's SPI driver. Use this experiment to choose bench
comparisons, not to certify an interchangeable bill of materials.

### 4. J: gravity, calibration and the label-leak allegation

**Confirmed symmetry, wrong generalization.** At attitude `R(t)` and board
position `p(t)`, an ideal accelerometer reads `Rᵀ(p″ − g)`; the gyro measures
attitude change. Add a constant translation to the *whole trajectory*, leaving
`R(t)` untouched. Both signals stay the same even if the hand is rotating and
gravity projects differently at each instant. The unknown initial horizontal
position cannot be recovered by integrating those signals alone. This is an
existence proof for indistinguishable histories, not proof that natural
reaches generate identical distributions. A known home pose, contact
constraints or habitual rotation can supply information. J's optical
nearest-neighbor check found 70 different keys among 81 pairs that were
close in dorsal coordinates and far in keyboard coordinates. That is a
selected subset of 1,335 close pairs, not 70 pairs with identical IMU
waveforms or an estimate of the irreducible error rate.

J's pitch-shift check changed at most `5.82e-11 g` and zero °/s across
26,784 scalar comparisons. In a separate synthetic rotating trajectory I
changed *how* the offset was applied. A fixed 19.05 mm shift gave exactly
zero difference at the renderer's output precision. Moving one pitch from
rest over 200 ms changed acceleration by up to **0.239 g**. Adding a 10°
pitch during that reach changed it by **0.411 g** and the gyro by **78.48
°/s**. These are deterministic examples, not estimates of how people move.

**Same placement, separate presses.** R1 observes an optical fingertip on
a real physical key in the dataset's registered keyboard frame. Early
calibration ends before 40%; queries begin after 50% plus 100 ms. The two
mounts replay the *same* motion. There is no shared calibration/query press,
but also no new keyboard registration or actual remount between those blocks.
The [source study, p. 4](https://userinterfaces.aalto.fi/how-we-type/resources/HowWeType_CHI16.pdf#page=4)
inferred the acting finger partly from the known key;
all rungs share that oracle. The near-perfect R1 result is a check on
registered, supported contacts, not evidence that a wearer preserves a
virtual keyboard origin.

**Falsification: shift registration after calibration.** On the rebuilt
optical traces and v3 support mask, J's locked R1 head reproduced
2,627/2,647. I then changed camera X by one key pitch without changing target
labels or refitting. A −19.05 mm shift of the later queries alone gave
**1,570/2,647 (59.31%; loss 39.93 pp [31.05, 52.96])**. A +19.05 mm shift
gave **1,679/2,647 (63.43%; loss 35.81 pp [25.78, 49.02])**. Giving both
calibration and query the same shift retained 2,627 exact keys in either
direction. This is a registration-error stress test. It does not say that
a wearer moving one pitch while still aiming at stationary physical keys
would produce these errors.

**Pre-fix ancestry does not imply leaked J features.** J and the fix are
children of `fc152284909b`. The historical `handFrames` impact path is not J's
sensor generator. J's `sensors.mjs` reads the clock and two landmark arrays,
uses `sourceSignals` for the six motion axes, drops the impulse-projection
channels and never injects an annotation-driven impact. Contact time, hand
and finger first enter the descriptor/scorer after rendering. Its published
actor/key replacement and deletion yielded identical bytes in all 17 streams.
The old frozen manifest supplied routing, labels and splits, not the leaking
sensor windows or their validity. L's archived E/I inputs did use those
windows. J also delays kinematics by four optical frames for causality; v3
is a different replay. The 39-key change from J's 1,991 to v3 Fisher's 2,030
cannot be attributed to removing a label leak. Neither optical smoothing nor
real contact impact has been validated on a wearable.

## Reproduction and data boundary

Run the [review script](../../training/review-lane-u.py) from a jj workspace
containing the pinned revisions. It stages only named source files and
archived score tables, reads the v3 volume without writing, and returns
aggregate counts. No test participant was used to pick a model or threshold.
Use `modal run training/review-lane-u.py` for the count, speed and simultaneous
contrasts and `modal run training/review-lane-u.py --study inertial` for the
fixed-estimator and mechanics controls. Use `--study optical` for registration
and `--study wrist` for the four center/axis conditions on recorded movement.
Both verify the publisher's optical archive. The v3 manifest digest was
`25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07`.
Motion data: [Feit, Weir and Oulasvirta, How We Type](https://doi.org/10.5281/zenodo.4047775),
CC BY-NC 4.0. No recordings, subject scores, person-specific features or
weights are included in this change. Only new review files were added.

The Modal billing report attributed **$0.02998** to nine apps on 2026-12-02
($5 cap). All nine were stopped with zero tasks. No Raft box was created.

## Which conclusions the owner can rely on

1. **Rely on the current system's failure on this workload.** Hold the
   product claim. Fund a test of a different decoder or sensing hypothesis
   only with a defined pass condition. The data do not force a language model
   or abandonment of exact arbitrary-string entry.
2. **Rely on the missing absolute origin, not on a numerical IMU ceiling.**
   Compare optical truth, IMU-only, and IMU plus a known reset on the same
   physical presses. Calibrate once and randomize starting hand positions.
3. **Measure hand attitude, not just sensor location.** A wired Rev-A
   hand is a reasonable measurement platform. Pair the dorsal and wrist
   sensors on it, measure actual editing, and choose a tolerable BMI disadvantage
   before a blinded part comparison. The rankings do not justify a production
   order.
