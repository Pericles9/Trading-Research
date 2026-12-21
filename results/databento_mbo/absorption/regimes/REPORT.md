# Bid absorption by regime: the registered regime read (2026-12-21)

**Result.** In no regime is a held Nasdaq bid followed by higher prices than a broken one.
- No level of any of the 12 regime axes meets the registered support rule: a contrast of at least +10 bp with the interval above 0 in both halves.
- No level passes the trading gate. The best level, low spread, loses −63.8 bp in H1 and −54.8 bp in H2 buying at the ask and selling at the
  bid 60 s later. The worst, high spread, loses about −190 bp.

**What does change with regime is how bad absorption is.** 4 of 12 axes replicate their H1 ordering on H2 and on first-seen tickers. Shuffled
regime labels replicate 0.3 axes on average (95th percentile 1, maximum 2 in 200 runs), and the 900 s placebo replicates 0. In every
replicating axis, the better end sits near zero, not above it:
- **Time since the +30% crossing:** absorption is worst in the first 5 minutes (−44.3 bp H1, −37.5 bp H2, −60.4 bp first-seen) and about 0
  at 15–30 minutes in H2.
- **Firings so far that day:** worst on the first few firings (−32.8 / −25.6 / −41.4 bp). This is largely the same thing as the first
  5 minutes: 93% of firings in the first 5 minutes are also in the "few so far" tercile.
- **Session:** worst at the 09:30–10:00 open (−29.8 / −21.7 / −31.9 bp), about 0 premarket.
- **Price:** under $1 is +14.8 / +14.9 bp, with both intervals including 0, against −16.2 / −11.0 bp at $1–5.

All four replicating axes overlap cuts already seen on this pool in the registered read's descriptive strata. The registration listed them as
not fresh. The five fresh axes replicate none: trend, distance below the high, activity, attention and Nasdaq share.

- Registration: `config/mbo_absorption_regimes.json` (hash `ebc1a22565bc`, committed in `3d4ad45` before any regime outcome was read). It
  builds on `config/mbo_absorption.json` (`21b402fc140c`).
- Code:
  - indicator `Terminal/replay_terminal/indicators/agent_mbo_absorption_regime.py` (Terminal self-test passed, no look-ahead)
  - read `research/databento_mbo/absorption/regimes.py`
  - charts `research/databento_mbo/absorption/regime_charts.py`
- Numbers: `results/databento_mbo/absorption/regimes/regimes.json`; per-firing labels: `firings_labelled.parquet`.
- Reproduce:

  ```
  regimes.py read mbo_absorption_regime_pool mbo_absorption_regime_pool_lag2000
  ```

  The regime datasets are `regime_spec()` on `pool.json`, 2,045 event-days, 0 failed. The read refuses to run on a different registration.

## 1. What was different from the registered read

- **The registered read** (`results/databento_mbo/absorption/REPORT.md`) pooled every firing into one per-event-day contrast. It was −28.0 / −19.7 bp
  at 60 s, and weighting by firing gave about 0.
- **Primary weight changed to the event-day fixed-effect weight**, n_absorb × n_broken / (n_absorb + n_broken), the weight of a regression with
  event-day fixed effects. This was chosen after the weighting finding and is disclosed in the registration. The equal-day contrast is in
  `regimes.json` beside every cell.
- **Twelve axes, each read on the firing's own decision row:**

| Axis | What it measures | Fresh on this pool? |
|---|---|---|
| A1 trend | 5-min mid return | yes |
| A2 off high | mid against the day's high so far | yes |
| A3 activity | 5-min consolidated $ | yes |
| A4 volatility | 60 s | overlaps a seen stratum |
| A5 attention | other momentum names in the panel | yes |
| A6 session | | overlaps a seen stratum |
| A7 time since the crossing | | overlaps a seen stratum |
| A8 price | | overlaps a seen stratum |
| A9 spread | | overlaps a seen stratum |
| A10 Nasdaq share | 5 min | yes |
| A11 earlier halt that day | | yes |
| A12 firings so far that day | | overlaps the seen whole-day count |

- **Tercile cut points** come from H1 firings without outcomes: `regimes.json` `cuts_from_H1`.
- **Rule:** the pair of levels with the largest difference on H1 must keep its sign on H2 with a ticker 95% interval excluding 0, and the sign
  must hold on H2 first-seen.
- **Coverage:** no axis was dropped. The most unlabelled was trend, at 2.3% of H1 firings.

## 2. Gated firings

| Slice | Absorption | Broken |
|---|---|---|
| H1 (Jan–Jun 2023) | 14,897 | 23,473 |
| H2 (Jul–Dec 2023) | 13,584 | 21,420 |
| H2 first-seen | 5,479 | 8,782 |

Event-days per level are in each per-axis chart's x labels and in `regimes.json` `levels`.

