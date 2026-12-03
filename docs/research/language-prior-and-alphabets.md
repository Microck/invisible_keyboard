# Language help and smaller alphabets

**No tested language model reaches 20 effective WPM with under 5% uncorrected error.** On the continuous decoder, no language help gives **3.05 WPM** (95% interval 0.97 to 5.78). The best assisted point estimate is **2.98** (0.92 to 5.69), using 9,992 bytes and immediate commit. With tap time and finger supplied, the no-help baseline is **9.29 WPM** (3.66 to 16.66). A nearly 1 MB prior reaches **9.54** (3.70 to 17.32) by waiting for a word boundary, with **57.0%** first-pass character error.

The bottleneck is visible without choosing a language model. Only **845 of 3,162** continuous targets have their intended key available at any qualifying event on the correct hand within the timing window. Even if an oracle chose all 845, never emitted elsewhere, and never waited, it would score at most **6.05 WPM** (2.45 to 10.17). With oracle contact and finger, the calibrated candidate set contains 2,647 targets, giving **18.96 WPM** (11.19 to 27.83) under the same optimistic assumptions. These are bounds on reranking the frozen candidates on this workload. A decoder that invents events, completes words, or changes the detector is a different experiment.

On the same six people, adding the 100 kB prior with immediate commit changes E by **−0.11 WPM** [−0.22, −0.03]. Delaying one key changes E by −0.12 [−0.27, −0.01] and I by +0.13 [−0.26, +0.66]. The paired intervals distinguish a small loss on E from an uncertain gain with the oracles.

## All options on the same clock

Six held-out typists, two virtual mounts per person, three early calibration presses per supported key. The 3,162 targets come from 1,581 distinct physical presses. There are also 3,600 negative contacts. The pooled clock is 1,675.528 seconds, or 22.65 offered WPM. **E** is continuous. **I** gets contact, hand and acting finger. **Ridge** gets contact and hand but estimates the finger. Those oracles are unavailable to E.

Entries are pooled estimate [95% person-cluster interval]. “Exact” uses **all intended targets**, including misses. “Error” is the first-pass edit distance divided by reference length; extras can take it above 100%. For a reduced alphabet, effective WPM means *groups of five command symbols per minute*, not words of prose. The bits/s column gives their corrected payload at the observed symbol mix.

The target is mapped Core-28, not the original sentence. A physical letter struck by a noncanonical finger is a negative. Only 3,162 of the 5,726 physical Core-28 contacts survive as targets; the missing letters and spaces break up words. The language results describe that published workload, not intact copy typing at the typists' original cadence.

