# Does volume rotate between the day's scanner names?

2026-12-22. Config `config/volume_rotation.json` (hash b1d9b3b222be), committed before any result was read. Code `research/volume_rotation/run.py`, `amend1.py`, `charts.py`. Volume only: no price outcome was read and nothing was fitted.

## Answer
Mostly it goes home. When the most-traded live name goes quiet, the other live names trade about as much as they would have anyway. By the registered rule the overall read is **mixed**: a small positive lean in both periods, neither interval clear of zero. One regime is clear of zero in both periods: when the day's pool is already fading, the other names trade about 6% more than normal.

## Method
- Leader: largest dollar rate over 30 minutes among names that had already crossed +30%. Quiet: its next 10 minutes run at a third of that rate or less.
- Measure: log change in the other live names' combined dollar rate, from those 30 minutes to the 30 minutes starting with the quiet window, minus the same thing at moments when the leader was steady.
- 2025 not read; early-close days left out. 95% intervals resample dates and leader tickers; the wider is shown.

## Amendment 1, made after the first full read
The registered matching (30-minute clock bins) failed its null control in 2023-24: -0.067 [-0.094, -0.039], where it should be 0. Volume trends inside a 30-minute bin. Controls now share the exact 5-minute slot, year and live-count band. All 10 null draws (5 per period) then include 0. The registered result was +0.003 [-0.033, +0.038] and -0.021 [-0.048, +0.007]; it is kept in `summary_full.json` and is not relied on.

## Results (amended matching)
| | 2020-22 | n | 2023-24 | n |
|---|---|---|---|---|
| **all (primary)** | +0.024 [-0.010, +0.060] | 1,354 | +0.026 [-0.000, +0.052] | 1,689 |
| first-seen leader tickers | +0.025 [-0.011, +0.061] | 1,348 | +0.006 [-0.048, +0.059] | 490 |
| premarket | -0.003 [-0.089, +0.088] | 313 | -0.015 [-0.066, +0.038] | 694 |
| to 11:00 | -0.020 [-0.113, +0.074] | 228 | +0.061 [-0.020, +0.144] | 218 |
| 11:00-12:00 | +0.101 [+0.016, +0.183] | 206 | +0.053 [-0.012, +0.118] | 194 |
| 12:00-14:00 | +0.018 [-0.042, +0.075] | 382 | +0.046 [+0.001, +0.090] | 358 |
| 14:00-close | +0.046 [-0.021, +0.117] | 225 | +0.066 [+0.011, +0.125] | 225 |
| pool still hot | +0.007 [-0.044, +0.058] | 685 | +0.019 [-0.019, +0.060] | 913 |
| **pool fading** | **+0.064 [+0.017, +0.110]** | 564 | **+0.054 [+0.017, +0.089]** | 664 |
| 2-3 names live | -0.018 [-0.084, +0.049] | 603 | -0.034 [-0.101, +0.035] | 501 |
| 4-7 live | +0.069 [+0.027, +0.113] | 575 | +0.026 [-0.016, +0.071] | 619 |
| 8+ live | +0.022 [-0.041, +0.084] | 176 | +0.080 [+0.047, +0.113] | 569 |
| planted: 1% of the lost dollars moved to the others | +0.076 [+0.042, +0.110] | 1,354 | +0.060 [+0.034, +0.086] | 1,689 |

Fading = the pool trades below half its best earlier 30 minutes of the same segment. Halt-like pauses: n 23 and 30, too few to read.

**One name taking over.** Chance that another live name at least triples its rate, against matched moments: -0.5 points [-2.3, +1.4] and +2.2 points [+0.2, +4.1]. Not clear in both periods; not clear in both for the fading regime either.

**What happened next** (registered run, n 1,421 and 1,766): the leader came back within 20 minutes 18% / 17%; another name woke while the leader stayed down 12% / 21%; neither 70% / 62%. Other names wake about as often when the leader is steady, so the middle figure is not evidence of rotation.