## 3. Heterogeneity: the H1-chosen pair and its replication (chart `charts/13_replication.html`)

Difference in the fixed-effect contrast between the higher and lower H1 level, bp, mean [ticker 95% CI].

| Axis | H1 pair (higher − lower) | H1 | H2 | H2 first-seen | Replicates |
|---|---|---|---|---|---|
| A1 trend | falling − rising | +15.8 [+0.3, +31.2] | −7.9 [−24.9, +9.6] | −4.4 | no |
| A2 off high | near high − deep below | +3.4 [−10.3, +17.4] | +3.9 [−13.2, +21.6] | +15.4 | no |
| A3 activity | quiet − mid | +15.6 [−1.7, +33.5] | +14.8 [−1.3, +31.3] | +3.1 | no |
| A4 volatility | low − high | +31.5 [+16.1, +46.5] | +14.6 [−2.2, +31.0] | +25.8 | no |
| A5 attention | low − high | +16.7 [+1.1, +33.0] | +7.5 [−9.0, +24.2] | +11.6 | no |
| A6 session | premarket − open | +25.2 [+3.9, +48.2] | +27.3 [+6.5, +48.9] | +30.9 | **yes** |
| A7 since crossing | 15–30 min − 0–5 min | +31.4 [+13.5, +49.5] | +37.1 [+18.2, +57.1] | +63.5 | **yes** |
| A8 price | < $1 − $1–5 | +31.1 [+9.2, +53.1] | +25.9 [+6.6, +43.8] | +18.4 (56 tickers) | **yes** |
| A9 spread | low − high | +19.4 [+0.3, +38.6] | +16.4 [−2.8, +34.9] | +32.4 | no |
| A10 Nasdaq share | low − mid | +3.5 [−10.3, +16.5] | +0.3 [−16.5, +16.4] | +4.7 | no |
| A11 earlier halt | none so far − earlier halt | +25.4 [−15.3, +72.8] | +21.0 [−18.0, +66.5] | +35.8 (13 tickers, sign only) | no |
| A12 firings so far | many − few | +23.9 [+9.8, +38.0] | +22.8 [+5.7, +40.1] | +46.7 | **yes** |

H1 is biased away from 0 by construction, because the pair was chosen there. **Shuffle control** (chart `14_shuffle_null.html`): over 200 runs
with regime labels permuted inside each half, a mean of 0.31 axes replicated (95th percentile 1, maximum 2), and 25.5% of runs had any. The
real count is 4. The hard stop (a shuffle mean of 2 or more) did not fire.

## 4. The levels on the replicating axes (charts `06`, `07`, `08`, `12`)

Fixed-effect contrast at 60 s, bp [ticker 95% CI], with paired event-days.

| Level | H1 | H2 | H2 first-seen |
|---|---|---|---|
| since crossing 0–5 min | −44.3 [−61.1, −27.9] (630) | −37.5 [−54.0, −22.0] (586) | −60.4 [−85.2, −38.9] (248) |
| since crossing 5–15 min | −15.2 [−26.4, −4.2] (623) | −11.3 [−22.1, −0.4] (582) | −14.5 [−31.4, +3.4] (244) |
| since crossing 15–30 min | −13.0 [−21.1, −4.6] (602) | −0.4 [−11.8, +11.5] (555) | +3.1 [−20.2, +29.1] (240) |
| firings so far: few | −32.8 [−44.9, −20.3] (797) | −25.6 [−37.9, −13.9] (744) | −41.4 [−56.7, −26.6] (327) |
| firings so far: mid | −21.7 [−31.7, −11.8] (499) | −13.1 [−24.5, −2.1] (448) | −13.7 [−30.4, +2.5] (181) |
| firings so far: many | −8.9 [−17.4, −0.1] (284) | −2.8 [−15.6, +10.2] (246) | +5.3 [−21.1, +34.6] (96) |
| session: premarket | −4.6 [−15.7, +6.6] (274) | +5.5 [−6.6, +17.7] (234) | −1.0 [−19.0, +20.8] (94) |
| session: open 09:30–10:00 | −29.8 [−50.8, −10.9] (68) | −21.7 [−39.5, −5.2] (91) | −31.9 [−57.7, −9.4] (53) |
| session: regular 10:00–16:00 | −14.9 [−24.0, −5.6] (510) | −7.3 [−16.3, +1.9] (478) | −11.8 [−27.4, +3.7] (215) |
| price < $1 | +14.8 [−5.2, +35.3] (212) | +14.9 [−2.8, +30.8] (231) | −0.5 [−34.5, +24.6] (86) |
| price $1–5 | −16.2 [−24.8, −7.8] (458) | −11.0 [−19.1, −2.7] (391) | −18.9 [−31.4, −5.9] (167) |
| price ≥ $5 | −15.5 [−27.1, −5.2] (178) | −1.6 [−16.1, +14.4] (167) | −1.6 [−25.3, +26.7] (86) |