| Source | Decoder and commit | Exact % | Error % | Effective WPM | Command bits/s |
|---|---|---:|---:|---:|---:|
| Strict production admission | All 24 test hand fits rejected, implied | 0 [0, 0] | 100 [100, 100] | 0 [0, 0] | |
| E | **No help, 28 keys** | 23.6 [13.3, 31.4] | 71.6 [54.4, 112.6] | **3.05 [0.97, 5.78]** | |
| E | 10 kB, now | 23.1 [12.6, 31.1] | 72.0 [54.9, 112.7] | 2.98 [0.92, 5.69] | |
| E | 10 kB, next key | 22.7 [11.8, 31.1] | 72.1 [55.0, 112.6] | 2.93 [0.87, 5.64] | |
| E | 10 kB, word end | 22.7 [11.7, 31.1] | 72.0 [54.9, 112.7] | 2.92 [0.88, 5.65] | |
| E | 100 kB, now | 22.9 [12.4, 31.0] | 72.1 [55.1, 112.8] | 2.95 [0.90, 5.64] | |
| E | 100 kB, next key | 22.7 [12.2, 31.1] | 71.5 [55.0, 110.7] | 2.94 [0.91, 5.60] | |
| E | 100 kB, word end | 22.7 [12.5, 30.7] | 71.9 [55.0, 111.9] | 2.93 [0.92, 5.59] | |
| E | 1 MB, now | 22.9 [12.3, 31.0] | 72.2 [55.1, 112.9] | 2.95 [0.89, 5.65] | |
| E | 1 MB, next key | 22.6 [11.8, 31.2] | 71.7 [55.3, 110.8] | 2.92 [0.90, 5.62] | |
| E | 1 MB, word end | 22.6 [12.1, 31.1] | 71.8 [55.1, 111.6] | 2.91 [0.88, 5.54] | |
| E | 2 hands, no LM | 27.0 [16.3, 35.9] | 46.6 [30.9, 82.7] | 3.56 [1.21, 6.68] | 0.29 [0.10, 0.55] |
| E | 10 fingers, no LM | 26.3 [16.0, 35.4] | 59.9 [45.4, 95.7] | 3.46 [1.17, 6.51] | 0.77 [0.19, 1.50] |
| E | 22 finger/row classes, no LM | 25.1 [14.6, 34.0] | 67.0 [50.6, 106.0] | 3.28 [1.06, 6.16] | 0.97 [0.27, 1.85] |
| E | 16 learned classes, no LM | 25.6 [15.4, 34.1] | 62.9 [48.0, 98.7] | 3.35 [1.13, 6.33] | 0.85 [0.23, 1.60] |
| E | Finger dictionary, word end | 0.3 [0.0, 0.7] | 98.3 [96.0, 100.0] | 0.06 [0.00, 0.20] | |
| I | **No help, 28 keys** | 60.8 [47.0, 68.0] | 63.1 [45.8, 97.2] | **9.29 [3.66, 16.66]** | |
| I | 10 kB, now | 58.9 [44.4, 65.8] | 60.5 [44.9, 91.9] | 9.21 [3.54, 16.77] | |
| I | 10 kB, next key | 59.8 [44.2, 66.7] | 59.9 [44.0, 92.3] | 9.33 [3.53, 17.11] | |
| I | 10 kB, word end | 60.2 [45.3, 66.9] | 60.6 [44.4, 93.7] | 9.38 [3.61, 17.12] | |
| I | 100 kB, now | 57.7 [41.8, 65.3] | 58.7 [44.6, 87.4] | 9.20 [3.44, 16.96] | |
| I | 100 kB, next key | 59.2 [43.1, 66.5] | 57.9 [43.4, 87.5] | 9.42 [3.56, 17.25] | |
| I | 100 kB, word end | 59.5 [44.5, 66.6] | 58.6 [43.3, 88.9] | 9.42 [3.56, 17.10] | |
| I | 1 MB, now | 56.7 [41.1, 64.4] | 56.7 [43.4, 84.1] | 9.27 [3.49, 17.04] | |
| I | 1 MB, next key | 56.8 [41.3, 64.2] | 57.0 [43.4, 84.7] | 9.24 [3.51, 16.80] | |
| I | 1 MB, word end | 59.0 [44.3, 65.8] | 57.0 [42.9, 86.0] | 9.54 [3.70, 17.32] | |
| I | 2 hands, no LM | 75.3 [64.0, 84.3] | 42.3 [27.8, 71.7] | 12.76 [5.48, 22.13] | 1.06 [0.45, 1.80] |
| I | 10 fingers, no LM | 75.3 [64.0, 84.3] | 48.9 [33.8, 79.1] | 12.76 [5.48, 22.13] | 2.83 [0.96, 5.23] |
| I | 22 finger/row classes, no LM | 68.6 [55.9, 76.7] | 55.6 [39.6, 88.4] | 11.08 [4.55, 19.56] | 3.29 [1.16, 5.89] |
| I | 16 learned classes, no LM | 72.3 [61.7, 80.2] | 51.7 [36.7, 81.9] | 11.99 [5.14, 20.71] | 3.03 [1.08, 5.44] |
| Ridge | 10 finger commands, no LM | 81.1 [65.4, 88.9] | 92.6 [54.3, 166.7] | 9.71 [3.49, 19.31] | 2.15 [0.59, 4.56] |
| Ridge | Finger dictionary, word end | 6.2 [0.3, 13.4] | 94.0 [86.8, 99.7] | 1.27 [0.06, 3.72] | |

### Why a delay is expensive

A word boundary is a **predicted Space**, never a reference Space. At one-key delay the decoder can revise an action until the next observed event. The word policy can revise the pending word, then flushes at a predicted Space or explicit end-of-input. At 100 kB the median/p95 delay for E is **0.25/1.93 seconds** for the next event and **54.7/141.9 seconds** for word end. I gives **0.15/0.56 seconds** and **78.0/142.2 seconds** respectively. “Now” has zero *additional* delay after the underlying sensor decision. Of 728 physical spaces in the scored contacts only 104 are canonical mapped targets. Unassisted E emitted 45 spaces in total; I emitted none.

