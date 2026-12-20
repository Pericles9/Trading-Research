### Main table: dR2 (candidate terms added to the baseline), ticker-cluster 95% CI; dMAE in bp (positive = candidate terms help)

| test | slice | n rows | tickers | R2 base | R2 full | dR2 [95% CI] | dMAE bp [95% CI] | MAE base bp | one-sided p |
|---|---|---|---|---|---|---|---|---|---|
| C_half_h10 | develop_oof | 569,915 | 258 | 0.9395 | 0.9395 | 0.0000 [0.0000, 0.0001] | -0.07 [-0.08, -0.06] | 7.9 | 0.0005 |
| C_half_h10 | develop_oof_first_seen | 137,729 | 79 | 0.9685 | 0.9685 | 0.0000 [-0.0000, 0.0000] | -0.08 [-0.10, -0.06] | 7.3 | 0.0707 |
| C_half_h10 | check_2023 | 218,884 | 112 | 0.9148 | 0.9149 | 0.0001 [0.0001, 0.0001] | -0.06 [-0.07, -0.04] | 10.3 | 0.0002 |
| C_half_h10 | check_2023_first_seen | 20,285 | 12 | 0.9159 | 0.9160 | 0.0001 [-0.0000, 0.0002] | -0.09 [-0.16, -0.01] | 8.8 | 0.0925 |
| C_half_h60 | develop_oof | 561,410 | 258 | 0.8455 | 0.8457 | 0.0003 [0.0002, 0.0004] | -0.10 [-0.13, -0.07] | 14.7 | 0.0002 |
| C_half_h60 | develop_oof_first_seen | 135,457 | 79 | 0.9040 | 0.9042 | 0.0002 [0.0000, 0.0003] | -0.11 [-0.17, -0.06] | 14.8 | 0.0120 |
| C_half_h60 | check_2023 | 214,284 | 112 | 0.7845 | 0.7851 | 0.0007 [0.0004, 0.0010] | -0.07 [-0.12, -0.02] | 20.7 | 0.0002 |
| C_half_h60 | check_2023_first_seen | 19,824 | 12 | 0.7902 | 0.7909 | 0.0006 [-0.0001, 0.0020] | -0.17 [-0.38, 0.04] | 17.4 | 0.0550 |
| C_walk5k_h10 | develop_oof | 569,167 | 257 | 0.4004 | 0.4143 | 0.0140 [0.0082, 0.0202] | 0.68 [-0.39, 1.74] | 114.9 | 0.0002 |
| C_walk5k_h10 | develop_oof_first_seen | 137,587 | 79 | 0.5270 | 0.5264 | -0.0006 [-0.0089, 0.0113] | -0.89 [-2.85, 1.23] | 112.7 | 0.5311 |
| C_walk5k_h10 | check_2023 | 215,732 | 112 | 0.3340 | 0.3507 | 0.0167 [0.0086, 0.0248] | 3.69 [2.34, 4.95] | 170.1 | 0.0002 |
| C_walk5k_h10 | check_2023_first_seen | 20,285 | 12 | 0.5532 | 0.5758 | 0.0226 [-0.0048, 0.0501] | 2.83 [-2.59, 7.48] | 94.8 | 0.0477 |
| C_walk5k_h60 | develop_oof | 560,744 | 257 | 0.3886 | 0.3980 | 0.0093 [0.0047, 0.0142] | 0.15 [-0.70, 1.03] | 113.0 | 0.0002 |
| C_walk5k_h60 | develop_oof_first_seen | 135,324 | 79 | 0.5176 | 0.5154 | -0.0022 [-0.0089, 0.0069] | -0.98 [-2.61, 0.76] | 110.9 | 0.7083 |
| C_walk5k_h60 | check_2023 | 211,310 | 112 | 0.3235 | 0.3351 | 0.0116 [0.0054, 0.0180] | 2.44 [1.33, 3.48] | 169.5 | 0.0002 |
| C_walk5k_h60 | check_2023_first_seen | 19,824 | 12 | 0.5490 | 0.5644 | 0.0154 [-0.0049, 0.0347] | 2.13 [-2.03, 5.82] | 93.4 | 0.0565 |
| C_walk20k_h10 | develop_oof | 543,787 | 254 | 0.3846 | 0.4046 | 0.0200 [0.0124, 0.0278] | 2.18 [0.03, 4.29] | 184.2 | 0.0002 |
| C_walk20k_h10 | develop_oof_first_seen | 131,703 | 75 | 0.4873 | 0.4991 | 0.0118 [-0.0077, 0.0337] | 0.63 [-3.38, 4.90] | 156.2 | 0.1202 |
| C_walk20k_h10 | check_2023 | 193,965 | 107 | 0.2328 | 0.2555 | 0.0227 [0.0140, 0.0350] | 9.26 [6.68, 11.77] | 310.8 | 0.0002 |
| C_walk20k_h10 | check_2023_first_seen | 20,265 | 12 | 0.5640 | 0.5834 | 0.0194 [-0.0009, 0.0491] | 9.11 [1.16, 16.82] | 172.7 | 0.0292 |
| C_walk20k_h60 | develop_oof | 536,872 | 254 | 0.3797 | 0.3956 | 0.0160 [0.0090, 0.0229] | 1.07 [-0.82, 2.95] | 180.5 | 0.0002 |
| C_walk20k_h60 | develop_oof_first_seen | 129,684 | 75 | 0.4827 | 0.4908 | 0.0082 [-0.0103, 0.0279] | -0.01 [-3.70, 3.98] | 153.0 | 0.1847 |
| C_walk20k_h60 | check_2023 | 190,291 | 107 | 0.2324 | 0.2511 | 0.0186 [0.0108, 0.0295] | 7.40 [5.05, 9.74] | 307.1 | 0.0002 |
| C_walk20k_h60 | check_2023_first_seen | 19,805 | 12 | 0.5748 | 0.5918 | 0.0170 [0.0066, 0.0404] | 7.69 [0.78, 14.81] | 168.6 | 0.0035 |

