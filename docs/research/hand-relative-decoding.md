# Can a typing history locate the hand?

**Keep the position sensor in the hardware comparison.** With no known start,
no future presses and no language model, tracking the hand recovered **7.71 of
the 17.42 optical accuracy points** (95% paired CI 2.59 to 15.15). That is
204 of 461 missing hits (44%). The same change produced **266 more key emissions on
negative presses**. When the decoder had to emit on exactly the same presses
as before, only 16 of those net gains remained. The corresponding firmware
result at fixed emissions was eight fewer correct keys.

## What changed on held-out presses

The common panel contains 2,647 mapped observations with usable input and
three-tap support. The all-press score counts every one of the 3,162 mapped
observations, including missing inputs and unsupported targets. There are also
3,600 off-finger or out-of-layout negatives. Intervals resample the six people
with both mounts and their full histories together.

| Unknown start, no lookahead | Common exact / 2,647 | Common accuracy (95% CI) | All-press exact / 3,162 | Negative emissions / 3,600, common support |
|---|---:|---:|---:|---:|
| Keyboard-frame optical tip | 2,627 | 99.2% (98.9–99.6) | 2,806 | 496 |
| Dorsal-frame optical tip, single press | 2,166 | 81.8% (69.7–90.6) | 2,310 | 1,007 |
| Dorsal tip + offset history | 2,345 | 88.6% (80.9–94.2) | 2,484 | 1,368 |
| Dorsal tip + history, turn and acceleration | 2,370 | 89.5% (83.1–94.8) | 2,518 | 1,273 |
| Same filter, original emit/reject decisions | 2,182 | 82.4% (70.0–91.3) | 2,328 | 1,007 |
| Corrected v3 firmware, single press | 2,030 | 76.7% (63.1–84.4) | 2,030 | 1,197 |
| Firmware + offset history | 2,113 | 79.8% (69.5–86.3) | 2,113 | 1,567 |
| Firmware + history, turn and acceleration | 2,134 | 80.6% (70.7–86.9) | 2,134 | 1,532 |
| Same filter, original emit/reject decisions | 2,022 | 76.4% (63.5–84.1) | 2,022 | 1,197 |

The uncued optical filter gained **6.76 points** (0.48–15.42). Using a fresh
uniform hand position at every press reproduced the single-press count: the
carried state mattered. The firmware filter with both cues gained **3.93
points** (0.36–11.42) on the common panel and **3.29** (0.33–9.37) on all
presses. Its 104 extra hits on mapped presses came with 335 extra emissions
on negatives.

After tracking, the dorsal tip still missed **257 more keys** than the
keyboard-frame tip on the common panel: a **9.71-point** gap (4.61–16.22).
Counting all 3,162 mapped observations, tracking scored **79.6%** with the
dorsal tip (2,518 correct; 95% CI 76.0–82.9) and **67.5%** with simulated
firmware (2,134 correct; 54.5–73.2).

Two controls distinguish better key choice from a greater willingness to
emit. First, holding every single-press emit/reject decision fixed gave
**+0.60 points** (0.05–1.32) for the optical tip and **−0.30**
(−1.01 to +0.70) for firmware. Second, requiring no more negative
emissions than baseline **on validation** selected zero spatial weight for
both inputs. A fixed gate is only one possible operating rule, but the
headline recall gain is not a comparable gain at constant false emissions.

### Can the dorsal IMU see a relocation?

The following changes are relative to the **same uncued filter**, in points
on the common panel. The optical condition receives ideal dorsal motion.
The firmware condition receives the dorsal counts admitted by the recorded
controller. Acceleration is a burst cue; the decoder never double-integrates it.

| Added movement cue | Dorsal optical tip: gain (paired 95% CI) | Firmware: gain (paired 95% CI) |
|---|---:|---:|
| Angular change | +1.17 (+0.04 to +2.60) | +0.60 (+0.18 to +0.99) |
| Acceleration burst | −0.87 (−1.58 to −0.41) | +0.64 (−0.20 to +1.83) |
| Both | +0.94 (−0.36 to +2.61) | +0.79 (+0.46 to +1.30) |

Location estimates improved less than key recall suggests. On these presses,
the optical filter's median dorsal XY error fell from 11.9 mm at the fixed
calibration center to 9.9 mm with tracking; its 90th percentile fell from
23.1 to 20.6 mm. For firmware the median fell from 13.8 to 12.8 mm; the
90th percentile **rose** from 25.1 to 25.6 mm. One horizontal key pitch is
19.05 mm.

### Start position and delay

Both movement cues are available in these rows. A known start supplies
optical dorsal XY **once**, at the first scored contact of each hand. The
unknown start receives no position. A future press of the other hand counts
toward the lookahead budget but supplies no movement evidence to this hand.