These are not live corrected typing speeds. The scorer associates a delayed letter with its original sensor event so waiting does not artificially turn it into a miss. The WPM projection does not add time to notice an error or stall the typist at a word boundary. If the user waits for feedback, the word-end rows are optimistic.

At 100 kB, **2,425 of 3,110** E outputs and **all 3,245** I outputs in word mode were still pending when the recording ended. They were credited by the final flush. That policy cannot provide useful word-by-word feedback on these streams.

## What survives a smaller alphabet?

Collapsing the confusion matrix helps where a tap has already been found. For 10 finger symbols E gets **833 of 853** matched mapped emissions correct (97.7%, interval 95.1 to 100). It still misses **2,309** targets and emits **2,267** extras. The separate ridge owner, with contact and hand given, gets 2,564 right, 122 wrong, misses 476, and emits 2,697 symbols on negative contacts. Its 81.1% all-target accuracy cannot be transferred to a continuously listening command palette. I's high hand/finger scores partly reflect receiving those labels at its input.

| Code | What a symbol could mean | What the grouping does |
|---|---|---|
| 2 hands | Previous/next | Retains only the hand. A wrong-side motion or an extra activation still matters. |
| 10 fingers | Up to ten explicit commands, or a digit in a word signature | One class per digit and hand. No left-thumb Backspace target was available for testing, so measured coverage is not ten proven commands. |
| 22 finger/row classes | More menu actions, or a small symbol palette | Merges same-row pairs under each index finger, e.g. R/T and F/G. It keeps both thumb actions distinct. |
| 16 learned classes | A gesture vocabulary, with labels users would have to learn | Merges same-hand letters with the highest normalized cross-confusion on **validation** until 16 classes remain. Groups include B/F/G/R/T/V, H/U/Y, I/K, L/O, M/N, C/D and S/W. |

The main table's payload rate is marginal input entropy in bits per symbol times the modeled corrected symbols/second. It charges misses and insertions; it is not an estimate of the entropy of natural prose. As a second measure, give the receiver the target clock and retain erasures as output symbols. Empirical mutual information `I(intended; observed) × N/T` for E is **0.53** [0.20, 0.88] bits/s for hand, **1.34** [0.42, 2.32] for finger, **1.65** [0.53, 2.78] for finger/row, and **1.40** [0.45, 2.38] for the learned alphabet. This synchronized diagnostic ignores insertions and has finite-sample bias. Chords would need recordings of deliberately simultaneous taps; collapsing successive single-key labels cannot establish chord accuracy.

### T9-style word disambiguation

The **100,000-byte dictionary** contains 12,453 words in corpus-frequency order. It converts each sensed finger sequence into the most frequent word with exactly that signature. A predicted thumb delimiter or end-of-input closes the sequence. An unknown sequence produces no guessed letters. The lookup never uses the reference, backfills missing fingers, or obtains word breaks from the scorer.

* **Dictionary only:** on 1,060 normalized word tokens in the held-out people's original prompts, perfect canonical digit sequences and boundaries put the intended word first **74.1%** [66.4, 79.9] of the time and in the top three **82.9%** [73.0, 90.5]. Vocabulary coverage was 83.1%. A suggestion list could resolve some collisions; no selection time was measured.
* **Measured fingers, supplied boundaries:** the scored streams contain 358 word observations bracketed by physical Space, with letters only and no missing annotation between their boundaries. With the canonical signature, 77.7% [57.3, 84.6] are the first dictionary choice. With measured ridge fingers, that drops to **5.6%** [0.6, 17.9]; top three gives 6.7% [0.6, 21.4]. Only 14.5% of these words used canonical fingers on all letters.
* **Streaming:** the continuous E dictionary produces only nine exact keys and **0.06 WPM**. At known contacts the ridge dictionary reaches **1.27 WPM**. Neither supervised word breaks nor an exact-finger lookup is evidence of a working T9 keyboard.

## When the prior changes a right key to a wrong one