### Pre-registered failure criterion, applied literally

A = dR2(2023) < 0.02 and the 2023 CI includes 0; B = on 2020-22 first-seen (out-of-fold) dR2 <= 0 or < half the 2023 point estimate, or the 2023 first-seen dR2 has the opposite sign. FAILS = A or B.

| test | dR2 2023 [CI] | dR2 >= 0.02? | A fires | dR2 2020-22 first-seen OOF | dR2 2023 first-seen | B fires | FAILS |
|---|---|---|---|---|---|---|---|
| C_half_h10 | 0.0001 [0.0001, 0.0001] | no | False | 0.0000 | 0.0001 | True | True |
| C_half_h60 | 0.0007 [0.0004, 0.0010] | no | False | 0.0002 | 0.0006 | True | True |
| C_walk5k_h10 | 0.0167 [0.0086, 0.0248] | no | False | -0.0006 | 0.0226 | True | True |
| C_walk5k_h60 | 0.0116 [0.0054, 0.0180] | no | False | -0.0022 | 0.0154 | True | True |
| C_walk20k_h10 | 0.0227 [0.0140, 0.0350] | yes | False | 0.0118 | 0.0194 | False | False |
| C_walk20k_h60 | 0.0186 [0.0108, 0.0295] | no | False | 0.0082 | 0.0170 | True | True |

### Benjamini-Hochberg, family size fixed at 14, q = 0.10, on the 2020-22 out-of-fold one-sided p; siblings' 8 p-values unknown (assumed all larger than mine)

| rank | test | p (2020-22 OOF, one-sided; bootstrap floor = 1/4001) | threshold rank/14 x 0.10 | rejected (step-up) |
|---|---|---|---|---|
| 1 | C_half_h60 | 0.00025 | 0.00714 | True |
| 2 | C_walk5k_h10 | 0.00025 | 0.01429 | True |
| 3 | C_walk5k_h60 | 0.00025 | 0.02143 | True |
| 4 | C_walk20k_h10 | 0.00025 | 0.02857 | True |
| 5 | C_walk20k_h60 | 0.00025 | 0.03571 | True |
| 6 | C_half_h10 | 0.00050 | 0.04286 | True |

### Controls (dR2 [CI]; n rows / tickers in brackets)

Negative: candidate terms replaced by the same ticker's other event-day (same lattice index; only tickers with >= 2 event-days) and, as an extra, by another ticker's event-day. 'real' = the real candidate terms on exactly the same rows.