| Input and start | 0 future presses (95% CI) | 1 future press (95% CI) | 3 future presses (95% CI) |
|---|---:|---:|---:|
| Dorsal tip, unknown | 89.54% (83.1–94.8) | 89.61% (83.0–95.0) | 90.10% (84.0–94.9) |
| Dorsal tip, known | 89.57% (83.2–94.8) | 89.65% (83.1–95.0) | 90.14% (84.1–94.9) |
| Firmware, unknown | 80.62% (70.7–86.9) | 81.00% (71.6–86.9) | 81.83% (72.4–87.7) |
| Firmware, known | 80.66% (70.8–86.8) | 81.04% (71.5–86.9) | 81.79% (72.2–87.7) |

A known start added one net causal hit on each input. Across the first five
presses per hand, only 37 mapped observations were eligible: optical went
from 33 to 34 correct, firmware from 28 to 29. This does not test periodic
resets. With an unknown start, waiting for three presses added 15 optical
hits or 32 firmware hits over immediate decoding. The median wait was **154
ms for one press** and **467 ms for three**; the 90th percentiles were 279
and 975 ms. With three presses, firmware emitted on 1,604 negatives.

## Who moves, and who loses keys?

The motion study counts each recording once, using the reference mount. A
step joins consecutive contacts of the same hand in one continuous optical
segment, at most one second apart. Planar and vertical travel are endpoint
displacements; rotation is the 3D angle between dorsal frames. For each
person the private tables break these measurements down by physical key,
hand and ten-second block.

The questionnaire asks how many years the participant has used the ten-finger
touch system. Fifteen reported a positive value, fifteen reported zero. The
table gives the median of each group's **participant-level** statistics,
with participant-bootstrap 95% intervals.

| Movement statistic | Reports ten-finger experience (15) | Reports none (15) |
|---|---:|---:|
| Median planar step | 5.1 mm (4.5–6.3) | 7.9 mm (6.4–16.6) |
| 90th-percentile planar step | 16.1 mm (14.1–19.0) | 20.8 mm (17.8–40.1) |
| 90th-percentile vertical step | 4.9 mm (3.6–5.3) | 6.2 mm (5.0–7.7) |
| 90th-percentile rotation | 14.1° (12.9–16.0) | 16.4° (14.4–17.2) |

**All six held-out typists lost keys** when the keyboard reference was
removed. The two largest contributors accounted for 252/461 lost hits
(54.7%); the other four accounted for 209. Greater 90th-percentile planar
travel was associated with lower single-press dorsal accuracy (Spearman
ρ = −0.49), but six people cannot establish the relationship (two-sided
exact permutation p = 0.36). Only one of the six reported touch-system
experience, so the held-out split cannot estimate that group's accuracy
independently. The private `tables/people.tsv` pairs each person's travel
and exact counts; train and validation rows are identified as development
data.

## Would planting the wrists help?

Each selected stretch spans 500 ms of continuous tracking and includes at
least two presses of that hand. “Locally still” measures the greatest planar
distance from the first dorsal position in the window. “Near calibration”
measures it from the median dorsal position of that hand's early contacts.
These optical measurements select the diagnostic subset; the decoder does
not receive them.

| Condition | Eligible observations (coverage) | Dorsal tip + filter (95% CI) | Firmware + filter (95% CI) |
|---|---:|---:|---:|
| Locally still within 9.525 mm | 854 (32.3%) | 92.3% (85.4–96.6) | 79.6% (68.4–86.7) |
| Locally still within 19.05 mm | 1,800 (68.0%) | 91.4% (86.1–95.4) | 81.2% (72.2–86.5) |
| Near calibration within 9.525 mm | 860 (32.5%) | 94.9% (88.2–98.2) | 85.7% (79.3–89.0) |
| Near calibration within 19.05 mm | 1,890 (71.4%) | 92.1% (87.8–95.3) | 81.1% (72.4–85.7) |

“Rest your wrists where you calibrated” is a better instruction to test than
“keep still wherever you are.” Even in the tighter calibration neighborhood,
firmware recovered only 737/860 eligible keys, or **737/1,057 (69.7%)**
when unsupported and unavailable mapped observations were included.
Firmware emitted on 252/813 negatives in that all-press subset. Typists
were not randomly assigned to plant their wrists: key mix and typing style
also differ between these stretches.

## How to interpret and reproduce the results

- **Protocol.** The 20 train, four validation and six test participants are
  disjoint. Each mount uses its earliest three usable taps per class before
  40% of the recording (including the 12 ms margin). A routed head needs two
  supported classes. Scoring starts 100 ms after the midpoint. The 3,162 mapped
  and 3,600 negative observations are 1,581 and 1,800 distinct physical
  presses respectively. The common panel refits on common support. The
  bootstrap enumerates all 46,656 resamples of the test participants.