How We Type released its sentence condition, not its random/mixed conditions. The following is a **constructed stress test**, not people typing secrets or code. Within each person's mount, draw held-out mapped presses without replacement for each condition. Keep each event's actual key and full Lane I posterior, including compulsory abstentions. Assemble fixed names and lowercase identifiers only when the person supplies every letter. Synthetic ten-letter passcodes sample uniformly among still-available letter classes. Shuffled tokens permute recorded letters and preserve their approximate frequencies. Reset the beam for each token; compare the 100 kB word-end prior against the same calibrated sensor scores with no prior.

| Constructed input | People; characters | Prior surprise, bits/char | Sensor → assisted exact % | Paired change, points [95% interval] | Right→wrong / wrong→right |
|---|---:|---:|---:|---:|---:|
| Common words | 5; 130 | 2.48 | 76.9 → 87.7 | +10.8 [6.3, 15.0] | 0 / 14 |
| Names | 3; 102 | 6.75 | 70.6 → 64.7 | −5.9 [−9.0, −2.4] | 9 / 3 |
| Code identifiers | 4; 90 | 6.67 | 60.0 → 54.4 | −5.6 [−21.4, 2.4] | 9 / 4 |
| Synthetic passcodes | 6; 940 | 8.68 | 58.9 → 52.9 | −6.1 [−8.9, −2.1] | 86 / 29 |
| Shuffled strings | 6; 3,000 | 8.43 | 62.7 → 56.8 | −5.9 [−7.8, −4.1] | 281 / 104 |

The prior repaired common words. In each unfamiliar condition it turned more right keys wrong than it fixed. The interval for identifiers includes no difference. Both mounts share the same underlying physical presses; intervals resample only people who could supply the requested text. These tests contain no uppercase, numbers or punctuation and do not reproduce the motion of typing an unfamiliar sequence. A physical follow-up should use prompted, newly generated tokens, never actual passwords.

## How to reproduce the comparison