| test | control | slice | real terms dR2 | placebo terms dR2 | n / tickers |
|---|---|---|---|---|---|
| C_half_h10 | negctl_same_ticker_other_day | develop_oof | 0.0000 [-0.0000, 0.0001] | -0.0000 [-0.0000, 0.0000] | 120,915 / 34 |
| C_half_h10 | negctl_same_ticker_other_day | check_2023 | 0.0002 [0.0001, 0.0003] | 0.0000 [-0.0000, 0.0000] | 25,278 / 8 |
| C_half_h10 | negctl_cross_ticker | develop_oof | 0.0000 [0.0000, 0.0001] | -0.0000 [-0.0000, 0.0000] | 508,118 / 258 |
| C_half_h10 | negctl_cross_ticker | check_2023 | 0.0001 [0.0001, 0.0001] | -0.0000 [-0.0000, 0.0000] | 192,701 / 112 |
| C_half_h60 | negctl_same_ticker_other_day | develop_oof | 0.0002 [-0.0000, 0.0004] | -0.0001 [-0.0002, 0.0000] | 118,766 / 34 |
| C_half_h60 | negctl_same_ticker_other_day | check_2023 | 0.0019 [0.0008, 0.0037] | 0.0000 [-0.0001, 0.0002] | 24,583 / 8 |
| C_half_h60 | negctl_cross_ticker | develop_oof | 0.0003 [0.0002, 0.0004] | -0.0000 [-0.0001, 0.0000] | 500,312 / 258 |
| C_half_h60 | negctl_cross_ticker | check_2023 | 0.0007 [0.0004, 0.0010] | -0.0000 [-0.0001, 0.0000] | 188,569 / 112 |
| C_walk5k_h10 | negctl_same_ticker_other_day | develop_oof | 0.0114 [0.0013, 0.0238] | -0.0097 [-0.0173, -0.0021] | 120,532 / 34 |
| C_walk5k_h10 | negctl_same_ticker_other_day | check_2023 | 0.0431 [0.0161, 0.0718] | 0.0023 [-0.0027, 0.0084] | 24,714 / 8 |
| C_walk5k_h10 | negctl_cross_ticker | develop_oof | 0.0133 [0.0076, 0.0195] | 0.0005 [-0.0011, 0.0019] | 507,371 / 257 |
| C_walk5k_h10 | negctl_cross_ticker | check_2023 | 0.0161 [0.0079, 0.0246] | -0.0022 [-0.0041, -0.0000] | 190,222 / 112 |
| C_walk5k_h60 | negctl_same_ticker_other_day | develop_oof | 0.0072 [-0.0005, 0.0167] | -0.0096 [-0.0171, -0.0022] | 118,415 / 34 |
| C_walk5k_h60 | negctl_same_ticker_other_day | check_2023 | 0.0321 [0.0108, 0.0541] | 0.0023 [-0.0016, 0.0071] | 24,035 / 8 |
| C_walk5k_h60 | negctl_cross_ticker | develop_oof | 0.0090 [0.0041, 0.0139] | 0.0004 [-0.0011, 0.0019] | 499,646 / 257 |
| C_walk5k_h60 | negctl_cross_ticker | check_2023 | 0.0111 [0.0045, 0.0177] | -0.0021 [-0.0039, -0.0001] | 186,233 / 112 |
| C_walk20k_h10 | negctl_same_ticker_other_day | develop_oof | 0.0194 [0.0012, 0.0364] | 0.0037 [-0.0063, 0.0122] | 109,367 / 34 |
| C_walk20k_h10 | negctl_same_ticker_other_day | check_2023 | 0.0515 [0.0210, 0.0980] | 0.0223 [-0.0046, 0.0489] | 21,981 / 7 |
| C_walk20k_h10 | negctl_cross_ticker | develop_oof | 0.0194 [0.0117, 0.0270] | -0.0020 [-0.0042, 0.0001] | 483,926 / 254 |
| C_walk20k_h10 | negctl_cross_ticker | check_2023 | 0.0231 [0.0141, 0.0359] | -0.0043 [-0.0060, -0.0027] | 170,701 / 107 |
| C_walk20k_h60 | negctl_same_ticker_other_day | develop_oof | 0.0143 [-0.0023, 0.0287] | 0.0043 [-0.0061, 0.0131] | 108,019 / 34 |
| C_walk20k_h60 | negctl_same_ticker_other_day | check_2023 | 0.0428 [0.0178, 0.0811] | 0.0222 [-0.0039, 0.0483] | 21,405 / 7 |
| C_walk20k_h60 | negctl_cross_ticker | develop_oof | 0.0156 [0.0085, 0.0225] | -0.0020 [-0.0042, 0.0001] | 477,580 / 254 |
| C_walk20k_h60 | negctl_cross_ticker | check_2023 | 0.0190 [0.0110, 0.0306] | -0.0044 [-0.0060, -0.0028] | 167,384 / 107 |

