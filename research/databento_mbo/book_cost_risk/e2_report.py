"""Assemble results/databento_mbo/book_cost_risk/REPORT_E2.md from e2_results.json (tables are generated; prose is fixed text written after reading the results)."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("E:/Trading Research")
ART = ROOT / "results/databento_mbo/book_cost_risk/e2_artifacts"
R = json.load(open(ART / "e2_results.json"))
FZ = json.load(open(ART / "e2_frozen.json"))
rows = pd.DataFrame(R["rows"])
SL = ["2020-22", "2023", "2020-22 first-seen", "2023 first-seen"]
TESTS = [("T1", "O_minexc", 10), ("T2", "O_minexc", 60), ("T3", "O_rvratio", 10), ("T4", "O_rvratio", 60), ("T5", "O_spreadw", 10), ("T6", "O_spreadw", 60)]


def ci(c, f="{:+.3f}"):
    return "[" + f.format(c[0]) + ", " + f.format(c[1]) + "]" if isinstance(c, list) else "n/a"


def tbl(headers, body):
    return "\n".join(["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)] + ["| " + " | ".join(str(x) for x in r) + " |" for r in body])


def main_table():
    out = []
    for sl in SL:
        s = rows[rows["slice"] == sl].set_index("test")
        body = []
        for t, o, h in TESTS:
            r = s.loc[t]
            body.append([t, f"{o} {h} s", f"{r['n']:,}", r["n_clusters"], f"{r['n_alarm_book']:,} ({r['rate_book']:.2%})", f"{r['base_rate']:.1%}",
                         f"{r['p_alarm']:.1%} / {r['p_noalarm']:.1%}", f"{r['diff'] * 100:+.2f} pp {ci([x * 100 for x in r['diff_ci']], '{:+.2f}')}",
                         f"{r['auc_book']:.4f} / {r['auc_vol']:.4f}", f"{r['lift']:+.4f} {ci(r['lift_ci'], '{:+.4f}')}", f"{r['auc_book_vs_half']:+.4f} {ci(r['auc_book_vs_half_ci'], '{:+.4f}')}",
                         f"{r['n_eff_alarm']:,.0f} ({r['n_eff_ratio']:.2f})"])
        out.append(f"**{sl}**\n\n" + tbl(["test", "outcome, h", "n points", "tickers", "alarm points (rate)", "worst-decile base rate", "P(tail alarm) / P(tail no alarm)", "tail difference (95% CI)",
                                         "AUC book / AUC vol", "**AUC lift** (95% CI)", "book AUC - 0.5 (95% CI)", "n_eff of alarm group (ratio to n)"], body))
    return "\n\n".join(out)


def sens_table():
    s = pd.DataFrame(R["sens"])
    body = []
    for sl in ("2020-22", "2023"):
        for t, o, h in TESTS:
            for v in s[(s["slice"] == sl) & (s["test"] == t)]["variant"].unique():
                r = s[(s["slice"] == sl) & (s["test"] == t) & (s["variant"] == v)].iloc[0]
                lift = f"{r['lift']:+.4f} {ci(r['lift_ci'], '{:+.4f}')}" if isinstance(r.get("lift_ci"), list) else f"{r['lift']:+.4f}"
                d = f"{r['diff'] * 100:+.2f} pp {ci([x * 100 for x in r['diff_ci']], '{:+.2f}')}" if isinstance(r.get("diff_ci"), list) else ""
                body.append([sl, t, v, f"{int(r['n']):,}", lift, d])
    return tbl(["slice", "test", "variant", "n points", "AUC lift (95% CI)", "tail difference (95% CI)"], body)


def controls_table():
    c = pd.DataFrame(R["controls"])
    body = []
    for sl in ("2020-22", "2023"):
        for kind in ("time-shift placebo", "blind (other event's book, same clock time)"):
            for t, o, h in TESTS:
                s = c[(c["slice"] == sl) & (c["kind"] == kind) & (c["test"] == t)]
                body.append([sl, kind, t, f"{int(s['n'].iloc[0]):,}", f"{s['rate'].mean():.2%}", f"{s['auc'].mean():.4f} [{np.percentile(s['auc'], 2.5):.4f}, {np.percentile(s['auc'], 97.5):.4f}]",
                             f"{s['diff'].mean() * 100:+.2f} pp [{np.percentile(s['diff'], 2.5) * 100:+.2f}, {np.percentile(s['diff'], 97.5) * 100:+.2f}]"])
    return tbl(["slice", "control (50 repetitions)", "test", "n points", "mean alarm rate", "AUC of the control alarm: mean [2.5, 97.5 pct of repetitions]", "tail difference: mean [2.5, 97.5]"], body)


def pos_table():
    p = pd.DataFrame(R["positive"])
    body = [[r["slice"], r["test"], f"{r['n']:,}", r["n_clusters"], f"{r['n_alarm']:,} ({r['rate']:.2%})", f"{r['p_alarm']:.1%} / {r['p_noalarm']:.1%}", f"{r['diff'] * 100:+.2f} pp {ci([x * 100 for x in r['diff_ci']], '{:+.2f}')}",
             f"{r['auc']:.4f} {ci(r['auc_ci'], '{:.4f}')}", f"{r['thinning_alarm_auc_same_points']:.4f}"] for _, r in p.iterrows()]
    return tbl(["slice", "test", "n points", "tickers", "spread-widening alarm points (rate)", "P(tail alarm) / P(tail no alarm)", "tail difference (95% CI)", "AUC (95% CI)", "thinning-alarm AUC on the same points"], body)


def vm_table():
    v = pd.DataFrame(R["volmatched"])
    body = [[r["slice"], r["test"], f"{r['n']:,}", r["n_clusters"], f"{r['n_alarm']:,}", f"{r['diff_std'] * 100:+.2f} pp {ci([x * 100 for x in r['ci']], '{:+.2f}')}"] for _, r in v.iterrows()]
    return tbl(["slice", "test", "n points", "tickers", "alarm points", "tail difference standardised over deciles of trailing vol (95% CI)"], body)


def mag_table():
    m = pd.DataFrame(R["magnitude"])
    body = []
    for _, r in m.iterrows():
        body.append([r["slice"], f"{r['test']} (h={r['h']} s)", f"{r['n_alarm']:,} / {r['n_noalarm']:,} / {r['n_volalarm']:,}", r["n_clusters"],
                     f"{r['mean_alarm']:.1f} / {r['mean_noalarm']:.1f} / {r['mean_volalarm']:.1f}", f"{r['median_alarm']:.1f} / {r['median_noalarm']:.1f} / {r['median_volalarm']:.1f}",
                     f"{r['p10_alarm']:.0f} / {r['p10_noalarm']:.0f} / {r['p10_volalarm']:.0f}",
                     f"{r['mean_diff_alarm_minus_no']:+.1f} {ci(r['mean_diff_ci'], '{:+.1f}')}", f"{r['mean_diff_volalarm_minus_no']:+.1f} {ci(r['mean_diff_vol_ci'], '{:+.1f}')}"])
    return tbl(["slice", "outcome", "n: book alarm / no book alarm / vol alarm", "tickers", "mean O_minexc bp", "median bp", "10th pct bp", "mean difference, book alarm minus no alarm (bp, 95% CI)", "mean difference, vol alarm minus no book alarm (bp, 95% CI)"], body)


def gate_table():
    body = []
    for w, lab in (("develop", "2020-22"), ("check", "2023")):
        g = R["gate"][w]
        body.append([lab, f"{g['n_events']}", f"{g['n_lattice']:,}", f"{g['n_valid']:,} ({g['n_valid'] / g['n_lattice']:.1%})", f"{g['gate']['no_mid_or_sigma']:,}", f"{g['gate']['no_touch']:,}", f"{g['gate']['qdev_gt_gate']:,}",
                     f"{g['gate']['no_spread']:,}", f"{g['gate']['no_prev_depth']:,}", f"{g['gate']['no_rv60']:,}"])
    return tbl(["slice", "event-days", "lattice points", "valid", "no mid or sigma", "no Nasdaq touch", "|Nasdaq mid - consolidated mid| > 100 bp", "no spread at u", "no valid near-band depth at u - 5 s (D(u-5)=0 or undefined)", "no 1-min realised vol"], body)


def bh_table():
    a = pd.DataFrame(R["bh_2020_22"]); b = pd.DataFrame(R["bh_2020_22_directional"])
    t1 = tbl(["rank", "test", "raw two-sided p (bootstrap floor 0.0005)", "BH threshold k*0.10/14", "passes"], [[r["rank"], r["test"], f"{r['raw_p']:.4f}", f"{r['bh_threshold_m14']:.4f}", r["passes_stepup"]] for _, r in a.iterrows()])
    t2 = tbl(["rank", "test", "raw one-sided p (lift > 0)", "BH threshold k*0.10/14", "passes"], [[r["rank"], r["test"], f"{r['raw_p_one_sided_lift_gt_0']:.5f}", f"{r['bh_threshold_m14']:.4f}", r["passes_stepup"]] for _, r in b.iterrows()])
    return t1, t2


def main():
    g = R["gate"]
    cuts = R["cuts"]
    t_two, t_one = bh_table()
    md = f"""# E2: does a thinning Nasdaq book flag larger adverse tails than trailing volatility alone? (risk prediction only)