1. **Inputs.** The private `ik-recorded-sessions-v3` volume has manifest SHA-256 `25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07`. The [extractor](../../training/language-prior/sensors.py) verifies the files it reads and the history/stream bindings. The 20/4/6 participant split and three early taps per supported key are unchanged. Score after `duration / 2 + 0.1 s`. The second mount uses the same motion, not another person. The digital twin supplies the IMUs; there is no hardware or observed correction behavior in this study.
2. **Per-event evidence.** E uses its frozen three-shot head, supported mask, weight 6, 0.85 event threshold and 40 ms refractory period. Keep each peak's full conditional slot distribution and no-tap probability at its real confirmation receipt. Never fill gaps from annotations. I uses its frozen 200 ms reach encoder and personal shrinkage head. Convert squared centroid distances to logits relative to the nearest distance, scaled by the sum of the nearest two distances. Keep its negative class when supported; invalid windows and absent heads are forced blank. E and I reproduce the published v3 counts (`training/evidence/recorded-session/review-findings.json`, private run artifact) exactly: `(correct, wrong, miss, extra)` = `(746,107,2309,2267)` and `(1921,459,782,1062)`. Lane L's 2.64/9.22 WPM used the earlier replay.
3. **Independent corpus.** Train on eight public-domain books from the [NLTK Gutenberg selection](https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/gutenberg.xml) and on the Finnish public-domain editions of [Seitsemän veljestä](https://github.com/GITenberg/Seitsem-n-veljest-Kertomus_11940/blob/7e905f2a4022891ed61c01b3e29724f7d9b411e4/metadata.yaml), [Hanna](https://github.com/GITenberg/Hanna_13140/blob/07a83a18c2f0e18940007901c187a61dda6ff93f/metadata.yaml) and [Agnes](https://github.com/GITenberg/Agnes_10492/blob/c3644afe7219f8145685536f575695991d93eec9/metadata.yaml). Case-fold, remove diacritics and normalize to letters and spaces for both corpus and audit. This does not make accented keys available. English contributed 4,329,793 normalized characters; Finnish 984,401, given weight four. The held-out prompts have four Finnish and two English recordings by participant. The validation distribution was one Finnish and three English. Language is never passed to the decoder.
4. **Overlap audit.** The separately published [typing logs](https://doi.org/10.5281/zenodo.4047775) contain the displayed stimuli and final typed transcriptions. Drop any book sentence/paragraph containing a complete normalized stimulus or transcription on word boundaries. Search all 30 participants, including 111 distinct held-out strings. Removed **30** matching units; **zero** of the remaining 45,410 English and 16,345 Finnish units matched. No n-gram crosses unit boundaries. Common words and partial phrases can and should still overlap. The corpus checks exclude text; they do not supply test words or counts to either model.
5. **Packing and fusion.** [The packed prior](../../training/language-prior/language.py) keeps the most frequent contexts of up to five preceding characters and backs off to shorter suffixes. Each context occupies 31 bytes: a four-byte ID and 27 quantized log probabilities. Actual payloads with header: **9,992**, **99,985**, and **999,977 bytes**. Add the separate 28,497-byte E or 19,194-byte I sensor export, personal head and working memory. An eight-hypothesis beam scores sensor log posterior plus a weight times `log P(char | context) − log P(char)`. Blank does not advance the text. Backspace edits it. The Python reference and its pending word buffer are not a measured MCU RAM or latency budget.
6. **Selection.** The [study driver](../../training/language-prior/study.py) fits a temperature and blank offset on validation by log loss. The probability-only E rule abstained everywhere on validation. Choose the decision blank cost for Lane L's utility instead: at 100 kB, immediate commit, try offsets −3, −1.5, −0.5, 0, 0.5, 1, 1.5, 3 and prior weights 0, 0.125, 0.25, 0.5, 1, 2. Keep the best zero and best positive settings separately. Fixed positive weight: **0.125** for both heads; E temperature 4, decision offset −1.5; I temperature 0.25, offset 0. Validation favored no prior on E (3.98 vs 3.90 WPM) and the weak prior on I (9.27 vs 9.52). Held-out no-language controls using either decision offset gave the same rounded WPM as the upstream heads; one tied I event changes under argmax. Sizes and delays share the locked settings. The held-out maximum across nine assisted rows is descriptive, not a separately validated model choice.
7. **Metrics.** The [scorer](../../training/language-prior/measures.py) matches E greedily, same hand, within 15 ms of contact plus 12 ms, once per event. Negative contacts and unmatched outputs count as extras. For I the contact identifies the event, never its target for decoding. With `N` targets, `C` exact keys, `M` total emissions and `T` wall seconds, Lane L's estimate is `(12 N/T) × C/(N+M−C)`. It assumes immediate recognition, immediate retries through the same distribution, and a reliable one-interval Backspace. First-pass error sums Levenshtein distances per displayed recording, divided by total reference length. The 5% criterion ultimately needs the wearer's final text after corrections. For intervals, resample contributing people with both conditions intact, pool counts before division and take the 2.5/97.5 percentiles. The main table uses all `6^6` possible ordered draws. Six people give wide intervals; they do not establish population performance.

Run on the Modal profile containing the frozen v3 volume, from a jj workspace with the pinned Lane E, I and L revisions. No Bazel build is needed. The input volume mounts read-only. Intermediate per-wearer posteriors stay on the private task volume; only the [aggregate report](../../training/language-prior/aggregate.json) belongs in source control.

```sh
export MODAL_PROFILE="$(modal profile current)"
modal run training/language-prior/modal-run.py --phase extract
modal run training/language-prior/modal-run.py --phase score --output training/language-prior/aggregate.json
```

Motion and typing logs: Anna Maria Feit, Daryl Weir and Antti Oulasvirta, *How We Type*, CHI 2016, CC BY-NC 4.0. The archive's [readme](https://zenodo.org/records/4047775/files/Readme.txt) identifies the released conditions.

**Run record.** CPU only. Modal reported **$0.00549931** against the $5 cap. All six `ik-lane-o-language-prior` apps stopped with zero tasks. No Raft box was created. The private event cache is `ik-lane-o-language-v3`; the shared v3 input volume was read-only. No previously existing repository file changed.

## Recommendation

**Keep literal typing as the default. Do not spend another 990 kB on this reranker.** Improving detection and calibration coverage offers more headroom than changing the language prior. If commands are useful in their own right, first test ten deliberate finger commands with an independent contact trigger and negative-motion exposure; count false commands per hour. For text, collect intact, language-matched phrases and unfamiliar literal strings on the physical rig with real correction and a reliable Space. **No tested model size meets the 20 WPM and under 5% error bar on the continuous pipeline.**