Positive control: baseline + ln(1 + Nasdaq bid USD within 2% of the mid) on the walk outcomes.

| test | slice | dR2 [CI] | dMAE bp [CI] | n / tickers |
|---|---|---|---|---|
| C_walk5k_h10 | develop_oof | 0.1093 [0.0859, 0.1337] | 15.76 [12.42, 19.12] | 569,167 / 257 |
| C_walk5k_h10 | check_2023 | 0.1213 [0.0862, 0.1567] | 22.95 [18.23, 28.00] | 215,732 / 112 |
| C_walk5k_h10 | develop_oof_first_seen | 0.0410 [0.0083, 0.0884] | 13.50 [7.26, 19.95] | 137,587 / 79 |
| C_walk5k_h10 | check_2023_first_seen | 0.0603 [0.0184, 0.1258] | 10.68 [-0.06, 20.56] | 20,285 / 12 |
| C_walk5k_h60 | develop_oof | 0.0955 [0.0744, 0.1171] | 12.21 [9.17, 15.24] | 560,744 / 257 |
| C_walk5k_h60 | check_2023 | 0.1065 [0.0743, 0.1397] | 18.50 [14.19, 23.17] | 211,310 / 112 |
| C_walk5k_h60 | develop_oof_first_seen | 0.0378 [0.0075, 0.0802] | 11.22 [5.43, 17.28] | 135,324 / 79 |
| C_walk5k_h60 | check_2023_first_seen | 0.0412 [0.0056, 0.0908] | 8.07 [-0.81, 16.73] | 19,824 / 12 |
| C_walk20k_h10 | develop_oof | 0.1206 [0.0959, 0.1471] | 25.44 [19.74, 31.22] | 543,787 / 254 |
| C_walk20k_h10 | check_2023 | 0.1192 [0.0879, 0.1555] | 38.18 [30.41, 46.29] | 193,965 / 107 |
| C_walk20k_h10 | develop_oof_first_seen | 0.0954 [0.0293, 0.1742] | 21.46 [10.32, 33.04] | 131,703 / 75 |
| C_walk20k_h10 | check_2023_first_seen | 0.1002 [0.0130, 0.1717] | 23.97 [2.87, 52.33] | 20,265 / 12 |
| C_walk20k_h60 | develop_oof | 0.1104 [0.0866, 0.1351] | 20.87 [15.54, 26.23] | 536,872 / 254 |
| C_walk20k_h60 | check_2023 | 0.1098 [0.0798, 0.1441] | 33.34 [26.09, 40.82] | 190,291 / 107 |
| C_walk20k_h60 | develop_oof_first_seen | 0.0886 [0.0248, 0.1644] | 18.20 [7.83, 28.88] | 129,684 / 75 |
| C_walk20k_h60 | check_2023_first_seen | 0.0835 [-0.0012, 0.1503] | 19.82 [1.63, 45.05] | 19,805 / 12 |

Tautology check (ii): walk outcomes with only the flow candidates (add30, can30) added.

| test | slice | dR2 [CI] | dMAE bp | n / tickers |
|---|---|---|---|---|
| C_walk5k_h10 | develop_oof | 0.0015 [-0.0006, 0.0037] | -0.87 | 569,167 / 257 |
| C_walk5k_h10 | check_2023 | 0.0016 [-0.0012, 0.0045] | -0.09 | 215,732 / 112 |
| C_walk5k_h10 | develop_oof_first_seen | -0.0032 [-0.0059, 0.0008] | -1.36 | 137,587 / 79 |
| C_walk5k_h10 | check_2023_first_seen | 0.0028 [-0.0144, 0.0151] | -0.34 | 20,285 / 12 |
| C_walk5k_h60 | develop_oof | 0.0012 [-0.0007, 0.0032] | -0.70 | 560,744 / 257 |
| C_walk5k_h60 | check_2023 | 0.0017 [-0.0009, 0.0043] | 0.06 | 211,310 / 112 |
| C_walk5k_h60 | develop_oof_first_seen | -0.0032 [-0.0057, 0.0004] | -1.20 | 135,324 / 79 |
| C_walk5k_h60 | check_2023_first_seen | 0.0030 [-0.0112, 0.0142] | -0.19 | 19,824 / 12 |
| C_walk20k_h10 | develop_oof | 0.0038 [0.0001, 0.0073] | -1.69 | 543,787 / 254 |
| C_walk20k_h10 | check_2023 | 0.0045 [0.0001, 0.0106] | 1.25 | 193,965 / 107 |
| C_walk20k_h10 | develop_oof_first_seen | 0.0020 [-0.0069, 0.0115] | -1.71 | 131,703 / 75 |
| C_walk20k_h10 | check_2023_first_seen | 0.0021 [-0.0117, 0.0143] | 0.46 | 20,265 / 12 |
| C_walk20k_h60 | develop_oof | 0.0035 [0.0000, 0.0069] | -1.50 | 536,872 / 254 |
| C_walk20k_h60 | check_2023 | 0.0045 [0.0002, 0.0104] | 1.40 | 190,291 / 107 |
| C_walk20k_h60 | develop_oof_first_seen | 0.0013 [-0.0074, 0.0103] | -1.62 | 129,684 / 75 |
| C_walk20k_h60 | check_2023_first_seen | 0.0027 [-0.0072, 0.0150] | 0.63 | 19,805 / 12 |

