# Hardware configurations ranked by held-out exact keys

The table uses render seed 3109 and Lane I fit seed 1703, three personal taps per supported slot and zero margin. Each of six held-out people contributes the same presses under two simulated mount settings, for 1,581 distinct mapped presses and 3,162 mapped observations. Same-finger substitutions, abstentions and exact predictions partition that denominator. The negative column counts emissions on 3,600 out-of-layout or noncanonical contacts. Equal held-out exact counts share a test rank.

| Test rank | Val rank | IMU | Finger board | Reference | ODR, Hz | Exact / 3,162 (% [95% CI]) | Same-finger errors (% [95% CI]) | Abstain | Negative emits | Paired exact change, pp [95% CI] |
|---:|---:|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | 2 | BMI270 | middle | dorsum | 200 | 2103 (66.5 [55.0, 71.3]) | 465 (14.7 [9.0, 24.7]) | 594 | 1319 | +2.21 [-3.2, 5.6] |
| 2 | 10 | LSM6DSV80X | middle | dorsum | 240 | 2086 (66.0 [57.7, 70.2]) | 491 (15.5 [9.0, 26.2]) | 585 | 1232 | +1.68 [-3.7, 6.1] |
| 3 | 12 | LSM6DSV16X | middle | dorsum | 240 | 2085 (65.9 [58.1, 70.0]) | 486 (15.4 [9.0, 25.9]) | 591 | 1217 | +1.64 [-3.2, 6.1] |
| 4 | 22 | LSM6DSV16X | distal | dorsum | 240 | 2079 (65.7 [59.3, 70.9]) | 479 (15.1 [10.3, 24.4]) | 604 | 1232 | +1.45 [-1.1, 5.2] |
| 5 | 29 | LSM6DS3TR-C | distal | dorsum | 208 | 2074 (65.6 [58.5, 71.3]) | 499 (15.8 [10.6, 24.2]) | 589 | 1190 | +1.30 [-2.1, 6.0] |
| 6 | 6 | LSM6DSV16X | proximal | dorsum | 240 | 2072 (65.5 [60.7, 67.7]) | 475 (15.0 [10.3, 24.1]) | 615 | 1177 | +1.23 [-1.8, 5.1] |
| 7 | 27 | LSM6DSV80X | distal | dorsum | 240 | 2071 (65.5 [58.2, 70.9]) | 490 (15.5 [10.2, 25.7]) | 601 | 1225 | +1.20 [-1.4, 4.6] |
| 8 | 7 | LSM6DSV80X | proximal | dorsum | 240 | 2056 (65.0 [58.2, 68.1]) | 494 (15.6 [10.3, 25.7]) | 612 | 1195 | +0.73 [-2.2, 3.7] |
| 9 | 8 | BMI270 | middle | dorsum | 400* | 2055 (65.0 [57.6, 69.4]) | 499 (15.8 [9.4, 26.5]) | 608 | 1213 | +0.70 [-4.4, 4.4] |
| 10 | 14 | LSM6DS3TR-C | middle | dorsum | 208 | 2047 (64.7 [57.3, 69.0]) | 502 (15.9 [8.8, 27.9]) | 613 | 1252 | +0.44 [-3.5, 3.3] |
| 11 | 28 | LSM6DS3TR-C | distal | dorsum | 416* | 2046 (64.7 [57.9, 69.1]) | 501 (15.8 [10.4, 24.9]) | 615 | 1156 | +0.41 [-2.3, 4.3] |
| 12 | 4 | LSM6DSV80X | proximal | dorsum | 480* | 2045 (64.7 [59.4, 67.7]) | 499 (15.8 [10.3, 26.3]) | 618 | 1142 | +0.38 [-1.5, 2.6] |
| 13 | 19 | BMI270 | proximal | dorsum | 200 | 2034 (64.3 [57.7, 68.7]) | 510 (16.1 [10.9, 26.3]) | 618 | 1250 | +0.03 [-1.6, 1.5] |
| 14 | 15 | LSM6DS3TR-C | proximal | dorsum | 208 | 2033 (64.3 [57.3, 68.4]) | 539 (17.0 [10.9, 28.5]) | 590 | 1235 | +0.00 [0.0, 0.0] |
| 15 | 3 | BMI270 | proximal | dorsum | 400* | 2029 (64.2 [59.4, 67.3]) | 523 (16.5 [10.8, 26.7]) | 610 | 1198 | -0.13 [-3.2, 3.1] |
| 16 | 1 | LSM6DSV16X | proximal | dorsum | 480* | 2025 (64.0 [58.8, 67.1]) | 505 (16.0 [10.6, 26.3]) | 632 | 1122 | -0.25 [-2.1, 1.9] |
| 17 | 24 | BMI270 | distal | dorsum | 400* | 2018 (63.8 [56.0, 68.1]) | 518 (16.4 [10.6, 26.7]) | 626 | 1192 | -0.47 [-3.6, 2.8] |
| 18 | 9 | LSM6DS3TR-C | middle | dorsum | 416* | 2017 (63.8 [57.2, 67.9]) | 528 (16.7 [10.0, 28.4]) | 617 | 1287 | -0.51 [-5.2, 3.1] |
| 19 | 16 | LSM6DSV16X | distal | dorsum | 480* | 2013 (63.7 [55.8, 68.7]) | 518 (16.4 [10.6, 26.1]) | 631 | 1147 | -0.63 [-4.1, 3.2] |
| 20 | 17 | LSM6DSV80X | distal | dorsum | 480* | 2011 (63.6 [55.2, 69.1]) | 518 (16.4 [10.5, 26.2]) | 633 | 1157 | -0.70 [-4.6, 3.4] |
| 21 | 5 | LSM6DS3TR-C | proximal | dorsum | 416* | 2003 (63.3 [57.4, 67.0]) | 567 (17.9 [11.7, 28.6]) | 592 | 1192 | -0.95 [-3.3, 1.4] |
| 22 | 32 | BMI270 | distal | dorsum | 200 | 2000 (63.3 [58.1, 66.7]) | 543 (17.2 [12.5, 24.9]) | 619 | 1226 | -1.04 [-3.8, 4.3] |
| 23 | 13 | LSM6DSV16X | middle | dorsum | 480* | 1998 (63.2 [55.4, 68.3]) | 530 (16.8 [9.7, 28.6]) | 634 | 1225 | -1.11 [-6.4, 2.8] |
| 24 | 11 | LSM6DSV80X | middle | dorsum | 480* | 1993 (63.0 [55.3, 67.8]) | 527 (16.7 [10.1, 27.5]) | 642 | 1234 | -1.27 [-5.7, 2.5] |
| 25 | 23 | LSM6DS3TR-C | middle | wrist | 416* | 1816 (57.4 [48.6, 62.9]) | 666 (21.1 [15.0, 30.7]) | 680 | 1325 | -6.86 [-13.1, -2.8] |
| 26 | 21 | LSM6DS3TR-C | middle | wrist | 208 | 1795 (56.8 [49.4, 61.6]) | 697 (22.0 [15.0, 32.3]) | 670 | 1306 | -7.53 [-14.2, -1.9] |
| 27 | 18 | BMI270 | middle | wrist | 200 | 1793 (56.7 [53.3, 58.9]) | 699 (22.1 [15.5, 31.0]) | 670 | 1235 | -7.59 [-11.3, -2.2] |
| 28 | 20 | LSM6DSV80X | middle | wrist | 480* | 1786 (56.5 [48.8, 62.0]) | 679 (21.5 [15.2, 30.9]) | 697 | 1296 | -7.81 [-14.4, -2.4] |
| 29 | 25 | LSM6DSV16X | middle | wrist | 480* | 1770 (56.0 [47.8, 61.7]) | 701 (22.2 [15.3, 32.9]) | 691 | 1300 | -8.32 [-15.0, -3.5] |
| 30 | 30 | BMI270 | middle | wrist | 400* | 1769 (55.9 [47.3, 61.6]) | 712 (22.5 [15.7, 33.3]) | 681 | 1299 | -8.35 [-14.6, -3.5] |
| 31 | 26 | LSM6DSV80X | middle | wrist | 240 | 1747 (55.2 [46.9, 60.8]) | 724 (22.9 [16.4, 33.2]) | 691 | 1262 | -9.04 [-15.1, -4.2] |
| 32 | 31 | LSM6DSV16X | middle | wrist | 240 | 1734 (54.8 [47.0, 60.1]) | 738 (23.3 [17.1, 33.4]) | 690 | 1266 | -9.46 [-14.9, -4.7] |
| 33 | 41 | BMI270 | distal | wrist | 400* | 1675 (53.0 [48.7, 55.3]) | 836 (26.4 [18.9, 36.5]) | 651 | 1313 | -11.32 [-15.2, -6.6] |
| 34 | 48 | BMI270 | distal | wrist | 200 | 1671 (52.8 [45.8, 56.7]) | 867 (27.4 [20.5, 38.3]) | 624 | 1294 | -11.45 [-16.8, -6.2] |
| 35 | 46 | LSM6DS3TR-C | distal | wrist | 208 | 1634 (51.7 [48.8, 54.2]) | 832 (26.3 [18.9, 37.1]) | 696 | 1318 | -12.62 [-16.0, -8.0] |
| 36 | 39 | LSM6DS3TR-C | distal | wrist | 416* | 1631 (51.6 [48.1, 54.0]) | 841 (26.6 [18.9, 37.2]) | 690 | 1262 | -12.71 [-15.5, -8.8] |
| 36 | 42 | LSM6DSV16X | distal | wrist | 480* | 1631 (51.6 [48.8, 53.2]) | 865 (27.4 [19.7, 37.9]) | 666 | 1269 | -12.71 [-16.3, -7.8] |
| 38 | 40 | LSM6DSV80X | distal | wrist | 480* | 1628 (51.5 [48.1, 53.7]) | 854 (27.0 [19.5, 37.9]) | 680 | 1275 | -12.81 [-16.1, -8.7] |
| 39 | 44 | LSM6DSV80X | distal | wrist | 240 | 1626 (51.4 [49.3, 53.0]) | 873 (27.6 [20.9, 36.9]) | 663 | 1253 | -12.87 [-16.5, -7.3] |
| 40 | 45 | LSM6DSV16X | distal | wrist | 240 | 1599 (50.6 [48.1, 52.2]) | 890 (28.1 [21.3, 37.4]) | 673 | 1247 | -13.73 [-17.1, -8.6] |
| 41 | 47 | BMI270 | proximal | wrist | 200 | 1548 (49.0 [43.9, 53.1]) | 920 (29.1 [21.9, 38.9]) | 694 | 1146 | -15.34 [-22.0, -7.6] |
| 42 | 34 | LSM6DSV80X | proximal | wrist | 240 | 1543 (48.8 [40.1, 54.1]) | 915 (28.9 [21.2, 43.0]) | 704 | 1107 | -15.50 [-22.6, -10.2] |
| 43 | 35 | LSM6DSV16X | proximal | wrist | 240 | 1541 (48.7 [39.4, 54.0]) | 928 (29.3 [21.4, 44.0]) | 693 | 1106 | -15.56 [-22.8, -10.2] |
| 43 | 43 | LSM6DS3TR-C | proximal | wrist | 208 | 1541 (48.7 [39.9, 53.8]) | 928 (29.3 [21.4, 43.4]) | 693 | 1142 | -15.56 [-22.9, -10.4] |
| 43 | 36 | LSM6DS3TR-C | proximal | wrist | 416* | 1541 (48.7 [40.2, 53.5]) | 960 (30.4 [22.4, 44.6]) | 661 | 1149 | -15.56 [-21.6, -9.9] |
| 46 | 37 | LSM6DSV80X | proximal | wrist | 480* | 1540 (48.7 [39.4, 54.3]) | 950 (30.0 [22.0, 44.7]) | 672 | 1155 | -15.59 [-23.2, -10.1] |
| 47 | 38 | LSM6DSV16X | proximal | wrist | 480* | 1512 (47.8 [38.5, 53.1]) | 958 (30.3 [22.4, 44.6]) | 692 | 1144 | -16.48 [-23.8, -10.8] |
| 48 | 33 | BMI270 | proximal | wrist | 400* | 1488 (47.1 [39.9, 51.6]) | 979 (31.0 [23.8, 43.5]) | 695 | 1110 | -17.24 [-23.7, -12.1] |
| 49 | 49 | BMI270 | distal | dorsum | 100 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 50 | BMI270 | distal | wrist | 100 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 51 | BMI270 | middle | dorsum | 100 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 52 | BMI270 | middle | wrist | 100 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 53 | BMI270 | proximal | dorsum | 100 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 54 | BMI270 | proximal | wrist | 100 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 55 | LSM6DS3TR-C | distal | dorsum | 104 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 56 | LSM6DS3TR-C | distal | wrist | 104 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 57 | LSM6DS3TR-C | middle | dorsum | 104 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 58 | LSM6DS3TR-C | middle | wrist | 104 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 59 | LSM6DS3TR-C | proximal | dorsum | 104 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 60 | LSM6DS3TR-C | proximal | wrist | 104 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 61 | LSM6DSV16X | distal | dorsum | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 62 | LSM6DSV16X | distal | wrist | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 63 | LSM6DSV16X | middle | dorsum | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 64 | LSM6DSV16X | middle | wrist | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 65 | LSM6DSV16X | proximal | dorsum | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 66 | LSM6DSV16X | proximal | wrist | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 67 | LSM6DSV80X | distal | dorsum | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 68 | LSM6DSV80X | distal | wrist | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 69 | LSM6DSV80X | middle | dorsum | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 70 | LSM6DSV80X | middle | wrist | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 71 | LSM6DSV80X | proximal | dorsum | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |
| 49 | 72 | LSM6DSV80X | proximal | wrist | 120 | 0 (0.0 [0.0, 0.0]) | 0 (0.0 [0.0, 0.0]) | 3162 | 0 | -64.29 [-68.4, -57.3] |

