# 1-2 minute long scalps with a resting take-profit: no room, even before fees (2026-12-15)
Question (Cooper): a high-win-rate, small-take-profit model trading 1-2 min in the most active periods. Script: `bracket_bound.py` (the per-quantile cost split was printed by a variant of its loop).
Data: `hf_micro_2022` (Terminal dataset, 2022 rows, gated +30%, 09:36-15:45, price >= $1), scored by `hf_cross60` fold 2022 (trained 2020-21 on other tickers). 318,581 rows, 234 events. No 2023+ data read.

Generous ceiling: buy at the ask; a win whenever the 60 s mid high reaches the take-profit (no queue, no trade-through), else sell at the 60 s bid; retail fees.
| model's best | rows / events | 60 s mid move | half spread | fees | win rate at +5 bp take | mean net at +5 / +20 / +80 bp take |
|---|---|---|---|---|---|---|
| all | 318,581 / 234 | -5.7 | 33.0 | 33.3 | 46% | -96 / -97 / -101 |
| top 20% | 63,717 / 141 | -0.7 | 7.6 | 13.1 | 56% | -28 / -29 / -30 |
| top 5% | 15,930 / 94 | +0.2 | 5.4 | 10.9 | 59% | -23 / -23 / -22 |
| top 1% | 3,186 / 83 | +2.5 | 6.6 | 14.8 | 65% | -29 / -29 / -27 |

Read: the bracket moves the win rate, not the mean. The best 1% of moments rise 2.5 bp in a minute against about 20-30 bp of spread and fees. Passive entries were already negative (`../agent_passive_liquidity/REPORT.md`). No Terminal strategy was built: the ceiling is negative.
