# Day-2 recovery in previously dormant names: 2023 read

**FAIL on the pre-registered rule (mean <= 0). The idea is closed. 2024 was not read.** Rules, pass line and code as committed in `5635c36`, run once on all 3,021 in-scope 2023 events.

| 2023, net of ask-in / bid-out and retail fees | trades / tickers | mean bp (ticker 95%) | median | win | without top 1% of trades |
|---|---|---|---|---|---|
| **C1 (primary)** | 115 / 110 | **-90 (-283, +95)** | -183 | 37% | -121 |
| C2 | 110 / 103 | -111 (-297, +76) | -209 | 36% | -139 |
| P3 | 81 / 77 | -264 (-566, +89) | -145 | 37% | -386 |

In sample (2020-2022) the same rules showed +159, +168 and +214 bp with intervals above zero, positive in all three years, with dose response, placebo days and stable neighbours. None of that survived a new year.
The intervals are wide, so 2023 alone does not show the trade loses money; it does show that the in-sample evidence, after about 106,000 configurations viewed, was not evidence of an edge.

Verification: `verify.py` agreed on every one of the 203 events it could check (143 trades priced, largest gap 0 bp); one event was not checked because the ticker "NA" is parsed as missing when the CSV is read.