- **Observation model.** The single-press heads reuse [Lane J's calibration
  and encoders](../../training/ladder/evaluate.py). A ridge fit per hand and
  finger predicts the planar fingertip-to-dorsum vector from the current input.
  Only training people supply optical targets. Keyboard centers start from the
  study's registered table and use median training contact locations for
  observed keys, including the spacebar. The test user's only calibration
  inputs are labeled tip or firmware observations.
- **State.** Each hand carries a 31 × 31 grid of planar offsets at 7.62 mm
  spacing. Early named taps locate its center. The unknown start is uniform
  over this bounded region, not over arbitrary locations in space. The known
  start uses a one-cell Gaussian around the supplied XY. At a press, each
  candidate key implies a hand location: key center minus relative reach.
  The filter combines that spatial likelihood with the calibrated posture
  likelihood, with equal key priors. A negative candidate supplies no spatial
  constraint. A gap longer than one second returns the belief to uniform, never to the
  true position. There is no dictionary, preceding-key input or key-frequency
  score. [Grid and fixed-lag equations](../../training/hand-relative/decoder.py)
- **Motion.** The uncued transition is a zero-mean random walk. The cued
  transition predicts displacement from signed and unsigned angular change,
  the difference between late and early mean acceleration, and acceleration
  RMS about its mean. A training-only ridge fit supplies the shift; missing
  intervals supply no shift. Optical motion uses dorsal derivatives delayed
  by four source rows. The firmware input uses only the dorsal board between
  the two press receipts. Validation chose the spatial weight and walk width
  before test scoring; the cue comparisons keep them fixed. The shorter
  [200 ms contact-window experiment](../../training/hand-relative/evidence/contact-windows.json)
  recovered 7.06 optical points (1.43–14.89) and 3.40 firmware points
  (0.34–10.34).
- **Timing and scope.** Zero lookahead means no subsequent observed press.
  J's contact-time optical fingertip is an offline smoothed snapshot. The
  corrected v3 firmware windows end at or before the press, but this study did
  not regenerate those streams with J's four-row source delay. The v3
  single-press result is 2,030/2,647 (76.7%); J's was 1,991/2,647 (75.2%).
  The 39 additional baseline hits are **not a filter gain**. A follow-up
  would move the fingertip observation two optical rows earlier and the
  firmware cutoff four rows earlier. It stopped before scoring because the
  input copy lacked its frozen manifest. The effect of those earlier
  observations is unknown. All scores assume the press time and acting
  finger are given; none measure end-to-end typing on a passive surface.

Use the [How We Type v2](https://doi.org/10.5281/zenodo.4047775) motion archive,
keyboard coordinates and `Background.xlsx` (Feit, Weir and Oulasvirta, CHI
2016; CC BY-NC 4.0). Run with Python 3.12, NumPy 1.26.4, pandas 2.2.3 and
openpyxl 3.1.5. Mount `ik-recorded-sessions-v3` at `/frozen` and use private
paths outside the checkout for the source data, derived arrays, and tables.

```sh
export TWIN_MOCAP_DIR=/private/library OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python twin/mocap/build-sessions.py /private/motion.zip
python training/hand-relative/prepare.py /frozen "$TWIN_MOCAP_DIR/sessions-v1" /private/hand-sidecars
python training/hand-relative/study.py /frozen /private/hand-sidecars \
  /private/keyboard_flat_coordinates.csv /private/Background.xlsx \
  /private/interpress.json /private/tables
```

The source hashes and execution record (`training/hand-relative/evidence/execution.json`, private run artifact)
identify the data used in this run. The [aggregate evidence](../../training/hand-relative/evidence/interpress.json)
contains exact counts, all cue ablations, paired intervals, and subset coverage
intervals. Private volume `ik-hand-relative-lane-p-v1` retains `tables/people.tsv`,
`tables/people-keys.tsv` and `tables/people-time.tsv` for the individual
results. The source recordings and individual tables do not belong in the repository.

## Verdict

**7.71 of 17.42 points came back with an ideal relative tip, but only 0.60
points came back with the original emission decisions.** Firmware gained
3.93 points when allowed to emit more and showed no gain at fixed emissions.
Keeping the wrist near calibration helped on a subset but did not meet the
95% key-accuracy target. **Do not skip the position sensor on this evidence.**
Test the same physical wearable with and without a surface reference.
Match the false-key rate on separate calibration data, freeze both settings,
then score the same typists with planted and freely moving wrists.