Written 2026-12-17. Pre-registration of record: `config/book_cost_risk.json`, experiment `E2_thinning_risk` (unchanged). Plan written before any outcome: `results/databento_mbo/book_cost_risk/e2_PLAN.md`. Frozen detector, written before any outcome: `results/databento_mbo/book_cost_risk/E2_FROZEN.md`. Code: `research/databento_mbo/book_cost_risk/e2_*.py`.
Artifacts: `results/databento_mbo/book_cost_risk/e2_artifacts/`; charts: `.../e2_charts/`. Copy of this report: `results/reports/databento_mbo_book_cost_risk_E2_report.md`.

**Read this first (applies to every number below).**
- **Risk prediction only (D26, D43).** Nothing here is an entry or exit timing signal, no stand-aside rule is specified or backtested, nothing short is specified (D5). The outcomes are risk quantities for a long position.
- **Nasdaq's book only** (Nasdaq-routed prints were 7-44% of SIP prints on the pilot days, median about 26%). The consolidated mid and spread come from the SIP. The detector sees one venue.
- **Selection:** every event-day is a spine momentum event (D4 Amendment A13: the rejected population is on no table). All results are conditional on that selection.
- **No trade signing.** The near-band depth is the resting order's own side, both sides summed. No flow, CVD, OFI, `fill_b`/`fill_a`.
- 2024 was not read (seen slice); 2025 is sealed (D40). Every file read is dated 2020-01-07 to 2023-12-28 (asserted in code). Offline (D14).
- **Headline in one paragraph.** Against the pre-registered comparator (a trailing-volatility-only alarm firing at the same rate), the thinning alarm has a *negative* AUC lift for 4 of the 6 tests (O_minexc: about -0.065 to -0.088; O_spreadw: about -0.014 to -0.032) and a *positive* lift of about +0.023 to +0.029 for the two O_rvratio tests.
  The positive lift is produced by the comparator, not by the book: trailing volatility has AUC 0.47-0.48 (below chance) for O_rvratio because it is the denominator of that ratio, while the book alarm alone sits at AUC 0.4955-0.5032 on 2020-22 and 2023 (about chance; the interval of AUC - 0.5 includes zero for T3 on 2020-22, and excludes it on both sides across T3 2023 and T4).
  The book alarm's own tail-probability difference is small (about -2.5 to +1.6 percentage points on 2020-22 and 2023 pooled) and its mean effect on the lowest mid over the next 10 s is -1 to -3 bp, against 50 bp median spread and 71 bp round-trip stack. This is the shape of the evidence; see sections 5 and 7 for what is and is not shown.