Secondary a: outcome winsorised at the 1st / 99th percentile of the 2020-22 outcome (fit and evaluation).

| test | slice | dR2 [CI] | dMAE bp | n / tickers |
|---|---|---|---|---|
| C_half_h10 | develop_oof | 0.0019 [0.0005, 0.0034] | 0.039 | 569,915 / 258 |
| C_half_h10 | check_2023 | 0.0016 [0.0001, 0.0034] | 0.143 | 218,884 / 112 |
| C_half_h10 | develop_oof_first_seen | 0.0032 [0.0010, 0.0058] | 0.205 | 137,729 / 79 |
| C_half_h10 | check_2023_first_seen | 0.0008 [-0.0013, 0.0047] | 0.409 | 20,285 / 12 |
| C_half_h60 | develop_oof | 0.0012 [-0.0000, 0.0024] | 0.005 | 561,410 / 258 |
| C_half_h60 | check_2023 | 0.0012 [-0.0001, 0.0027] | 0.043 | 214,284 / 112 |
| C_half_h60 | develop_oof_first_seen | 0.0016 [0.0001, 0.0035] | 0.089 | 135,457 / 79 |
| C_half_h60 | check_2023_first_seen | 0.0013 [-0.0012, 0.0052] | 0.227 | 19,824 / 12 |
| C_walk5k_h10 | develop_oof | 0.0127 [0.0081, 0.0176] | 1.239 | 569,167 / 257 |
| C_walk5k_h10 | check_2023 | 0.0180 [0.0112, 0.0246] | 3.825 | 215,732 / 112 |
| C_walk5k_h10 | develop_oof_first_seen | 0.0013 [-0.0055, 0.0104] | -0.230 | 137,587 / 79 |
| C_walk5k_h10 | check_2023_first_seen | 0.0129 [-0.0134, 0.0385] | 2.899 | 20,285 / 12 |
| C_walk5k_h60 | develop_oof | 0.0087 [0.0046, 0.0127] | 0.540 | 560,744 / 257 |
| C_walk5k_h60 | check_2023 | 0.0131 [0.0076, 0.0185] | 2.535 | 211,310 / 112 |
| C_walk5k_h60 | develop_oof_first_seen | -0.0006 [-0.0064, 0.0066] | -0.536 | 135,324 / 79 |
| C_walk5k_h60 | check_2023_first_seen | 0.0114 [-0.0078, 0.0298] | 2.086 | 19,824 / 12 |
| C_walk20k_h10 | develop_oof | 0.0188 [0.0115, 0.0262] | 2.665 | 543,787 / 254 |
| C_walk20k_h10 | check_2023 | 0.0283 [0.0200, 0.0385] | 9.274 | 193,965 / 107 |
| C_walk20k_h10 | develop_oof_first_seen | 0.0122 [-0.0057, 0.0315] | 1.040 | 131,703 / 75 |
| C_walk20k_h10 | check_2023_first_seen | 0.0151 [-0.0063, 0.0405] | 8.931 | 20,265 / 12 |
| C_walk20k_h60 | develop_oof | 0.0152 [0.0085, 0.0220] | 1.493 | 536,872 / 254 |
| C_walk20k_h60 | check_2023 | 0.0243 [0.0168, 0.0333] | 7.435 | 190,291 / 107 |
| C_walk20k_h60 | develop_oof_first_seen | 0.0092 [-0.0077, 0.0267] | 0.322 | 129,684 / 75 |
| C_walk20k_h60 | check_2023_first_seen | 0.0151 [0.0044, 0.0374] | 7.539 | 19,805 / 12 |

