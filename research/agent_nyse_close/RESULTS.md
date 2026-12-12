# NYSE closing-auction purchase, sold at the next open: 2023 and 2024 reads

**Not confirmed. The idea is closed.** Rule and code as committed in `1ba998b`, run once on each year (3,021 events in 2023, 5,092 in 2024). 2023's mean was just above the stop line of 0, so 2024 was read as the pre-registration required.

| Net of fees | trades / tickers / days | mean bp (day-resampled 95%) | median | win | without top 5 tickers |
|---|---|---|---|---|---|
| In sample, 2020-2022 | 380 / 238 / 139 | +300 (122, 452) | +171 | 67% | +235 |
| 2023 | 43 / 32 / 41 | +2 (-172, +174) | +43 | 51% | -108 |
| 2024 | 64 / 46 / 56 | -52 (-202, +132) | -22 | 38% | -189 |
| **2023 + 2024** | **107 / 69 / 97** | **-30 (-159, +97)** | **-21** | **43%** | **-112** |

Required for confirmation: pooled mean >= +50, interval above 0, positive median, positive mean without the top 5 tickers. None of the four was met. No row was flagged as a split and every trade had an exit.
The pooled interval excludes an edge above about +100 bp; it does not exclude a small one.

Regression note: the committed copy reproduced 48 of 49 in-sample trades exactly. The other (AMC 2021-02-02) is read from two overlapping event folders, and the older one lacks the next day's opening cross.