A star marks ideal bus service. Six serialized 207-clock reads per conversion exceed the 400 kHz Rev-A budget at these native sensor rates. All rows use the same 200 Hz controller aggregate and 40-frame window.

Intervals enumerate all 46,656 ordered resamples of six participants with replacement. Exact and substitution percentages use all mapped targets, including invalid windows. The paired comparison reuses the participant draw for the Rev-A proximal/dorsum 208 Hz reference. Intervals condition on these six people and the indicated seeds. They are unadjusted for multiple configurations.

The JSON reports counts by participant, finger and mount, key-to-key substitution counts, model hashes and results for each seed. Validation selection maximizes exact mapped keys and breaks ties by fewer negative emissions, then configuration name. Aggregate evidence (`training/hardware-sweep/results.json`, private run artifact)

<details>
<summary>All 72 configurations averaged over both render seeds and three fit seeds</summary>

The six cells cross render seeds 3109 and 3110 with fit seeds 1703, 1704 and 1705. The range is the smallest and largest exact percentage across the six cells. Pooled percentages give each cell equal weight. Each participant bootstrap draw carries all six cells and both simulated mount settings together. The population still has six held-out participants and 1,581 distinct mapped presses.

| Rank | IMU | Finger board | Reference | ODR, Hz | Mean exact % [95% CI] | Exact range, % | Pooled same-finger errors % [95% CI] |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | LSM6DS3TR-C | middle | dorsum | 208 | 67.1 [58.8, 70.7] | [64.7, 71.0] | 14.0 [8.3, 24.0] |
| 2 | LSM6DSV80X | middle | dorsum | 240 | 66.6 [56.9, 70.5] | [64.7, 69.1] | 14.5 [8.7, 24.5] |
| 3 | LSM6DSV16X | middle | dorsum | 240 | 66.6 [56.6, 70.7] | [64.6, 69.2] | 14.5 [8.7, 24.5] |
| 4 | BMI270 | middle | dorsum | 400* | 66.5 [58.1, 70.1] | [64.8, 69.6] | 14.4 [9.0, 23.9] |
| 5 | LSM6DS3TR-C | middle | dorsum | 416* | 66.4 [58.3, 69.6] | [63.7, 69.6] | 14.4 [9.0, 24.0] |
| 6 | LSM6DSV16X | middle | dorsum | 480* | 65.6 [58.0, 69.2] | [63.2, 69.0] | 14.7 [8.9, 24.6] |
| 7 | LSM6DSV80X | middle | dorsum | 480* | 65.5 [58.1, 69.2] | [63.0, 69.1] | 14.6 [8.9, 24.6] |
| 8 | BMI270 | proximal | dorsum | 200 | 65.5 [57.4, 69.9] | [64.3, 66.8] | 16.0 [10.4, 26.4] |
| 9 | BMI270 | middle | dorsum | 200 | 65.5 [56.8, 70.1] | [64.6, 66.5] | 15.3 [9.8, 25.6] |
| 10 | LSM6DSV16X | proximal | dorsum | 240 | 65.2 [58.6, 68.4] | [64.6, 65.7] | 16.5 [10.7, 27.0] |
| 11 | LSM6DSV80X | proximal | dorsum | 480* | 65.1 [58.1, 68.5] | [64.7, 65.6] | 16.4 [10.3, 27.5] |
| 12 | LSM6DSV80X | proximal | dorsum | 240 | 65.1 [57.7, 68.6] | [64.5, 65.6] | 16.7 [10.8, 27.8] |
| 13 | BMI270 | proximal | dorsum | 400* | 65.0 [58.2, 68.2] | [64.2, 65.7] | 16.6 [10.7, 27.5] |
| 14 | LSM6DS3TR-C | proximal | dorsum | 416* | 65.0 [57.8, 68.8] | [63.3, 66.0] | 16.9 [11.1, 27.9] |
| 15 | LSM6DSV16X | proximal | dorsum | 480* | 64.9 [58.0, 68.2] | [64.0, 65.7] | 16.4 [10.4, 27.6] |
| 16 | LSM6DS3TR-C | proximal | dorsum | 208 | 64.7 [57.1, 68.6] | [64.2, 65.0] | 16.9 [11.3, 27.6] |
| 17 | LSM6DS3TR-C | distal | dorsum | 208 | 63.9 [57.6, 67.7] | [62.9, 65.6] | 16.8 [11.2, 26.4] |
| 18 | LSM6DSV16X | distal | dorsum | 240 | 63.5 [56.5, 67.3] | [62.0, 65.7] | 16.9 [10.7, 27.3] |
| 19 | LSM6DSV80X | distal | dorsum | 240 | 63.4 [56.2, 67.4] | [61.5, 65.5] | 16.9 [10.7, 27.4] |
| 20 | LSM6DS3TR-C | distal | dorsum | 416* | 63.2 [55.9, 67.3] | [62.2, 64.7] | 16.7 [10.9, 26.5] |
| 21 | BMI270 | distal | dorsum | 400* | 63.1 [56.0, 66.7] | [62.0, 63.8] | 17.2 [11.0, 27.8] |
| 22 | LSM6DSV16X | distal | dorsum | 480* | 62.7 [55.2, 66.8] | [62.0, 63.9] | 17.5 [11.3, 27.8] |
| 23 | LSM6DSV80X | distal | dorsum | 480* | 62.6 [55.3, 66.6] | [61.8, 63.6] | 17.6 [11.4, 27.9] |
| 24 | BMI270 | distal | dorsum | 200 | 61.7 [55.7, 65.7] | [59.5, 63.3] | 18.3 [12.6, 28.0] |
| 25 | BMI270 | middle | wrist | 400* | 59.2 [51.8, 63.2] | [55.9, 61.7] | 20.2 [13.4, 31.6] |
| 26 | LSM6DSV80X | middle | wrist | 480* | 59.1 [51.9, 63.3] | [56.0, 62.0] | 20.1 [13.5, 30.9] |
| 27 | LSM6DS3TR-C | middle | wrist | 416* | 59.0 [51.2, 63.5] | [57.2, 60.6] | 20.2 [13.2, 31.9] |
| 28 | LSM6DSV16X | middle | wrist | 480* | 58.9 [51.7, 63.2] | [55.7, 61.8] | 20.3 [13.5, 31.4] |
| 29 | BMI270 | middle | wrist | 200 | 58.7 [53.1, 62.0] | [56.7, 61.2] | 20.7 [14.2, 31.7] |
| 30 | LSM6DS3TR-C | middle | wrist | 208 | 58.6 [52.0, 62.3] | [55.9, 61.0] | 20.7 [14.1, 31.7] |
| 31 | LSM6DSV80X | middle | wrist | 240 | 58.5 [50.4, 62.8] | [54.4, 61.5] | 20.6 [14.0, 31.7] |
| 32 | LSM6DSV16X | middle | wrist | 240 | 58.3 [50.4, 62.5] | [54.7, 61.3] | 20.8 [14.1, 31.7] |
| 33 | BMI270 | distal | wrist | 400* | 53.2 [48.5, 55.6] | [51.3, 55.2] | 25.8 [19.3, 35.6] |
| 34 | LSM6DSV80X | distal | wrist | 240 | 53.1 [48.9, 55.3] | [51.4, 55.5] | 26.3 [19.7, 36.4] |
| 35 | LSM6DS3TR-C | distal | wrist | 208 | 53.1 [49.1, 55.3] | [51.4, 55.7] | 25.4 [19.4, 34.8] |
| 36 | LSM6DS3TR-C | distal | wrist | 416* | 53.0 [48.3, 55.7] | [51.2, 56.2] | 25.7 [19.2, 36.5] |
| 37 | LSM6DSV16X | distal | wrist | 240 | 52.9 [48.5, 55.1] | [50.6, 56.1] | 26.3 [19.7, 36.4] |
| 38 | LSM6DSV16X | distal | wrist | 480* | 52.5 [48.0, 54.7] | [50.2, 55.8] | 26.2 [19.4, 36.5] |
| 39 | BMI270 | distal | wrist | 200 | 52.3 [46.0, 55.6] | [50.6, 54.1] | 26.9 [20.5, 37.4] |
| 40 | LSM6DSV80X | distal | wrist | 480* | 52.3 [47.8, 54.5] | [49.7, 55.7] | 26.3 [19.5, 36.8] |
| 41 | LSM6DSV80X | proximal | wrist | 240 | 51.3 [45.2, 54.6] | [48.8, 52.9] | 28.0 [20.9, 40.7] |
| 42 | LSM6DSV16X | proximal | wrist | 240 | 51.1 [44.7, 54.3] | [48.7, 53.0] | 28.3 [21.2, 41.4] |
| 43 | BMI270 | proximal | wrist | 400* | 50.4 [44.5, 53.6] | [47.1, 53.1] | 29.0 [22.1, 41.5] |
| 43 | LSM6DS3TR-C | proximal | wrist | 208 | 50.4 [44.2, 53.7] | [48.7, 51.5] | 29.3 [22.0, 41.8] |
| 45 | LSM6DSV80X | proximal | wrist | 480* | 50.2 [43.5, 54.0] | [47.2, 52.0] | 29.0 [21.9, 42.0] |
| 46 | LSM6DS3TR-C | proximal | wrist | 416* | 49.8 [43.3, 53.2] | [48.7, 51.6] | 29.5 [22.2, 42.8] |
| 47 | LSM6DSV16X | proximal | wrist | 480* | 49.8 [43.0, 53.6] | [47.2, 51.6] | 29.2 [22.1, 42.3] |
| 48 | BMI270 | proximal | wrist | 200 | 49.6 [44.3, 52.5] | [48.5, 50.5] | 29.6 [23.1, 41.2] |
| 49 | BMI270 | distal | dorsum | 100 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | BMI270 | distal | wrist | 100 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | BMI270 | middle | dorsum | 100 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | BMI270 | middle | wrist | 100 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | BMI270 | proximal | dorsum | 100 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | BMI270 | proximal | wrist | 100 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DS3TR-C | distal | dorsum | 104 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DS3TR-C | distal | wrist | 104 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DS3TR-C | middle | dorsum | 104 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DS3TR-C | middle | wrist | 104 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DS3TR-C | proximal | dorsum | 104 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DS3TR-C | proximal | wrist | 104 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV16X | distal | dorsum | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV16X | distal | wrist | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV16X | middle | dorsum | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV16X | middle | wrist | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV16X | proximal | dorsum | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV16X | proximal | wrist | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV80X | distal | dorsum | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV80X | distal | wrist | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV80X | middle | dorsum | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV80X | middle | wrist | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV80X | proximal | dorsum | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |
| 49 | LSM6DSV80X | proximal | wrist | 120 | 0.0 [0.0, 0.0] | [0.0, 0.0] | 0.0 [0.0, 0.0] |

</details>