**Is the day's pool fixed? (exploratory, added after the first read)** Regular-hours dollars from 11:00 per name crossed by 11:00, against the number of such names, year means removed. A fixed pool gives slope -1, independent names 0. Observed -0.24 [-0.39, -0.08] (739 days) and -0.36 [-0.55, -0.16] (495 days): twice the names goes with roughly 15-22% less volume each. Total volume still rises with the number of names. Weaker extra names on crowded days would look the same, so this is not proof of sharing.

## Limits
- The archive holds only names that reached +30% that day. Volume moving to any other stock looks like it went home.
- The amendment was chosen after seeing results, though it was chosen because a control failed.
- Ten regime rows were read per period. Fading was the only one clear in both.
- A leader's burst can lift every name, and the fall back would then hide rotation. Matching on pool heat as well gives +0.041 [+0.004, +0.077] and +0.031 [+0.004, +0.059].

## Charts
`charts/excess_by_clock.html` (distributions), `charts/effects_and_controls.html`, `charts/time_profile.html`

## Reproduce
`run.py panel`, `run.py dev`, `run.py full`, then `amend1.py moments`, `amend1.py A`, `amend1.py B`, `amend1.py pool`, `charts.py`

---

# Part 2: does price follow?

2026-12-22. Config `config/volume_rotation_price.json` (hash 546cf5207b7c), committed before any return was read. Code `price.py`, `price_cost.py`, `price_check.py`, `price_charts.py`.

## Answer
**No.** Buying the other live names when the leader goes quiet on a fading day lost money in both periods, and it did not make money even before costs.

## Method
Long only, regular hours. Decide at the end of the 10-minute quiet window, buy in the second minute after it at the midpoint plus half the spread, sell at the midpoint minus half the spread; $0.013 per share round-trip fees. A name counts only once it has printed +30% in regular hours, because the archive selects on that. Names need $5,000 a minute of volume and an entry spread of 200 bp or less.

## Results: fading days, 30-minute hold, bp
| | 2020-22 (n 476) | 2023-24 (n 553) |
|---|---|---|
| **all other names, after costs (primary)** | **-147 [-176, -117]** | **-259 [-291, -228]** |
| all other names, before costs | -3 [-30, +27] | -35 [-61, -8] |
| next most-traded name, after costs | -129 [-170, -87] | -207 [-271, -144] |
| name whose volume rose most, after costs | -157 [-200, -115] | -288 [-345, -230] |
| name whose volume rose most, before costs | -19 [-62, +23] | -77 [-132, -26] |

Basket after costs at the other holds: 10 minutes -139 / -243, 60 minutes -165 / -262, to 15:55 -170 / -246. Hot days, 30 minutes: -180 [-222, -136] (n 395) and -278 [-329, -229] (n 358). Every year was negative (2020 -142, 2021 -123, 2022 -164, 2023 -244, 2024 -273). No arm at any hold on either kind of day had a mean above zero after costs.

**Costs.** Mean round trip per name: spread 69 bp plus fees 65 bp in 2020-22 (n 1,381 names), 79 plus 139 in 2023-24 (n 2,826). The fee is per share, so it is large on cheap names (median price $3.60 and $2.50). With no costs at all the basket still does not make money.

## Controls
- The null on the comparison with steady moments failed in 2023-24 (about -47 bp on every draw). Cause: one corrupt quote on 2024-08-29 that shows a 746,114 bp return in the steady group. Without returns beyond 3,000 bp all five draws include 0, and the comparison is -17 [-43, +10]; in 2020-22 it is +9 [-20, +38].
- One of the five 2020-22 null redraws in the check run (untrimmed) missed 0 narrowly (-29 [-53, -3]); the five registered draws all include it.
- The primary result does not use the steady group. No quiet moment had a return beyond 3,000 bp.
- 354 and 39 name-and-hold exits had no later quote and were left out (counted over quiet and steady moments).

## Limits
- Minute-average quotes, not tick fills. 2024 has been read by earlier return studies.
- The universe drops whole-day outliers using end-of-day information, which removes some of the biggest up days.

Chart: `charts/price_fading_basket_30min.html`. Reproduce: `price.py panel`, `price.py dev`, `price.py A`, `price.py B`, `price_cost.py`, `price_check.py A`, `price_check.py B`, `price_charts.py`.