The post-16:00 level holds 12 event-days per half. It is in chart 06 and is too thin to read.

**Overlap between axes:**
- 93% of firings in the first 5 minutes are in the "few so far" tercile, and 65% of 15–30 minute firings are in "many". A7 and A12 measure
  largely the same thing.
- Session is not the same as time since the crossing: each session level has 18–28% of its firings in the first 5 minutes.
- Price does not track firing count: each price level is about one third few, mid and many.

**Horizons** (`regimes.json` `levels_by_h`, H1): at 5 s every since-crossing level is positive (+3.1 / +9.0 / +6.3 bp). At 300 s all are
strongly negative (−105.9 / −70.7 / −52.0 bp). Under $1 is +14.8 at 5 s and +27.1 at 30 s, against −2.5 and −3.5 for the other price levels.

## 5. The fresh axes: trend and distance below the high (charts `01`, `02`, `16`)

- **Trend:**
  - H1 has absorption worst when the last 5 minutes were rising: −20.7 [−34.5, −6.9] bp, against −5.0 when falling or flat.
  - H2 does not repeat it: rising is +3.4 [−12.6, +18.6], falling −4.6.
- **Distance below the high:** no level is distinguishable from 0 in H1. In H2, pullback is +8.7 [−4.0, +21.2].
- **The "held bid on a pullback in an up-move" cells** (rising × pullback, chart 16):
  - H1: −5.3 bp (287 event-days); H2: +17.8 bp (254).
  - Rising × deep below goes −23.5 → +26.5.
  - The trend × distance cells do not hold their sign from H1 to H2. Their absorption firings' round trips are −83 to −147 bp.

## 6. Trading (chart `15_trading_by_level.html`)

**No level passes the trading gate.** Absorption firings, buying at the ask 500 ms after the decision and selling at the bid 60 s later, bp
[ticker 95% CI]; firings / tickers; no fees.

| Level | H1 | H2 | Mid markout − 70.98 bp stack, H1 / H2 |
|---|---|---|---|
| spread low (best) | −63.8 [−77.5, −50.6]; 5,295 / 273; about −2.5 cents | −54.8 [−67.5, −43.2]; 5,235 / 280 | −79.7 / −73.9 |
| firings so far: many | −83.3 [−101.3, −66.3]; 5,089 / 187 | −72.0 [−88.3, −57.0]; 4,950 / 156 | −85.7 / −75.6 |
| activity busy | −86.4 [−107.3, −68.0]; 5,184 / 139 | −58.4 [−78.0, −39.9]; 4,063 / 116 | −90.8 / −68.1 |
| volatility low | −90.1 [−103.4, −77.2]; 4,402 / 345 | −78.7 [−91.8, −67.9]; 3,949 / 336 | −89.5 / −83.2 |
| firings so far: few | −152.0; 4,998 / 395 | −158.6; 4,490 / 408 | −81.1 / −86.3 |
| spread high (worst) | −190.2; 4,442 / 350 | −189.6; 3,972 / 342 | −82.9 / −83.2 |

Every level of every axis is in `regimes.json` `trading`, with 5 / 30 / 300 s.

## 7. Controls (charts `14`, `17`)

- **Label shuffle:** 0.31 axes replicate on average (section 3).
- **900 s time-shift placebo:** 0 of 12 axes replicate.
- **Planted +30 bp on "rising"** (kinds deranged within each event-day first):
  - recovered; the rule chose rising − falling;
  - H1 +37.6 [+17.3, +58.0], H2 +55.9 [+35.0, +77.0], first-seen +42.3 [+7.0, +76.9].
- **Signal lag 2 s** on A1–A3:
  - The A1 and A2 rules still do not replicate.
  - A3 (activity), which did not replicate at 500 ms, does at 2 s: quiet − mid, H2 +19.7 [+3.3, +37.0], first-seen +10.0.
  - The level values move by a few bp (chart 17).
  - A3 is fragile to the lag and is not counted.

## 8. What has not been tried

- A within-day match on time since the crossing, so that A6 and A8 can be separated from the first-minutes effect. The first-minutes effect
  itself has only been seen on 2023, and its axis overlaps a stratum already seen.
- The under-$1 level at 30 s (+27.1 bp H1) as its own registered question.
- Any year other than 2023: 2020-22 are on the desktop; 2024 is not read; 2025 is sealed.
- Absorption as an exit or stand-aside input, in the first 5 minutes after the crossing where it is most negative. The long-only exit family
  requires an entry with positive gross expectancy first.
- Interactions beyond trend × distance below the high.

## 9. Deviations

- Chart captions, labels and layout were fixed after a visual check. No data changed.
- `regimes.py` gained a field that keeps the per-run shuffle counts. This was committed with the chart script before the read (`a55f5b1`).
- The A7/A12 overlap table in section 4 is a post-read check, labelled as such.