Secondary b: C_half with the decision-time gate only (no fill-time gate).

| test | slice | dR2 [CI] | n / tickers |
|---|---|---|---|
| C_half_h10 | develop_oof | -0.0000 [-0.0001, 0.0001] | 577,150 / 258 |
| C_half_h10 | check_2023 | 0.0000 [-0.0000, 0.0001] | 222,928 / 112 |
| C_half_h60 | develop_oof | -0.0001 [-0.0005, 0.0003] | 577,150 / 258 |
| C_half_h60 | check_2023 | 0.0001 [-0.0004, 0.0006] | 222,928 / 112 |

### Coefficients of the full model fitted on 2020-22 (outcome bp per 1 SD of the term; ticker-cluster bootstrap, 300 resamples; descriptive, partial effects)

| test | term | coef per SD [95% CI] | n / tickers |
|---|---|---|---|
| C_half_h10 | spread | 75.25 [74.28, 75.97] | 569,915 / 258 |
| C_half_h10 | sigmin | 0.49 [0.30, 0.80] | 569,915 / 258 |
| C_half_h10 | logflow | -1.66 [-1.89, -1.41] | 569,915 / 258 |
| C_half_h10 | nas_share | -0.15 [-0.25, -0.05] | 569,915 / 258 |
| C_half_h10 | tod | -0.92 [-1.38, -0.50] | 569,915 / 258 |
| C_half_h10 | tod2 | 0.75 [0.39, 1.14] | 569,915 / 258 |
| C_half_h10 | aged_near | 0.01 [-0.07, 0.11] | 569,915 / 258 |
| C_half_h10 | young_near | 0.75 [0.56, 0.94] | 569,915 / 258 |
| C_half_h10 | n_near | 0.15 [-0.09, 0.36] | 569,915 / 258 |
| C_half_h10 | add30 | -0.31 [-0.68, 0.10] | 569,915 / 258 |
| C_half_h10 | can30 | -0.42 [-0.78, -0.13] | 569,915 / 258 |
| C_half_h60 | spread | 67.56 [65.41, 69.16] | 561,410 / 258 |
| C_half_h60 | sigmin | 0.83 [0.39, 1.46] | 561,410 / 258 |
| C_half_h60 | logflow | -4.32 [-5.02, -3.75] | 561,410 / 258 |
| C_half_h60 | nas_share | -0.41 [-0.65, -0.19] | 561,410 / 258 |
| C_half_h60 | tod | -2.08 [-3.09, -1.13] | 561,410 / 258 |
| C_half_h60 | tod2 | 1.68 [0.86, 2.50] | 561,410 / 258 |
| C_half_h60 | aged_near | 0.19 [0.03, 0.37] | 561,410 / 258 |
| C_half_h60 | young_near | 1.90 [1.49, 2.31] | 561,410 / 258 |
| C_half_h60 | n_near | 0.35 [-0.25, 0.78] | 561,410 / 258 |
| C_half_h60 | add30 | -0.34 [-1.13, 0.45] | 561,410 / 258 |
| C_half_h60 | can30 | -1.34 [-2.02, -0.66] | 561,410 / 258 |
| C_walk5k_h10 | spread | 92.32 [76.41, 112.08] | 569,167 / 257 |
| C_walk5k_h10 | sigmin | 37.31 [27.70, 49.44] | 569,167 / 257 |
| C_walk5k_h10 | logflow | -78.10 [-96.29, -62.13] | 569,167 / 257 |
| C_walk5k_h10 | nas_share | -34.90 [-46.90, -25.49] | 569,167 / 257 |
| C_walk5k_h10 | tod | -7.54 [-22.98, 9.98] | 569,167 / 257 |
| C_walk5k_h10 | tod2 | 6.06 [-8.13, 20.37] | 569,167 / 257 |
| C_walk5k_h10 | aged_near | -16.74 [-21.18, -13.06] | 569,167 / 257 |
| C_walk5k_h10 | young_near | -24.62 [-32.68, -16.59] | 569,167 / 257 |
| C_walk5k_h10 | n_near | -18.88 [-27.65, -10.87] | 569,167 / 257 |
| C_walk5k_h10 | add30 | 21.43 [6.60, 36.76] | 569,167 / 257 |
| C_walk5k_h10 | can30 | -14.41 [-33.54, -0.11] | 569,167 / 257 |
| C_walk5k_h10|positive_control_model | lndepth2 | -145.51 [-170.29, -125.34] | 569,167 / 257 |
| C_walk5k_h60 | spread | 88.14 [72.94, 107.23] | 560,744 / 257 |
| C_walk5k_h60 | sigmin | 33.65 [24.66, 44.99] | 560,744 / 257 |
| C_walk5k_h60 | logflow | -81.85 [-99.99, -66.22] | 560,744 / 257 |
| C_walk5k_h60 | nas_share | -31.71 [-43.79, -22.70] | 560,744 / 257 |
| C_walk5k_h60 | tod | -6.97 [-22.41, 8.93] | 560,744 / 257 |
| C_walk5k_h60 | tod2 | 4.83 [-8.87, 18.71] | 560,744 / 257 |
| C_walk5k_h60 | aged_near | -13.32 [-17.42, -9.77] | 560,744 / 257 |
| C_walk5k_h60 | young_near | -17.34 [-24.79, -9.69] | 560,744 / 257 |
| C_walk5k_h60 | n_near | -16.00 [-23.99, -8.65] | 560,744 / 257 |
| C_walk5k_h60 | add30 | 23.08 [9.71, 37.22] | 560,744 / 257 |
| C_walk5k_h60 | can30 | -19.77 [-38.41, -5.41] | 560,744 / 257 |
| C_walk5k_h60|positive_control_model | lndepth2 | -132.71 [-157.00, -112.55] | 560,744 / 257 |
| C_walk20k_h10 | spread | 96.13 [66.50, 137.83] | 543,787 / 254 |
| C_walk20k_h10 | sigmin | 80.71 [60.48, 103.49] | 543,787 / 254 |
| C_walk20k_h10 | logflow | -136.44 [-159.77, -106.39] | 543,787 / 254 |
| C_walk20k_h10 | nas_share | -37.87 [-52.92, -23.63] | 543,787 / 254 |
| C_walk20k_h10 | tod | -8.74 [-41.65, 28.56] | 543,787 / 254 |
| C_walk20k_h10 | tod2 | 10.68 [-19.79, 41.04] | 543,787 / 254 |
| C_walk20k_h10 | aged_near | -28.59 [-34.60, -23.08] | 543,787 / 254 |
| C_walk20k_h10 | young_near | -39.09 [-52.87, -26.18] | 543,787 / 254 |
| C_walk20k_h10 | n_near | -31.99 [-46.67, -20.11] | 543,787 / 254 |
| C_walk20k_h10 | add30 | 49.00 [20.33, 78.58] | 543,787 / 254 |
| C_walk20k_h10 | can30 | -48.31 [-77.44, -21.00] | 543,787 / 254 |
| C_walk20k_h10|positive_control_model | lndepth2 | -218.33 [-246.74, -189.87] | 543,787 / 254 |
| C_walk20k_h60 | spread | 93.61 [65.05, 132.72] | 536,872 / 254 |
| C_walk20k_h60 | sigmin | 76.01 [56.71, 98.12] | 536,872 / 254 |
| C_walk20k_h60 | logflow | -138.95 [-161.96, -109.29] | 536,872 / 254 |
| C_walk20k_h60 | nas_share | -35.22 [-49.74, -21.34] | 536,872 / 254 |
| C_walk20k_h60 | tod | -8.28 [-40.81, 27.83] | 536,872 / 254 |
| C_walk20k_h60 | tod2 | 9.37 [-20.79, 38.36] | 536,872 / 254 |
| C_walk20k_h60 | aged_near | -23.61 [-29.26, -18.09] | 536,872 / 254 |
| C_walk20k_h60 | young_near | -31.72 [-45.01, -19.24] | 536,872 / 254 |
| C_walk20k_h60 | n_near | -29.93 [-44.62, -17.45] | 536,872 / 254 |
| C_walk20k_h60 | add30 | 48.95 [20.52, 79.78] | 536,872 / 254 |
| C_walk20k_h60 | can30 | -51.34 [-80.03, -24.39] | 536,872 / 254 |
| C_walk20k_h60|positive_control_model | lndepth2 | -203.78 [-231.89, -175.65] | 536,872 / 254 |