## 1. Questions and pre-specified outcomes
Question (verbatim from the pre-registration): does a thinning burst (near-band depth falling quickly) flag larger adverse tails over the next 60 s than trailing volatility alone, at the same alarm rate?
(The pre-registration's detector clause also mentions "or cancel rate far above its own baseline"; the declared detector text is the near-band depth clause only, one definition. No cancel-rate detector was built; see section 9.)

The 6 declared tests = {{O_minexc, O_rvratio, O_spreadw}} x {{10 s, 60 s}}. Statistic: AUC lift of the alarm over a same-alarm-rate trailing-volatility-only alarm for the event "the outcome is in its own worst decile"; also the plain tail-probability difference alarm minus no alarm.
Failure criterion (pre-registered): AUC lift below 0.02 on 2023, or no lift on first-seen tickers, or the lift vanishes against the same-alarm-rate trailing-volatility detector. Family: 14 tests, BH q = 0.10 (E1 6 + E2 6 + E3 2; the coordinator pools).

## 2. Data and event selection
| Item | Value |
|---|---|
| Event lists | the resting-order study's frozen list `results/databento_mbo/resting_orders/artifacts/event_list.json` (sha256 `795237de...033e1b`), `stage2` (2020-22) and `stage3` (2023); `stage4` (2024) never opened |
| 2020-22 (develop) | 300 listed, 299 unique event-days; SNDL 2021-11-12 fails in the Terminal DayStore merge (ArrowTypeError, same as the resting-order study); **298 event-days, 258 tickers**; first-seen: 79 event-days / 79 tickers |
| 2023 (check) | **120 event-days, 112 tickers**; first-seen: 12 event-days / 12 tickers (too thin for calibrated intervals; a sign check) |
| Replay | the committed per-order kernel `research/databento_mbo/resting_orders/replay.py` by import, unmodified, re-run on a 5 s grid (the committed cache has 10 s snapshots, so D(u - 5 s) did not exist). On the 2 event-days checked the 10 s lattice values equal the committed cache exactly (max abs difference 0.0). |
| Lattice | 09:30:00 to 15:59:50 ET every 10 s: 2,340 points per event-day |

**Gate (valid lattice point).** Reasons overlap; a point can fail several. The `|Nasdaq mid - consolidated mid| > 100 bp` count reconciles with the resting-order report (2023: 31,394 exact; 2020-22: 61,795 here against 61,634 there, the difference being the 173 no-mid points that fail this test by NaN).

{gate_table()}

The largest removal is the E2-specific requirement that the near-band depth 5 s earlier be positive and defined (35% of 2020-22 points, 46% of 2023 points): a 5 s relative change is undefined when there is nothing near the mid to fall. Results below describe only the points where the book had near-band depth 5 s earlier and a valid quote state.

## 3. Definitions (exact; full text in `e2_PLAN.md`)
- **Timing.** Book state as of u (messages with `ts_recv <= u`). Decision time t = u + 0.5 s (signal lag). Outcome reference tau0 = u + 1 s (the resting-order Q3 convention: t plus 0.5 s order latency). Outcome window [tau0, tau0 + h]. Consolidated mid and spread: last valid quote (0 < bid <= ask) as of each whole second.
- **sigma-minute** = sigma_bp(u) x sqrt(60); sigma_bp = std of 1 s log mid changes over the 300 s ending at the second of u (the resting-order estimator and lag).
- **Near-band depth D(u)** = Nasdaq resting USD within 1 sigma-minute of the consolidated mid, own side, both sides summed (the replay's `bid_b0_usd + bid_b1_usd + ask_b0_usd + ask_b1_usd`; through-the-mid orders count). D(u - 5 s) uses its own mid and sigma.
- **5 s relative change** A(u) = D(u) / D(u - 5 s) - 1. **Alarm** = A(u) <= -{R['X']}% (frozen X = {R['X']}).
- **O_minexc(h)** = 10^4 ln(min over [tau0, tau0 + h] of mid / mid(tau0)) bp (<= 0; lowest = worst). **O_rvratio(h)** = RMS of the h one-second log mid changes after tau0 divided by rv60(u) (defined only if rv60 > 0; highest = worst).
  rv60(u) = RMS of the 60 one-second log mid changes ending at the second of u. **O_spreadw(h)** = spread(tau0 + h) / spread(tau0) (highest = worst).
- **Worst decile**: the 10% cut of the outcome over valid 2020-22 lattice points pooled, applied unchanged to 2023 and to first-seen: O_minexc10 <= {cuts['minexc10']:.1f} bp; O_minexc60 <= {cuts['minexc60']:.1f} bp; O_rvratio10 >= {cuts['rvratio10']:.3f}; O_rvratio60 >= {cuts['rvratio60']:.3f}; O_spreadw10 >= {cuts['spreadw10']:.3f}; O_spreadw60 >= {cuts['spreadw60']:.3f}.
  The base rate in each slice is printed in the main table (10.0% on 2020-22 by construction; other slices differ because the 2020-22 cut is applied unchanged: 2023 9.8% to 13.1%, first-seen 6.0% to 10.6%).
- **Same-alarm-rate trailing-volatility-only alarm**: the top fraction of rv60(u) among valid points of the slice being scored, the fraction equal to the book alarm's own rate in that slice (ties by sigma_bp); so the two alarms fire at the same rate on every slice. (Sensitivities in section 6.)
- **AUC of a binary alarm** = 0.5 x (1 + TPR - FPR). **AUC lift** = AUC(book alarm) - AUC(volatility alarm). Intervals: ticker-clustered bootstrap (4,000 resamples, seed 20261216); two-sided p = share of resamples on the other side of zero.
- **Time-shifted placebo**: each name-day's alarm vector circularly shifted by a random whole number of minutes (1-389, seeded) and scored against the unshifted outcomes; **blindness**: each event-day scored with another event-day's alarm at the same clock time (seeded derangement). 50 repetitions each.

## 4. The frozen detector (E2_FROZEN.md, written {FZ['frozen_at']} before any outcome)
X = **{FZ['X']}%**, the whole-percent value giving the alarm rate closest to 5% on valid 2020-22 points: **{FZ['alarm_rate_2020_22']:.3%}** of {FZ['n_valid']:,} valid points = {int(round(FZ['alarm_rate_2020_22'] * FZ['n_valid'])):,} alarm points on {FZ['n_event_days']} event-days.
Chosen from the near-band depth columns only; no outcome was computed before the file was written, and 2023 stage-A files were built after it. No other detector variant was tried.
Per-event-day alarm rate (10/25/50/75/90th percentile): {', '.join(f'{q:.2%}' for q in FZ['per_event_alarm_rate_quantiles'])}: the alarm is concentrated in some event-days (chart `e2_c06`). Applied unchanged to 2023 the pooled rate is {100 * 8054 / 139449:.2f}% (first-seen: 4.16% and 4.53%).

## 5. Findings per test
All intervals are 95% ticker-clustered bootstrap intervals; n counts lattice points (serially dependent: the last column gives n_eff of the alarm group from the ratio of the iid-binomial to the ticker-cluster variance of P(tail | alarm)). Cost floor for reference: **71 bp / 2.5 cents round-trip stack; about 50 bp median quoted spread** (resting-order report 5.4, scale).

{main_table()}

Reading of the table, described not interpreted:
- **O_minexc (T1, T2).** The volatility alarm is a clear predictor of the worst decile (AUC 0.56-0.59 on every slice), the book alarm is at 0.500-0.514. Lift is -0.065 to -0.088 on every slice (intervals exclude zero, all negative). The book alarm's tail-probability difference is +0.6 pp [-0.04, +1.3] (T1, 2020-22), +1.6 pp [+0.4, +2.8] (T1, 2023) and about -0.2 pp for T2 on both slices (intervals include zero); first-seen 2023 (12 tickers) is thin (n_eff about 130-330).
- **O_rvratio (T3, T4).** Lift +0.023 [+0.019, +0.026] and +0.025 [+0.020, +0.029] on 2020-22; +0.028 [+0.023, +0.035] and +0.029 [+0.022, +0.038] on 2023; +0.017 to +0.027 on first-seen. The comparator's AUC is 0.466-0.482 (anti-predictive, because rv60 is the denominator of the outcome); the book alarm's own AUC - 0.5 is +0.0008 [-0.0005, +0.0022] (T3 2020-22), +0.0032 [+0.0005, +0.0059] (T3 2023), -0.0018 [-0.0035, -0.0002] (T4 2020-22), -0.0045 [-0.0078, -0.0013] (T4 2023): of the order of 0.001-0.005 either sign.
- **O_spreadw (T5, T6).** Lift -0.014 to -0.032 on every slice (intervals exclude zero, negative); the book alarm's own AUC is 0.493-0.497 (below chance, intervals exclude 0.5 on 2020-22 and 2023) and its tail difference is -1.2 to -2.5 pp (a thinning alarm is followed by a *lower* chance of a large spread ratio; the alarm and the spread outcome are not independent states: the spread at u already carries the thinning).
- **Serial dependence.** n_eff of the alarm group is 0.14-0.89 of n (ratios in the last column): the minute-scale persistence of alarms and the concentration in some event-days matter. Event-day clustering gives nearly the same intervals as ticker clustering (section 6). Alarm-episode thinning (follow-on alarms within 60 s dropped) keeps every sign (section 6), with a much smaller alarm set and smaller lifts in absolute size.

**BH at the pre-registered family size 14, on 2020-22 (6 raw p-values; the coordinator pools across E1/E2/E3).** The bootstrap p floor is 0.0005. Two readings, both shown:

{t_two}

Every test has a two-sided raw p of 0.0005 because every lift's interval excludes zero, in either direction, so a two-sided BH reading passes all six, including the four with a *negative* lift. The pre-registered hypothesis is a positive lift, so the directional reading is the faithful one:

{t_one}

**Failure criterion, per test, as pre-registered.**
| test | (i) 2023 lift < 0.02 | (ii) no lift on first-seen | (iii) lift vanishes vs the same-rate volatility alarm | status as literally written |
|---|---|---|---|---|
| T1 O_minexc 10 s | yes (-0.065) | yes (-0.074, -0.050) | yes (negative on every slice) | **fails** |
| T2 O_minexc 60 s | yes (-0.078) | yes (-0.088, -0.066) | yes | **fails** |
| T3 O_rvratio 10 s | no (+0.028) | no (+0.017, +0.027) | no (+0.023, +0.028) | criterion not triggered |
| T4 O_rvratio 60 s | no (+0.029) | no (+0.019, +0.027) | no (+0.025, +0.029) | criterion not triggered |
| T5 O_spreadw 10 s | yes (-0.024) | yes (-0.022, -0.032) | yes | **fails** |
| T6 O_spreadw 60 s | yes (-0.014) | yes (-0.017, -0.022) | yes | **fails** |

For T3 and T4 the criterion is "not triggered" **only as the statistic is written**. The lift there is the comparator's below-chance AUC, not discrimination by the book alarm (book AUC about 0.50); with the 300 s-sigma comparator at the same rate the 2023 lifts are +0.0129 and +0.0114 (below 0.02), and under alarm-episode thinning +0.006 and +0.003 (section 6). Whether this counts as a "replicated" finding under the family rule is a Cooper / coordinator decision; this report does not claim a risk-prediction result from it.

### What the tail difference is worth beside the cost floor (descriptive)
Mean and median of O_minexc (bp) with and without a book alarm (n = lattice points; 3 groups: book alarm / no book alarm / same-rate volatility alarm):

{mag_table()}

At the 10 s horizon the book alarm is followed by a lowest mid that is on average 1.2 bp [0.3, 2.1] lower on 2020-22 and 3.3 bp [1.5, 5.2] lower on 2023 than with no alarm (12.9 bp [4.4, 26.1] on 2023 first-seen, 12 tickers, thin); at 60 s the difference is +0.7 bp [-2.0, +3.3] and 0.0 bp [-5.5, +5.1]. Against the 71 bp stack these are 2-5% of the cost floor at 10 s (2-7% of the 50 bp median spread) and indistinguishable from zero at 60 s.
The same-rate volatility alarm is followed by a lowest mid 47-57 bp lower at 10 s and 136-160 bp lower at 60 s than the no-alarm points: the volatility comparison is the one that moves risk by an amount comparable to the cost floor, and that is mechanical (high-volatility points have larger excursions).
For a long-only holder this reads as risk exposure, not as an action: the book alarm shifts the expected adverse excursion by a few bp at 10 s, which is small beside the spread the holder already pays.

## 6. Controls and sensitivities
**Negative control A, the comparator itself:** the same-alarm-rate trailing-volatility alarm is the comparator of the lift (AUC and its interval in the table above, chart `e2_c05`). It is a working positive control for T1/T2 (AUC 0.56-0.59) and an anti-predictor for T3/T4 (0.47-0.48).

**Negative control B (time-shifted placebo) and blindness control, 50 repetitions each** (AUC of the control alarm against the event; expected 0.5; the control alarm rates are 3-4% not 5% because a shifted or borrowed alarm lands on points the gate removed):

{controls_table()}

The blindness control returns AUC 0.4997-0.5005 on every test and slice (repetition ranges include 0.5), tail differences within +/- 0.3 pp: the alarm's information, to the degree it has any, is specific to the event-day. The time-shift placebo returns AUC 0.499-0.504; its repetition ranges exclude 0.5, all above it by at most 0.004, for T4, T5 and T6: within an event-day, the outcomes (spread outcomes especially) have a slow state (some parts of the day have more spread widening and more alarms) that a minute-scale shift does not remove, so the placebo is not a clean null for those outcomes. The real alarm's AUC for T4-T6 is below chance (0.4955-0.4982), the opposite sign.

**Positive control, spread-widening alarm** (spread at u at least {FZ['spread_tau']:.3f} x the spread 5 s earlier, {FZ['spread_rate']:.2%} of points) against O_spreadw. The direction was not asserted ahead; the control is read as "discriminates" when its AUC differs from 0.5 with an interval that excludes 0.5:

{pos_table()}

It discriminates on 2020-22 and 2023 (AUC 0.492-0.495, intervals exclude 0.5) but in the *reverse* direction (a doubled spread is more often followed by a smaller ratio: mean reversion) and weakly (AUC distance 0.005-0.008 from chance). The measurement is therefore shown to detect a mechanical, same-variable effect only weakly; the strongest demonstrated power of the harness is the volatility alarm for O_minexc (AUC 0.56-0.59). First-seen 2023 (12 tickers) shows the opposite sign with intervals that include 0.5.

**Sensitivities (not among the 6 or the 14; none selects a best cell).**

{sens_table()}

- *Comparator = 300 s sigma_bp at the same rate*: lifts keep their sign; T3/T4 shrink to +0.009 to +0.013 (below the 0.02 line), T1/T2/T5/T6 stay negative.
- *Frozen 2020-22 rv60 threshold applied unchanged* (the volatility alarm's rate then differs by slice): same signs.
- *Event-day clusters*: intervals about the same width as ticker clusters.
- *Alarm episodes only*: every sign is kept; lifts shrink in absolute size (alarm set is the first alarm point of each episode and fewer points).
- *Ticker-blocked 5 folds on 2020-22* (out-of-fold X = {{63, 64, 66, 66, 65}} re-chosen from the other folds' depth columns; out-of-fold decile cuts): lifts -0.065, -0.081, +0.023, +0.025, -0.022, -0.016, the same as the pooled values.

Vol-matched descriptive (tail difference standardised over deciles of rv60, cuts from 2020-22; not one of the 14):

{vm_table()}

Holding trailing volatility fixed, the thinning alarm's tail difference is within about -2.9 to +1.8 pp on 2020-22 and 2023 pooled: negative for O_minexc 60 s (-1.4 pp [-1.9, -0.9] on 2020-22; -2.0 pp [-2.9, -1.1] on 2023) and O_spreadw at both horizons, positive for O_rvratio 10 s (+0.9 pp, +1.8 pp), and intervals include zero for T1 on 2023 and T4 on both.

## 7. What this does and does not show
- The thinning alarm, defined once as near-band Nasdaq depth down by at least {R['X']}% over 5 s and applied at the same rate as a trailing-volatility alarm, does **not** discriminate the worst decile of the lowest mid (T1/T2) better than trailing volatility: the volatility alarm is the stronger predictor on every slice, and the book alarm is at chance (AUC 0.500-0.514).
- For O_rvratio the formal lift is positive and replicates in sign and interval on every slice, but it is carried by the comparator's anti-predictive AUC; the book alarm alone is at chance for this outcome.
- For O_spreadw the lift is negative and the book alarm is slightly below chance (the alarm carries the spread's own thinning state).
- It does **not** show that a thinning book is unimportant for risk in general: it is one definition, one band, one 5 s window, one threshold, on one venue, over regular hours of spine momentum events, on points where near-band depth existed 5 s earlier (the valid points are 62% of 2020-22 and 50% of 2023 lattice points).
- It does **not** establish an entry or exit timing signal, a stand-aside rule, or anything about the short side (D5, D26).

## 8. Every configuration tried
- The detector: one (X = {R['X']}%, near band 1 sigma-minute, both sides, 5 s). Tried: the whole-percent grid X = 1..100 **counted for alarm rate on 2020-22 book columns only** (listed in `E2_FROZEN.md`); only X = {R['X']} was evaluated against outcomes.
- Comparators: rv60 same-rate (primary); 300 s sigma_bp same-rate and frozen-rv60-threshold (sensitivities, shown above).
- Out-of-fold X and out-of-fold cuts (5 ticker-blocked folds), event-day clusters, alarm-episode thinning: shown above.
- The positive control's threshold: one (spread ratio >= {FZ['spread_tau']:.3f}).
- No other detector, band, window, threshold, outcome or horizon was evaluated against any outcome.
- Descriptive extras (vol-matched difference, magnitude of O_minexc) are labelled and not part of the 6 or the 14.

## 9. Deviations from the pre-registration (reason, n affected)
1. **O_spreadw anchor.** Pre-registered "spread at t + h relative to the spread at t"; computed as spread(tau0 + h) / spread(tau0) with tau0 = u + 1 s so all three outcomes share one anchor (the resting-order Q3 convention). Affects all T5/T6 points (shifts both ends by 0.5 s relative to t).
2. **Replay grid.** A 5 s replay grid replaces the committed 10 s cache (needed for D(u - 5 s)); the unchanged kernel; reconciles exactly with the committed cache at lattice points.
3. **Gate adds D(u - 5 s) > 0.** Removes 240,948 of 697,320 (2020-22) and 128,037 of 280,800 (2023) lattice points (overlapping counts; section 2); required for the 5 s relative change to exist.
4. **"Trailing 1-minute realised volatility"** = RMS of the 60 one-second log mid changes ending at the second of u (not the resting-order 300 s std). Needs all 60 changes finite; 173 points in 2020-22 lack it. The 300 s estimator is a sensitivity.
5. **"Same alarm rate"** is matched within each slice (including first-seen), using the book alarm's rate there; the frozen-threshold version is a sensitivity.
6. **First-seen slices** use the frozen X and the 2020-22 cuts (first-seen 2023 = 12 tickers: sign check only).
7. **Pre-registered detector clause "or cancel rate far above its own baseline"** was not built: the declared detector (one definition, frozen) is the near-band depth clause; a cancel-rate detector would be a second definition (a new family).
8. **Positive-control direction** was not fixed ahead; read as "discriminates" (reported in section 6), reverse sign found.
9. **Failed event-day:** SNDL 2021-11-12 (Arrow merge error in the Terminal DayStore), excluded in the resting-order study too.
10. **Two-sided versus directional BH**: both are reported (section 5); the plan used the two-sided bootstrap p and the directional reading was added after the results showed lifts of both signs (one-sided p is the pre-registered hypothesis direction).

## 10. Limitations
Nasdaq only; 10 s lattice and one 5 s window; one definition; risk not timing. Serial dependence is strong (n_eff 14-89% of n for the alarm group) and alarms concentrate in some event-days (per-event rate 1.7% at the 10th percentile to 10.7% at the 90th). The first-seen 2023 slice is 12 tickers. Decile cuts come from 2020-22 so 2023 and first-seen base rates differ from 10% (6.0%-13.1%). 2024 is spent and unread; 2025 sealed. O_rvratio has trailing volatility in its denominator, which makes the volatility comparator an anti-predictor by construction and inflates the lift; this is a property of the pre-registered outcome and comparator pair. The O_spreadw outcome shares state with the alarm (both read the book/quote state around u).

## 11. Options for Cooper (not verdicts)
1. Record E2 as closed for T1, T2, T5, T6 (fails all three criteria) and treat T3/T4 as "criterion not triggered, driven by the comparator" in the pooled BH.
2. Re-state T3/T4 against a comparator that is not mechanically linked to the outcome (new family, separately logged): for instance the lift against chance, or O_rvratio with a denominator not equal to the alarm comparator's score.
3. Allow a second, separately registered detector family (cancel-rate burst, the clause that was not built), which would have to be declared before any outcome.
4. Leave the Nasdaq-book risk line here and use the E1 / E3 results for the cost-side questions.

## 12. Reproduction
```
PYTHONPATH=E:/Trading Research E:/Trading Research/.venv/Scripts/python.exe research/databento_mbo/book_cost_risk/e2_build.py develop 2   # stage A 2020-22: 298 built, 1 failed; 596 s on 2 workers
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_freeze.py                      # writes E2_FROZEN.md + e2_artifacts/e2_frozen.json (about 1-2 min); refuses if stage A incomplete
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_build.py check 2                # stage A 2023: 120 built; 163 s; run AFTER the freeze
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_analyze.py table develop        # decision-time tables with outcomes (outcomes refuse to compute before e2_frozen.json exists)
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_analyze.py table check
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_analyze.py run                  # tests, controls, sensitivities: about 25 s -> e2_artifacts/e2_results.json
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_charts.py                       # 23 charts, about 3 s
PYTHONPATH=... python research/databento_mbo/book_cost_risk/e2_report.py                       # this report
```
Per-event caches are resumable (`e2_artifacts/e2_book/<TICKER>_<DATE>.v1.npz`). Every number in the tables comes from `e2_artifacts/e2_results.json` via `e2_analyze.py` (code path for each metric: `boot_stats`, `cell_counts`, `book_alarm`, `vol_alarm`, `episode_follow`).

## 13. Charts (`results/databento_mbo/book_cost_risk/e2_charts/`, Plotly standalone, one chart per file; n in legends / hover)
- `e2_c01_<outcome>_h<h>_<slice>.html` (12): outcome distributions with and without an alarm (log bins, no smoothing; n and exact-zero shares in the legend).
- `e2_c02_auc_lift.html`: the 6 lifts by slice beside the 0.02 line. `e2_c03_tail_difference.html`. `e2_c04_book_alarm_auc_vs_chance.html`. `e2_c05_auc_book_vs_vol_2023.html`.
- `e2_c06_alarm_rate_by_event_day.html`, `e2_c07_alarm_rate_by_time_of_day.html`: alarm-rate calibration.
- `e2_c08_controls_2020-22.html`, `e2_c08_controls_2023.html`: placebo and blindness control repetitions beside the real alarm. `e2_c09_positive_control_spread_alarm.html`.
- `e2_c10_minexc_mean_difference_vs_cost_floor.html` (beside -71 bp and -50 bp lines), `e2_c11_minexc_p10_by_group.html`.
"""
    out = ROOT / "results/databento_mbo/book_cost_risk/REPORT_E2.md"
    out.write_text(md, encoding="utf-8")
    shutil.copyfile(out, ROOT / "results/reports/databento_mbo_book_cost_risk_E2_report.md")
    print("wrote", out)


if __name__ == "__main__":
    main()
