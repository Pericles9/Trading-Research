# Pooled Benjamini-Hochberg over the 72 declared regime tests (q = 0.1, m = 72)

Computed by `research/databento_mbo/regimes/pooled_bh.py` from `artifacts/tests_A.csv` (S1-S3, resting orders) and `tests_B.csv` (S4-S6, level crossings); table in `artifacts/pooled_bh_72.csv`.
**Ruling made before pooling:** the primary p is the pre-registered ticker-cluster bootstrap p on 2020-22 (`p_boot_dev`); the three not-estimable ETH-dominant rows per study (6 in all) keep their slot in the 72 with p = 1; the permutation p is a sensitivity.

- Estimable tests: 66 of 72.
- Primary (bootstrap p): 8 of 72 pass BH at q = 0.1.
- Sensitivity, ticker-block permutation p: 0 pass; with the magnitude companion for S4-S6: 0 pass.
- Replicated by the pre-registered rule (BH on 2020-22, plus 2023 same direction with CI excluding zero, plus first-seen sign): 3.

Calibration (from the agents' label-shuffling controls): when regime labels are shuffled across events, the bootstrap p is below 0.10 in 15.2% (resting orders) and 13.7% (level crossings) of tests against a nominal 10%, and 20.0% for the nominal axes of the level-crossings tests. The bootstrap p is therefore anti-conservative here; a 3- to 5-level rank statistic also takes few values, so p at the floor does not mean a large effect.

## All 72 tests, ordered by rank

| rank | stat | axis | p_boot_dev | bh_thr | bh_pass | p_perm_dev | bh_pass_perm | develop_estimate | check_estimate | bc | replicated_by_rule |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | S1 | R1_session_phase | 0.0004998 | 0.001389 | True | 0.802 | False | 0.4 | 0.2 | True | True |
| 2 | S1 | R3_price_bucket | 0.0004998 | 0.002778 | True | 0.0297 | False | 1 | 0.7 | False | False |
| 3 | S3 | R8b_volatility_regime | 0.0004998 | 0.004167 | True | 0.5842 | False | -1 | 0.5 | False | False |
| 4 | S4 | R8a_spread_regime | 0.001613 | 0.005556 | True | 1 | False | -0.5 | -1 | False | False |
| 5 | S5 | R8b_volatility_regime | 0.002997 | 0.006944 | True | 0.4391 | False | 1 | 1 | True | True |
| 6 | S3 | R3_price_bucket | 0.003498 | 0.008333 | True | 0.1386 | False | 0.9 | 0.2 | False | False |
| 7 | S5 | R3_price_bucket | 0.004995 | 0.009722 | True | 0.1058 | False | 0.9 | 0.7 | True | True |
| 8 | S5 | R6_market_attention | 0.008991 | 0.01111 | True | 1 | False | 0.5 | 0.5 | False | False |
| 9 | S2 | R6_market_attention | 0.01549 | 0.0125 | False | 0.3366 | False | -1 | 1 | False | False |
| 10 | S1 | R10a_first_seen | 0.01749 | 0.01389 | False | 0.05941 | False | 4.964 | 5.107 | False | False |
| 11 | S4 | R7_venue | 0.01898 | 0.01528 | False | 0.01996 | False | 0.2267 | 0.1121 | True | False |
| 12 | S1 | R4_momentum_bucket | 0.01949 | 0.01667 | False | 0.4257 | False | -1 | -1 | False | False |
| 13 | S2 | R1_session_phase | 0.02549 | 0.01806 | False | 0.7921 | False | -0.4 | -0.8 | True | False |
| 14 | S4 | R2_time_since_tau | 0.03784 | 0.01944 | False | 0.3903 | False | 0.8 | 1 | False | False |
| 15 | S6 | R1_session_phase | 0.03896 | 0.02083 | False | 0.9541 | False | -0.2 | -0.8 | False | False |
| 16 | S5 | R5_year | 0.04096 | 0.02222 | False | 0.2096 | False | 0.07902 |  | False | False |
| 17 | S6 | R10a_first_seen | 0.05295 | 0.02361 | False | 0.03393 | False | 0.172 | 0.1604 | False | False |
| 18 | S6 | R4_momentum_bucket | 0.05495 | 0.025 | False | 0.2934 | False | -1 | 1 | False | False |
| 19 | S2 | R10a_first_seen | 0.05847 | 0.02639 | False | 0.07921 | False | 6.463 |  | False | False |
| 20 | S4 | R8b_volatility_regime | 0.06094 | 0.02778 | False | 0.3752 | False | 1 | -0.5 | False | False |
| 21 | S5 | R4_momentum_bucket | 0.06693 | 0.02917 | False | 0.1357 | False | -1 | 1 | False | False |
| 22 | S3 | R1_session_phase | 0.09345 | 0.03056 | False | 0.297 | False | 0.8 | 0.6 | False | False |
| 23 | S4 | R3_price_bucket | 0.0969 | 0.03194 | False | 0.1537 | False | -0.8 | -1 | False | False |
| 24 | S3 | R4_momentum_bucket | 0.1124 | 0.03333 | False | 0.3564 | False | -1 | 0.5 | False | False |
| 25 | S4 | R5_year | 0.1309 | 0.03472 | False | 0.08184 | False | 0.2457 |  | False | False |
| 26 | S2 | R8b_volatility_regime | 0.1324 | 0.03611 | False | 0.4851 | False | 1 | 1 | False | False |
| 27 | S1 | R5_year | 0.1374 | 0.0375 | False | 0.2871 | False | 4.625 |  | False | False |
| 28 | S1 | R6_market_attention | 0.1494 | 0.03889 | False | 1 | False | 0.5 | 0.5 | False | False |
| 29 | S4 | R10a_first_seen | 0.1548 | 0.04028 | False | 0.1796 | False | 0.116 | 0.1238 | False | False |
| 30 | S6 | R7_venue | 0.1588 | 0.04167 | False | 0.1876 | False | 0.1176 | -0.2694 | False | False |
| 31 | S1 | R7_venue | 0.1744 | 0.04306 | False | 0.07921 | False | 5.154 | 7.209 | True | False |
| 32 | S3 | R10a_first_seen | 0.1804 | 0.04444 | False | 0.2376 | False | 1.253 | 3.402 | False | False |
| 33 | S5 | R9_halt_context | 0.1888 | 0.04583 | False | 0.3054 | False | 0.1264 | 0.1614 | False | False |
| 34 | S3 | R2_time_since_tau | 0.1974 | 0.04722 | False | 0.297 | False | -0.8 | -0.4 | False | False |
| 35 | S2 | R2_time_since_tau | 0.2074 | 0.04861 | False | 1 | False | -0.5 | -1 | False | False |
| 36 | S1 | R2_time_since_tau | 0.2154 | 0.05 | False | 1 | False | -0.4 | -1 | False | False |
| 37 | S3 | R7_venue | 0.2164 | 0.05139 | False | 0.2871 | False | 1.177 | -0.6107 | False | False |
| 38 | S4 | R6_market_attention | 0.2228 | 0.05278 | False | 1 | False | -0.5 | -0.5 | False | False |
| 39 | S6 | R6_market_attention | 0.2248 | 0.05417 | False | 1 | False | -0.5 | -0.5 | False | False |
| 40 | S3 | R5_year | 0.2354 | 0.05556 | False | 0.3564 | False | 1.539 |  | False | False |
| 41 | S3 | R9_halt_context | 0.2474 | 0.05694 | False | 0.0495 | False | 7.019 | 0.6887 | False | False |
| 42 | S5 | R1_session_phase | 0.2727 | 0.05833 | False | 0.7745 | False | -0.4 | 0.2 | False | False |
| 43 | S5 | R8a_spread_regime | 0.2967 | 0.05972 | False | 0.4511 | False | -1 | -0.5 | False | False |
| 44 | S5 | R10a_first_seen | 0.3107 | 0.06111 | False | 0.2255 | False | 0.03954 | 0.01404 | False | False |
| 45 | S2 | R5_year | 0.3253 | 0.0625 | False | 0.5743 | False | 3.955 |  | False | False |
| 46 | S2 | R4_momentum_bucket | 0.4203 | 0.06389 | False | 1 | False | 0.5 | 0.5 | False | False |
| 47 | S2 | R7_venue | 0.4313 | 0.06528 | False | 0.3762 | False | 3.866 | 0.1823 | False | False |
| 48 | S2 | R3_price_bucket | 0.4473 | 0.06667 | False | 0.8515 | False | 0.2 | 0.8 | False | False |
| 49 | S6 | R5_year | 0.457 | 0.06806 | False | 0.6647 | False | 0.09543 |  | False | False |
| 50 | S4 | R9_halt_context | 0.4948 | 0.06944 | False | 0.8134 | False | 0.05146 | -0.4304 | False | False |
| 51 | S2 | R8a_spread_regime | 0.5282 | 0.07083 | False | 0.9307 | False | 1 | -1 | False | False |
| 52 | S6 | R9_halt_context | 0.5509 | 0.07222 | False | 0.3428 | False | 0.1281 |  | False | False |
| 53 | S4 | R1_session_phase | 0.6923 | 0.07361 | False | 0.9641 | False | 0.2 | 0.8 | False | False |
| 54 | S6 | R8a_spread_regime | 0.7251 | 0.075 | False | 1 | False | -0.5 | 0.5 | False | False |
| 55 | S6 | R3_price_bucket | 0.7622 | 0.07639 | False | 0.6607 | False | 0.3 | 0.3 | False | False |
| 56 | S2 | R9_halt_context | 0.7671 | 0.07778 | False | 0.7822 | False | 0.9729 | -2.734 | False | False |
| 57 | S5 | R2_time_since_tau | 0.7702 | 0.07917 | False | 0.4072 | False | -0.8 | 0.2 | False | False |
| 58 | S4 | R4_momentum_bucket | 0.7862 | 0.08056 | False | 0.6926 | False | 1 | 1 | False | False |
| 59 | S6 | R8b_volatility_regime | 0.7882 | 0.08194 | False | 0.3234 | False | 1 | 0.5 | False | False |
| 60 | S1 | R8b_volatility_regime | 0.8331 | 0.08333 | False | 1 | False | 0.5 | 1 | True | False |
| 61 | S1 | R9_halt_context | 0.8831 | 0.08472 | False | 0.8614 | False | 0.6732 | -1.494 | False | False |
| 62 | S1 | R8a_spread_regime | 0.8881 | 0.08611 | False | 1 | False | -0.5 | -1 | True | False |
| 63 | S5 | R7_venue | 0.8901 | 0.0875 | False | 0.8723 | False | 0.006293 | -0.1578 | False | False |
| 64 | S6 | R2_time_since_tau | 0.9647 | 0.08889 | False | 1 | False | 0 |  | False | False |
| 65 | S3 | R6_market_attention | 0.966 | 0.09028 | False | 1 | False | 0.5 | -1 | False | False |
| 66 | S3 | R8a_spread_regime | 0.999 | 0.09167 | False | 1 | False | -0.5 | 0.5 | False | False |
| 67 | S1 | R10b_eth_dominant |  | 0.09306 | False |  | False |  |  | False | False |
| 68 | S2 | R10b_eth_dominant |  | 0.09444 | False |  | False |  |  | False | False |
| 69 | S3 | R10b_eth_dominant |  | 0.09583 | False |  | False |  |  | False | False |
| 70 | S4 | R10b_eth_dominant |  | 0.09722 | False |  | False |  |  | False | False |
| 71 | S5 | R10b_eth_dominant |  | 0.09861 | False |  | False |  |  | False | False |
| 72 | S6 | R10b_eth_dominant |  | 0.1 | False |  | False |  |  | False | False |