### 2023 splits (same predictions as the main table; descriptive; spread terciles from the 2020-22 gated spread distribution)

| test | subset | n / tickers | dR2 [CI] |
|---|---|---|---|
| C_half_h10 | phase=open | 16,295 / 111 | 0.0001 [0.0001, 0.0002] |
| C_half_h10 | phase=mid | 168,425 / 112 | 0.0001 [0.0001, 0.0001] |
| C_half_h10 | phase=late | 34,164 / 112 | 0.0001 [0.0000, 0.0002] |
| C_half_h10 | spread<=T1 | 38,219 / 94 | 0.0004 [-0.0011, 0.0018] |
| C_half_h10 | T1<spread<=T2 | 65,516 / 111 | 0.0001 [-0.0007, 0.0010] |
| C_half_h10 | spread>T2 | 115,149 / 110 | 0.0001 [0.0001, 0.0002] |
| C_half_h60 | phase=open | 15,792 / 111 | 0.0006 [0.0003, 0.0009] |
| C_half_h60 | phase=mid | 165,052 / 112 | 0.0007 [0.0004, 0.0010] |
| C_half_h60 | phase=late | 33,440 / 112 | 0.0006 [0.0003, 0.0011] |
| C_half_h60 | spread<=T1 | 37,658 / 91 | 0.0008 [-0.0029, 0.0042] |
| C_half_h60 | T1<spread<=T2 | 63,341 / 110 | 0.0004 [-0.0019, 0.0025] |
| C_half_h60 | spread>T2 | 113,285 / 110 | 0.0009 [0.0006, 0.0013] |
| C_walk5k_h10 | phase=open | 15,754 / 109 | 0.0180 [0.0088, 0.0284] |
| C_walk5k_h10 | phase=mid | 166,037 / 112 | 0.0172 [0.0084, 0.0266] |
| C_walk5k_h10 | phase=late | 33,941 / 112 | 0.0136 [0.0055, 0.0240] |
| C_walk5k_h10 | spread<=T1 | 37,731 / 94 | 0.0400 [0.0273, 0.0679] |
| C_walk5k_h10 | T1<spread<=T2 | 65,372 / 111 | 0.0379 [0.0282, 0.0516] |
| C_walk5k_h10 | spread>T2 | 112,629 / 110 | 0.0133 [0.0032, 0.0245] |
| C_walk5k_h60 | phase=open | 15,269 / 109 | 0.0123 [0.0045, 0.0202] |
| C_walk5k_h60 | phase=mid | 162,815 / 112 | 0.0120 [0.0050, 0.0192] |
| C_walk5k_h60 | phase=late | 33,226 / 112 | 0.0097 [0.0028, 0.0177] |
| C_walk5k_h60 | spread<=T1 | 37,261 / 91 | 0.0277 [0.0187, 0.0455] |
| C_walk5k_h60 | T1<spread<=T2 | 63,150 / 110 | 0.0280 [0.0207, 0.0374] |
| C_walk5k_h60 | spread>T2 | 110,899 / 110 | 0.0088 [0.0009, 0.0176] |
| C_walk20k_h10 | phase=open | 13,830 / 95 | 0.0267 [0.0112, 0.0460] |
| C_walk20k_h10 | phase=mid | 149,739 / 104 | 0.0222 [0.0134, 0.0348] |
| C_walk20k_h10 | phase=late | 30,396 / 105 | 0.0237 [0.0100, 0.0403] |
| C_walk20k_h10 | spread<=T1 | 34,590 / 88 | 0.0524 [0.0327, 0.0845] |
| C_walk20k_h10 | T1<spread<=T2 | 57,345 / 106 | 0.0381 [0.0278, 0.0506] |
| C_walk20k_h10 | spread>T2 | 102,030 / 105 | 0.0221 [0.0111, 0.0396] |
| C_walk20k_h60 | phase=open | 13,407 / 95 | 0.0203 [0.0068, 0.0371] |
| C_walk20k_h60 | phase=mid | 147,019 / 104 | 0.0183 [0.0103, 0.0295] |
| C_walk20k_h60 | phase=late | 29,865 / 105 | 0.0195 [0.0074, 0.0343] |
| C_walk20k_h60 | spread<=T1 | 33,893 / 85 | 0.0420 [0.0254, 0.0684] |
| C_walk20k_h60 | T1<spread<=T2 | 56,497 / 105 | 0.0325 [0.0231, 0.0425] |
| C_walk20k_h60 | spread>T2 | 99,901 / 105 | 0.0179 [0.0078, 0.0336] |