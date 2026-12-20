# Agent search, wave 1 (2026-12-11): five angles, no surviving long-only edge

Five agents searched 2020-2022 (7,650 events) for a long-only edge priced ask in, bid out, after retail fees. `BRIEF.md` is what they were given. 2023 and 2024 were kept out of the search and used only for frozen, committed rules.

| Lead | 2020-2022 | What ended it |
|---|---|---|
| Day-2 recovery in dormant names (`d_multiday.md`, `b_panel.md`) | +159 bp, n 475 | 2023 read: -90 bp, n 115 (`../agent_day2_dormant/RESULTS.md`) |
| NYSE closing auction, sold at the next open (`c_halts.md`) | +300 bp, n 380 | 2023-24 read: -30 bp, n 107 (`../agent_nyse_close/RESULTS.md`) |
| T0 model with recent-event features (`a_convexity.md`) | +92 bp, n 507 | Trained only on the past: +27 bp (day interval -95, +159), n 279; correctly dated features ranked 43rd of 61 against shifted ones. No held-out read spent |
| T+1..T+3 dip model (`e_ml.md`) | +183 / +234 bp | Halt look-ahead fixed and choices nested: +78 bp (day interval -52, +224), n 274; -75 without 2021Q1. No held-out read spent |

Near miss, not a candidate: "peer washout" (`e_ml.md`, rule B), +141 bp on causal features but -148 in 2022 and +53 without its best five days.

**Read with care.** Over a million cells were viewed in total, most of them automatic screens. These are agent reports: the two held-out reads were run and checked by the lead; the other figures were not independently recomputed.
**Traps found on the way:** halt flags that need the halt to have lasted 5 minutes; `momentum_pct` (the day's final high) in a basis check; spread read from the fill quote; null tests that train on later years; overlapping event folders of which the older can be missing prints.
The working files stayed in a temporary folder and are not kept; `extract.py` and `../agent_day2_dormant/tape.py` rebuild the shared inputs.
