# Continuous joint decoder hardware sweep

Each row covers the same 3,162 mapped contacts and 3,600 noncanonical contacts from six held-out people and two mounts. The detector reads the latest 16 frames of each valid 200 Hz hand stream. Each slot receives its first three usable taps with press plus 12 ms before 40% of the recording. Scoring starts 100 ms after the midpoint. Each press can consume the nearest unused same-hand emission within 15 ms of press plus 12 ms. The slot head, confidence threshold of 0.85 and 40 ms refractory period use Lane E's published policy. The shared model uses seed 63183 and the renderer uses seed 3109. [Joint adapter](joint.py) · [Hardware experiment](../../docs/research/hardware-design-sweep.md)

Exact and same-finger wrong show counts, percentages of all mapped contacts and 95% intervals. Each interval resamples six participant clusters 10,000 times with seed 4271, keeping both mounts together. Unmatched counts emitted keys without a matching contact. Keys on negatives counts emissions matched to noncanonical contacts. Exact F1 is twice exact keys divided by mapped contacts plus all emissions. Descriptive ranks use held-out exact keys, then fewer unmatched emissions and configuration name. The dagger marks theoretical bus service above 400 kHz capacity.

## Nine configuration-specific fits

The same 20 training participants supply generated samples for 1,800 sparse and 3,600 dense updates per supported configuration. Sparse background uses a regular subsample of valid frames at least 75 ms from every press. The 104 Hz condition yields no valid training windows and abstains throughout. Each row uses the archived operating point. Matched model digests, counts and intervals (`training/hardware-sweep/joint-matched.json`, private run artifact)

| Rank | IMU and ODR | Finger site / reference | Exact | Same-finger wrong | Abstained | Unmatched | Keys on negatives | Exact F1 |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | LSM6DS3TR-C 208 | proximal / dorsum | 689 (21.8%, 14.8 to 28.2) | 98 (3.1%, 1.3 to 6.4) | 2356 | 2042 | 547 | 21.0% |
| 2 | LSM6DS3TR-C 416† | proximal / dorsum | 683 (21.6%, 12.3 to 28.5) | 82 (2.6%, 0.9 to 5.2) | 2378 | 1986 | 486 | 21.3% |
| 3 | LSM6DSV16X 240 | proximal / dorsum | 680 (21.5%, 16.2 to 28.2) | 69 (2.2%, 0.9 to 4.6) | 2402 | 2011 | 417 | 21.4% |
| 4 | BMI270 200 | proximal / dorsum | 653 (20.7%, 13.4 to 26.1) | 69 (2.2%, 0.9 to 4.6) | 2425 | 1852 | 349 | 21.4% |
| 5 | LSM6DSV80X 240 | proximal / dorsum | 589 (18.6%, 11.9 to 24.8) | 76 (2.4%, 0.7 to 5.5) | 2484 | 1711 | 302 | 20.1% |
| 6 | LSM6DS3TR-C 208 | middle / dorsum | 577 (18.2%, 14.0 to 21.5) | 54 (1.7%, 0.6 to 3.8) | 2516 | 1703 | 360 | 19.7% |
| 7 | LSM6DS3TR-C 208 | distal / dorsum | 532 (16.8%, 11.1 to 22.8) | 41 (1.3%, 0.4 to 2.6) | 2577 | 2009 | 339 | 17.5% |
| 8 | LSM6DS3TR-C 208 | proximal / wrist | 431 (13.6%, 6.8 to 20.6) | 133 (4.2%, 2.3 to 7.3) | 2590 | 1679 | 335 | 15.0% |
| 9 | LSM6DS3TR-C 104 | proximal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |

## Validation-selected hardware

The primary oracle study selected this design from 48 bus-feasible configurations using the four validation participants. With render seed 3109 and fit seed 1703, it scored 1,555/2,606 exact oracle keys and 1,087 emissions on validation negatives. Ties favor fewer such emissions, then configuration name. The row below gives the configuration-specific joint model on the six test participants.

| Rank | IMU and ODR | Finger site / reference | Exact | Same-finger wrong | Abstained | Unmatched | Keys on negatives | Exact F1 |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | BMI270 200 | middle / dorsum | 665 (21.0%, 15.0 to 25.8) | 48 (1.5%, 0.4 to 3.8) | 2434 | 2042 | 367 | 21.1% |

The full matched grid has 54 fitted encoders and 18 conditions without usable training windows. Each condition retains all mapped test contacts.

<details>
<summary>All 72 matched configurations, ranked by exact keys</summary>

| Rank | IMU and ODR | Finger site / reference | Exact | Same-finger wrong | Abstained | Unmatched | Keys on negatives | Exact F1 |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | BMI270 400† | proximal / dorsum | 718 (22.7%, 13.6 to 29.4) | 83 (2.6%, 1.3 to 4.8) | 2345 | 2101 | 369 | 22.3% |
| 2 | LSM6DSV80X 240 | middle / dorsum | 702 (22.2%, 17.6 to 26.7) | 66 (2.1%, 0.7 to 4.9) | 2378 | 2242 | 391 | 21.3% |
| 3 | LSM6DS3TR-C 416† | middle / dorsum | 700 (22.1%, 16.7 to 28.3) | 63 (2.0%, 0.6 to 5.0) | 2378 | 1972 | 381 | 22.2% |
| 4 | LSM6DSV16X 480† | middle / dorsum | 700 (22.1%, 15.9 to 27.3) | 65 (2.1%, 0.7 to 4.8) | 2381 | 2206 | 414 | 21.3% |
| 5 | LSM6DS3TR-C 208 | proximal / dorsum | 689 (21.8%, 14.8 to 28.2) | 98 (3.1%, 1.3 to 6.4) | 2356 | 2042 | 547 | 21.0% |
| 6 | LSM6DS3TR-C 416† | proximal / dorsum | 683 (21.6%, 12.3 to 28.5) | 82 (2.6%, 0.9 to 5.2) | 2378 | 1986 | 486 | 21.3% |
| 7 | LSM6DSV16X 240 | proximal / dorsum | 680 (21.5%, 16.2 to 28.2) | 69 (2.2%, 0.9 to 4.6) | 2402 | 2011 | 417 | 21.4% |
| 8 | LSM6DSV80X 480† | proximal / dorsum | 675 (21.3%, 15.4 to 28.3) | 77 (2.4%, 1.1 to 4.8) | 2398 | 2034 | 351 | 21.4% |
| 9 | BMI270 200 | middle / dorsum | 665 (21.0%, 15.0 to 25.8) | 48 (1.5%, 0.4 to 3.8) | 2434 | 2042 | 367 | 21.1% |
| 10 | LSM6DSV80X 480† | distal / dorsum | 660 (20.9%, 14.3 to 26.2) | 42 (1.3%, 0.5 to 3.1) | 2442 | 2375 | 382 | 19.9% |
| 11 | BMI270 200 | proximal / dorsum | 653 (20.7%, 13.4 to 26.1) | 69 (2.2%, 0.9 to 4.6) | 2425 | 1852 | 349 | 21.4% |
| 12 | LSM6DSV16X 240 | distal / dorsum | 652 (20.6%, 12.5 to 26.7) | 35 (1.1%, 0.1 to 3.7) | 2467 | 1898 | 346 | 21.4% |
| 13 | LSM6DS3TR-C 416† | distal / dorsum | 635 (20.1%, 12.8 to 28.7) | 39 (1.2%, 0.9 to 1.7) | 2474 | 2312 | 426 | 19.3% |
| 14 | BMI270 400† | distal / dorsum | 627 (19.8%, 11.4 to 27.7) | 28 (0.9%, 0.2 to 2.0) | 2496 | 2203 | 391 | 19.5% |
| 15 | BMI270 400† | middle / dorsum | 611 (19.3%, 15.1 to 22.0) | 58 (1.8%, 0.5 to 4.8) | 2479 | 1635 | 336 | 21.0% |
| 16 | LSM6DSV16X 240 | middle / dorsum | 606 (19.2%, 13.8 to 23.0) | 47 (1.5%, 0.6 to 3.3) | 2495 | 1963 | 358 | 19.7% |
| 17 | LSM6DSV80X 480† | middle / dorsum | 600 (19.0%, 13.5 to 22.7) | 46 (1.5%, 0.3 to 4.1) | 2500 | 1578 | 376 | 20.8% |
| 18 | LSM6DSV16X 480† | distal / dorsum | 599 (18.9%, 11.1 to 24.2) | 34 (1.1%, 0.4 to 2.1) | 2517 | 1883 | 310 | 20.0% |
| 19 | BMI270 200 | middle / wrist | 596 (18.8%, 14.8 to 24.4) | 67 (2.1%, 0.6 to 5.4) | 2490 | 2180 | 411 | 18.6% |
| 20 | LSM6DSV80X 240 | proximal / dorsum | 589 (18.6%, 11.9 to 24.8) | 76 (2.4%, 0.7 to 5.5) | 2484 | 1711 | 302 | 20.1% |
| 21 | LSM6DSV16X 480† | distal / wrist | 586 (18.5%, 11.7 to 25.8) | 63 (2.0%, 1.0 to 3.2) | 2510 | 2310 | 443 | 17.8% |
| 22 | LSM6DSV16X 480† | proximal / dorsum | 585 (18.5%, 11.2 to 26.0) | 41 (1.3%, 0.5 to 2.6) | 2526 | 1902 | 368 | 19.3% |
| 23 | BMI270 200 | distal / dorsum | 583 (18.4%, 12.9 to 23.1) | 50 (1.6%, 0.3 to 4.2) | 2520 | 1915 | 356 | 19.2% |
| 24 | LSM6DS3TR-C 208 | middle / dorsum | 577 (18.2%, 14.0 to 21.5) | 54 (1.7%, 0.6 to 3.8) | 2516 | 1703 | 360 | 19.7% |
| 25 | LSM6DSV16X 480† | middle / wrist | 569 (18.0%, 12.2 to 21.7) | 56 (1.8%, 0.5 to 5.0) | 2523 | 1832 | 372 | 19.0% |
| 26 | LSM6DSV16X 240 | middle / wrist | 546 (17.3%, 14.1 to 20.5) | 66 (2.1%, 0.7 to 5.4) | 2543 | 1974 | 416 | 17.7% |
| 27 | LSM6DSV80X 240 | distal / dorsum | 534 (16.9%, 10.2 to 23.5) | 42 (1.3%, 0.3 to 3.5) | 2576 | 1915 | 404 | 17.6% |
| 28 | LSM6DS3TR-C 416† | middle / wrist | 533 (16.9%, 9.5 to 23.5) | 61 (1.9%, 0.6 to 4.5) | 2563 | 1736 | 371 | 18.2% |
| 29 | LSM6DS3TR-C 208 | distal / dorsum | 532 (16.8%, 11.1 to 22.8) | 41 (1.3%, 0.4 to 2.6) | 2577 | 2009 | 339 | 17.5% |
| 30 | LSM6DSV80X 480† | distal / wrist | 530 (16.8%, 8.8 to 25.0) | 34 (1.1%, 0.4 to 1.8) | 2593 | 2153 | 414 | 16.8% |
| 31 | LSM6DS3TR-C 208 | middle / wrist | 519 (16.4%, 10.6 to 22.3) | 65 (2.1%, 0.8 to 4.6) | 2568 | 1717 | 354 | 17.8% |
| 32 | BMI270 400† | proximal / wrist | 501 (15.8%, 9.3 to 22.6) | 90 (2.8%, 1.8 to 3.7) | 2560 | 1791 | 412 | 16.8% |
| 33 | LSM6DSV16X 240 | distal / wrist | 494 (15.6%, 8.9 to 22.7) | 59 (1.9%, 1.0 to 2.8) | 2606 | 1799 | 404 | 16.7% |
| 34 | BMI270 200 | proximal / wrist | 479 (15.1%, 10.8 to 18.6) | 84 (2.7%, 1.7 to 4.1) | 2599 | 1759 | 381 | 16.3% |
| 35 | BMI270 400† | distal / wrist | 479 (15.1%, 9.5 to 22.0) | 36 (1.1%, 0.4 to 2.1) | 2639 | 1840 | 428 | 16.1% |
| 36 | LSM6DSV16X 480† | proximal / wrist | 474 (15.0%, 6.5 to 21.6) | 108 (3.4%, 2.2 to 5.0) | 2573 | 1751 | 323 | 16.3% |
| 37 | LSM6DSV80X 240 | proximal / wrist | 469 (14.8%, 9.4 to 20.2) | 105 (3.3%, 1.7 to 5.3) | 2583 | 1790 | 346 | 16.0% |
| 38 | LSM6DSV80X 480† | proximal / wrist | 466 (14.7%, 9.2 to 21.3) | 107 (3.4%, 1.8 to 7.0) | 2583 | 1549 | 329 | 16.6% |
| 39 | LSM6DSV80X 480† | middle / wrist | 463 (14.6%, 11.0 to 17.6) | 57 (1.8%, 0.5 to 4.8) | 2639 | 1683 | 333 | 16.2% |
| 40 | LSM6DS3TR-C 416† | proximal / wrist | 461 (14.6%, 7.8 to 19.9) | 128 (4.0%, 2.2 to 7.9) | 2564 | 1587 | 349 | 16.2% |
| 41 | BMI270 200 | distal / wrist | 458 (14.5%, 7.7 to 22.6) | 56 (1.8%, 1.0 to 2.8) | 2646 | 1986 | 377 | 15.2% |
| 42 | LSM6DSV16X 240 | proximal / wrist | 457 (14.5%, 8.4 to 22.6) | 85 (2.7%, 1.1 to 5.9) | 2614 | 1625 | 405 | 15.9% |
| 43 | LSM6DS3TR-C 208 | distal / wrist | 441 (13.9%, 7.5 to 22.4) | 62 (2.0%, 0.8 to 3.5) | 2658 | 1729 | 441 | 15.1% |
| 44 | LSM6DS3TR-C 208 | proximal / wrist | 431 (13.6%, 6.8 to 20.6) | 133 (4.2%, 2.3 to 7.3) | 2590 | 1679 | 335 | 15.0% |
| 45 | LSM6DSV80X 240 | middle / wrist | 429 (13.6%, 10.0 to 17.0) | 58 (1.8%, 0.5 to 5.0) | 2669 | 1618 | 351 | 15.3% |
| 46 | BMI270 400† | middle / wrist | 408 (12.9%, 10.7 to 15.7) | 38 (1.2%, 0.5 to 2.9) | 2714 | 1539 | 287 | 15.0% |
| 47 | LSM6DS3TR-C 416† | distal / wrist | 407 (12.9%, 7.7 to 19.0) | 47 (1.5%, 0.6 to 3.2) | 2702 | 1916 | 408 | 13.7% |
| 48 | LSM6DSV80X 240 | distal / wrist | 394 (12.5%, 7.7 to 18.0) | 65 (2.1%, 0.4 to 4.5) | 2703 | 1669 | 313 | 14.1% |
| 49 | BMI270 100 | distal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 50 | BMI270 100 | distal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 51 | BMI270 100 | middle / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 52 | BMI270 100 | middle / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 53 | BMI270 100 | proximal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 54 | BMI270 100 | proximal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 55 | LSM6DS3TR-C 104 | distal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 56 | LSM6DS3TR-C 104 | distal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 57 | LSM6DS3TR-C 104 | middle / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 58 | LSM6DS3TR-C 104 | middle / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 59 | LSM6DS3TR-C 104 | proximal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 60 | LSM6DS3TR-C 104 | proximal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 61 | LSM6DSV16X 120 | distal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 62 | LSM6DSV16X 120 | distal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 63 | LSM6DSV16X 120 | middle / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 64 | LSM6DSV16X 120 | middle / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 65 | LSM6DSV16X 120 | proximal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 66 | LSM6DSV16X 120 | proximal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 67 | LSM6DSV80X 120 | distal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 68 | LSM6DSV80X 120 | distal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 69 | LSM6DSV80X 120 | middle / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 70 | LSM6DSV80X 120 | middle / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 71 | LSM6DSV80X 120 | proximal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 72 | LSM6DSV80X 120 | proximal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |

</details>

## Transfer of the proximal Rev-A encoder to all 72 configurations

The shared encoder was fitted once on LSM6DS3TR-C at 208 Hz with proximal boards and a dorsal reference. Only personal calibration changes across hardware. The encoder accepts raw counts, so the BMI270 result includes its different count scale. Finger or reference relocation also changes the input distribution. Transfer counts and intervals (`training/hardware-sweep/joint-transfer.json`, private run artifact)

<details>
<summary>All 72 transfer configurations, ranked by exact keys</summary>

| Rank | IMU and ODR | Finger site / reference | Exact | Same-finger wrong | Abstained | Unmatched | Keys on negatives | Exact F1 |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | LSM6DSV80X 480† | proximal / dorsum | 746 (23.6%, 15.1 to 29.4) | 104 (3.3%, 1.2 to 7.5) | 2300 | 2123 | 492 | 22.5% |
| 2 | LSM6DSV16X 480† | proximal / dorsum | 737 (23.3%, 15.2 to 28.7) | 103 (3.3%, 1.1 to 7.5) | 2308 | 2124 | 495 | 22.2% |
| 3 | LSM6DS3TR-C 416† | proximal / dorsum | 692 (21.9%, 14.4 to 27.1) | 110 (3.5%, 1.2 to 8.3) | 2345 | 2017 | 533 | 21.2% |
| 4 | LSM6DS3TR-C 208 | proximal / dorsum | 689 (21.8%, 14.8 to 28.2) | 98 (3.1%, 1.3 to 6.4) | 2356 | 2042 | 547 | 21.0% |
| 5 | LSM6DSV16X 240 | proximal / dorsum | 664 (21.0%, 13.6 to 26.7) | 88 (2.8%, 1.0 to 6.1) | 2395 | 1920 | 474 | 21.0% |
| 6 | LSM6DSV80X 240 | proximal / dorsum | 658 (20.8%, 13.7 to 26.3) | 86 (2.7%, 0.9 to 6.2) | 2404 | 1915 | 476 | 20.9% |
| 7 | LSM6DSV80X 480† | proximal / wrist | 653 (20.7%, 11.7 to 27.2) | 275 (8.7%, 4.9 to 13.5) | 2205 | 3540 | 759 | 15.5% |
| 8 | LSM6DSV16X 480† | proximal / wrist | 650 (20.6%, 11.1 to 27.2) | 261 (8.3%, 4.4 to 13.0) | 2226 | 3566 | 761 | 15.4% |
| 9 | LSM6DSV16X 240 | proximal / wrist | 642 (20.3%, 12.4 to 26.4) | 280 (8.9%, 4.9 to 13.3) | 2213 | 3257 | 777 | 15.8% |
| 10 | LSM6DSV80X 240 | proximal / wrist | 634 (20.1%, 12.1 to 26.0) | 288 (9.1%, 5.2 to 13.4) | 2213 | 3263 | 778 | 15.6% |
| 11 | LSM6DS3TR-C 416† | proximal / wrist | 630 (19.9%, 11.4 to 25.8) | 239 (7.6%, 3.9 to 11.5) | 2280 | 3344 | 741 | 15.5% |
| 12 | LSM6DS3TR-C 208 | proximal / wrist | 625 (19.8%, 11.8 to 25.9) | 241 (7.6%, 4.1 to 10.9) | 2266 | 3172 | 743 | 15.7% |
| 13 | LSM6DSV80X 240 | middle / dorsum | 291 (9.2%, 5.5 to 13.9) | 42 (1.3%, 0.4 to 3.3) | 2818 | 1024 | 139 | 12.5% |
| 14 | LSM6DSV16X 240 | middle / dorsum | 288 (9.1%, 5.4 to 13.7) | 40 (1.3%, 0.4 to 3.3) | 2825 | 1014 | 137 | 12.4% |
| 15 | LSM6DS3TR-C 208 | middle / dorsum | 281 (8.9%, 5.7 to 12.5) | 46 (1.5%, 0.3 to 4.0) | 2819 | 1121 | 164 | 11.7% |
| 16 | LSM6DSV16X 480† | middle / dorsum | 281 (8.9%, 5.1 to 12.9) | 48 (1.5%, 0.4 to 3.8) | 2822 | 1134 | 143 | 11.8% |
| 17 | LSM6DSV80X 480† | middle / dorsum | 280 (8.9%, 5.0 to 12.9) | 47 (1.5%, 0.4 to 3.7) | 2825 | 1133 | 144 | 11.7% |
| 18 | BMI270 400† | proximal / wrist | 276 (8.7%, 6.0 to 10.8) | 103 (3.3%, 1.7 to 5.4) | 2773 | 967 | 171 | 11.8% |
| 19 | BMI270 200 | proximal / wrist | 268 (8.5%, 5.8 to 10.4) | 98 (3.1%, 1.8 to 4.8) | 2786 | 865 | 185 | 11.7% |
| 20 | LSM6DS3TR-C 416† | middle / dorsum | 266 (8.4%, 5.5 to 11.8) | 45 (1.4%, 0.3 to 3.8) | 2842 | 1103 | 153 | 11.2% |
| 21 | LSM6DSV16X 240 | middle / wrist | 208 (6.6%, 3.0 to 11.7) | 64 (2.0%, 0.7 to 4.5) | 2871 | 1065 | 162 | 8.9% |
| 22 | LSM6DSV80X 240 | middle / wrist | 206 (6.5%, 2.9 to 11.6) | 66 (2.1%, 0.7 to 4.8) | 2871 | 1063 | 165 | 8.8% |
| 23 | LSM6DSV80X 480† | middle / wrist | 204 (6.5%, 2.8 to 11.8) | 47 (1.5%, 0.4 to 3.6) | 2890 | 1118 | 161 | 8.7% |
| 24 | LSM6DSV16X 480† | middle / wrist | 203 (6.4%, 2.9 to 11.5) | 47 (1.5%, 0.4 to 3.6) | 2891 | 1107 | 156 | 8.6% |
| 25 | LSM6DS3TR-C 416† | middle / wrist | 201 (6.4%, 3.5 to 11.2) | 52 (1.6%, 0.5 to 4.6) | 2884 | 997 | 161 | 8.7% |
| 26 | BMI270 400† | proximal / dorsum | 196 (6.2%, 3.3 to 10.1) | 16 (0.5%, 0.1 to 1.0) | 2950 | 395 | 69 | 10.2% |
| 27 | LSM6DS3TR-C 208 | middle / wrist | 196 (6.2%, 3.3 to 11.0) | 67 (2.1%, 0.8 to 4.9) | 2877 | 944 | 160 | 8.6% |
| 28 | BMI270 200 | proximal / dorsum | 175 (5.5%, 2.8 to 9.4) | 16 (0.5%, 0.1 to 1.5) | 2969 | 326 | 56 | 9.4% |
| 29 | LSM6DSV16X 480† | distal / dorsum | 153 (4.8%, 1.2 to 7.9) | 28 (0.9%, 0.1 to 2.8) | 2964 | 1025 | 79 | 6.9% |
| 30 | LSM6DSV80X 480† | distal / dorsum | 148 (4.7%, 1.2 to 7.5) | 26 (0.8%, 0.1 to 2.6) | 2969 | 1032 | 79 | 6.6% |
| 31 | LSM6DSV80X 240 | distal / dorsum | 145 (4.6%, 1.4 to 8.0) | 47 (1.5%, 0.2 to 5.0) | 2950 | 1009 | 88 | 6.5% |
| 32 | LSM6DSV16X 240 | distal / dorsum | 145 (4.6%, 1.4 to 8.2) | 47 (1.5%, 0.1 to 5.2) | 2949 | 1016 | 87 | 6.5% |
| 33 | LSM6DSV16X 240 | distal / wrist | 144 (4.6%, 1.5 to 8.8) | 32 (1.0%, 0.1 to 3.2) | 2972 | 783 | 122 | 6.8% |
| 34 | LSM6DSV80X 240 | distal / wrist | 141 (4.5%, 1.3 to 8.7) | 33 (1.0%, 0.1 to 3.2) | 2975 | 774 | 130 | 6.6% |
| 35 | LSM6DS3TR-C 208 | distal / dorsum | 137 (4.3%, 2.2 to 6.1) | 33 (1.0%, 0.2 to 3.4) | 2976 | 1008 | 93 | 6.2% |
| 36 | LSM6DS3TR-C 416† | distal / dorsum | 133 (4.2%, 1.1 to 6.3) | 32 (1.0%, 0.2 to 3.2) | 2981 | 968 | 83 | 6.1% |
| 37 | LSM6DSV16X 480† | distal / wrist | 124 (3.9%, 1.1 to 7.4) | 27 (0.9%, 0.1 to 2.6) | 2997 | 828 | 105 | 5.8% |
| 38 | LSM6DSV80X 480† | distal / wrist | 120 (3.8%, 1.1 to 7.1) | 28 (0.9%, 0.1 to 2.7) | 3000 | 835 | 104 | 5.6% |
| 39 | LSM6DS3TR-C 416† | distal / wrist | 109 (3.4%, 1.0 to 6.3) | 23 (0.7%, 0.1 to 2.0) | 3017 | 726 | 99 | 5.3% |
| 40 | LSM6DS3TR-C 208 | distal / wrist | 104 (3.3%, 0.9 to 6.3) | 24 (0.8%, 0.0 to 2.4) | 3011 | 727 | 104 | 5.0% |
| 41 | BMI270 400† | middle / wrist | 89 (2.8%, 1.5 to 5.2) | 26 (0.8%, 0.2 to 2.3) | 3045 | 238 | 50 | 5.0% |
| 42 | BMI270 200 | middle / wrist | 82 (2.6%, 1.3 to 4.7) | 25 (0.8%, 0.3 to 1.8) | 3053 | 238 | 45 | 4.6% |
| 43 | BMI270 200 | middle / dorsum | 71 (2.2%, 1.0 to 4.6) | 20 (0.6%, 0.0 to 2.2) | 3071 | 170 | 49 | 4.1% |
| 44 | BMI270 400† | middle / dorsum | 70 (2.2%, 1.1 to 4.4) | 24 (0.8%, 0.0 to 2.7) | 3067 | 162 | 56 | 4.0% |
| 45 | BMI270 400† | distal / wrist | 46 (1.5%, 0.6 to 2.5) | 11 (0.3%, 0.0 to 0.9) | 3095 | 182 | 36 | 2.7% |
| 46 | BMI270 200 | distal / dorsum | 37 (1.2%, 0.8 to 1.7) | 12 (0.4%, 0.0 to 1.4) | 3109 | 160 | 33 | 2.2% |
| 47 | BMI270 200 | distal / wrist | 32 (1.0%, 0.1 to 2.2) | 11 (0.3%, 0.1 to 0.8) | 3111 | 139 | 30 | 1.9% |
| 48 | BMI270 400† | distal / dorsum | 27 (0.9%, 0.4 to 1.5) | 12 (0.4%, 0.0 to 1.4) | 3120 | 186 | 36 | 1.6% |
| 49 | BMI270 100 | distal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 50 | BMI270 100 | distal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 51 | BMI270 100 | middle / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 52 | BMI270 100 | middle / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 53 | BMI270 100 | proximal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 54 | BMI270 100 | proximal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 55 | LSM6DS3TR-C 104 | distal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 56 | LSM6DS3TR-C 104 | distal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 57 | LSM6DS3TR-C 104 | middle / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 58 | LSM6DS3TR-C 104 | middle / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 59 | LSM6DS3TR-C 104 | proximal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 60 | LSM6DS3TR-C 104 | proximal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 61 | LSM6DSV16X 120 | distal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 62 | LSM6DSV16X 120 | distal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 63 | LSM6DSV16X 120 | middle / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 64 | LSM6DSV16X 120 | middle / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 65 | LSM6DSV16X 120 | proximal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 66 | LSM6DSV16X 120 | proximal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 67 | LSM6DSV80X 120 | distal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 68 | LSM6DSV80X 120 | distal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 69 | LSM6DSV80X 120 | middle / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 70 | LSM6DSV80X 120 | middle / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 71 | LSM6DSV80X 120 | proximal / dorsum | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |
| 72 | LSM6DSV80X 120 | proximal / wrist | 0 (0.0%, 0.0 to 0.0) | 0 (0.0%, 0.0 to 0.0) | 3162 | 0 | 0 | 0.0% |

</details>
