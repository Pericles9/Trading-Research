# Passive long-only liquidity provision: pre-registration

Written 2026-12-08, before any fill was simulated on any event. Authority: Cooper ("try this approach, give it a real shot at working,
don't cut corners, don't do anything naively"). Constraints: long only (D5), no trade signing / CVD / OFI, 2025 sealed (D40), the
existing +30% gate (no entry before the regular-hours high has reached +30% over prior close).

## Question
Every prior strategy here crossed the spread twice and lost about the spread (gross edge about +/-20 bp after the gate). Does RESTING a buy limit
order instead of crossing, and exiting passively or by crossing, earn a positive net result once adverse selection (passive bids fill when the
price is falling) and explicit per-share fees are charged under a conservative fill model?

## Splits (unchanged from legs_fulltier_prereg.md)
- Development: the 1,500 events of `behaviors_dev_2022` (2020-2022, seed 7). Choose on 2020-2021; check on 2022 events whose tickers are absent from 2020-2021.
- Selection: 2023 events with tickers absent from development. Final: 2024 events with tickers absent from development and selection, read once.
- The dev sample v3 (50 events) runs first, to debug and review the simulator; nothing is chosen on it.

## Gate (every posting decision; identical to every earlier study)
rth_gap >= 30, panel_rel >= 0.1, own $/min >= 50k, spread_tw60 <= 100 bp, ask depth >= $5k, 09:35 <= t <= 15:30, no halt known at the decision.
Primary universe: price >= $1.00 at the decision (penny tick). Sub-$1 rows (tick $0.0001, fees huge in bp) are a separately reported stratum.

## Clock
Decision grid 15 s. Everything the decision uses is as of g - 500 ms. An order (new, cancel, replace) reaches the market 500 ms after it is decided.
We learn of a fill when it happens, and the exit order reaches the market 500 ms later. Latency sensitivity: 100 ms and 2,000 ms on the chosen config.

## Prints and quotes
- Valid quote: bid > 0, ask > 0, ask >= bid (locked allowed, crossed not). Prevailing quote = last valid quote at or before the time.
- Qualifying print (the only prints that can fill us): timely (halts.timely_trades: not a late report, not codes 32/38, not Form T inside RTH),
  conditions a subset of {14 ISO, 37 odd lot, 41 trade-through-exempt only together with 14}, size > 0, SIP time after our order is live and,
  when the participant timestamp is carried, participant time after our order is live (an off-exchange print reported late cannot fill an order
  that did not exist when it executed). Prints inside a detected halt never qualify; auction prints (codes 16-19, 8, 15) never qualify.

## Entry order (buy limit, $5,000 notional, round lots of 100, at least 100 shares)
Price P from the bid B and ask A known at g - 500 ms; tick = $0.01:
- `imp`: B + 1 tick if A - B >= 2 ticks, else B (join). `j0`: B. `j1`: B - 1 tick. `j2`: B - 2 ticks.
- `z05`, `z1`, `z2`: B x (1 - z sigma), floored to the tick, never above B; sigma = realised std of 1 s log mid changes over the past 300 s x sqrt(60) (a 1-minute move).
Lifetime L in {15, 60, 300} s, then cancelled (the cancel takes effect 500 ms after it is decided). A resting entry order is cancelled at the
start of a halt (no auction fills). One order or position per event at a time in the strategy run.

## Fill models
- **TT (primary, conservative):** the order fills in full at P at the first qualifying print priced at or below P - 1/2 tick. Reg NMS: a regular print
  below a displayed protected bid cannot happen while that bid stands, so a print through P means P was taken. It is pessimistic on WHICH fills we get:
  only the ones where the price went through us (the worst paths), never the ones where we were filled at P and the price held.
- **QJ (optimistic sensitivity):** TT, plus a fill when qualifying volume printed exactly at P, counted from the first moment P is the national best bid
  while the order is live, exceeds the displayed bid size at that moment plus 100 shares (queue ahead assumed never to cancel; prints on any venue
  assumed to reach our queue, which is the optimistic part).
- **TTv (quantity sensitivity):** TT, but the filled quantity is capped at the qualifying volume printed at or below P - 1/2 tick during the order's life.
- Positive control, **ORACLE**: TT fills, but a posting is kept only when the bid 300 s after the fill is above P (look-ahead by construction). The pipeline must show a large profit here.
- Naive control, **TOUCH**: fill when the prevailing bid first reaches P or any print at P occurs (what a naive bar or quote backtest assumes). Reported to show how much a naive fill rule flatters.

## Exits (after a fill at P, time t_f)
- `XT(H)`, H in {10, 60, 300, 900} s: sell at the prevailing bid at t_f + H + 500 ms (taker).
- `XP(m, T, stop)`: a sell limit at P + m posted at t_f + 500 ms, m in {1 tick, the entry spread s0 = A - B at the decision (>= 1 tick)}; it fills at P + m at the first
  qualifying print at or above P + m + 1/2 tick (QJ: plus the queue rule at the ask). If P + m <= the bid when posted it sells at the bid at once (taker).
  Time stop T in {60, 300} s: cancel and sell at the bid at t_f + T + 500 ms. Stop in {none, max(3 s0, 100 bp) below P on the bid}: cancel and sell at the
  bid 500 ms after the bid first touches it.
- Always: flat at 15:50 (taker). Halts are a forced hold; an exit that lands inside a halt fills at the first valid quote after the reopen.

## Fees (explicit, per share; none of these were in the engine's touch numbers)
- **F1 (primary):** commission $0.0035 per share each side; taker access fee $0.0030 per share on a taker leg; maker rebate 0 (real venues usually pay
  about $0.002, so 0 is conservative); SEC fee 27.8 per million of sell value; FINRA TAF $0.000166 per share sold.
- F0: no fees (comparable to every earlier engine number). F2: commission $0.005 per share, otherwise F1.

## Outcome units
Net per fill in bp of entry notional AND cents per share (D19). Per posting (unfilled = 0). Per event-day for the sequential strategy, with the time
the capital was committed. Event-weighted means, medians of event means, ticker-clustered bootstrap CIs (D38); n always.

## Method, in this order
1. Dev sample v3: run the simulator, inspect individual fills against the tape, fix bugs. Nothing is chosen there.
2. Commit simulator + this file. Then the full development set: every gated row is an independent posting under every entry x lifetime x exit
   (21 x 12 = 252 mechanical configs), fill models TT / QJ / TTv / ORACLE / TOUCH, fees F0 / F1 / F2.
3. Report the premise test first: markouts after TT fills (mid and bid, 1 s to 900 s) against the half-spread saved.
4. Choose ONE mechanical config on 2020-2021 under TT + F1: the highest lower bound of the ticker-clustered 90% CI of the event-weighted mean net bp per
   fill, among configs with fills in >= 30 events. Report every config.
5. Conditioning (on 2020-2021 only): quintile tables of the chosen config's per-posting net against sigma, spread in ticks, price, print rate, ret 300 s,
   vwap_dist, dd, time of day, own $/min, panel_rel; and one model, fixed now: xgboost regressor (max_depth 2, 150 trees, learning_rate 0.05,
   min_child_weight 200, subsample 0.8) of per-posting net bp (0 when unfilled), winsorised 1/99%, on the 30 dataset features plus sigma, spread in ticks
   and print rate; post only when the prediction > 0.
6. CANDIDATE only if on 2022 unseen-ticker events, under TT + F1, the event-weighted mean net per fill > 0 AND the median of event means > 0, and per-posting
   mean > 0. QJ, TTv, F0, F2 and latency are reported beside it, never used to rescue it.
7. A candidate is frozen and committed, run sequentially (one order at a time) on SELECTION 2023: pass = mean > 0, median > 0, drop-top-ticker mean > 0, and
   (if conditioned) better than the same mechanics posted unconditionally with p < 0.10 by ticker bootstrap. Only a pass goes to FINAL 2024, once.
Every config and every run reported, best or not.

## Known limits, stated now
- Our order is hypothetical: the recorded tape is the market WITHOUT us. Our bid would have absorbed some selling (TT is then pessimistic) and would have
  been one more bid in the queue (QJ ignores that). Neither our entry nor our exit moves the recorded quotes.
- Displayed size below the best bid is not in the data, so queue position for orders below the bid is only modelled once the bid reaches them (QJ).
- The fee schedule is a retail-broker approximation, not a quote from a broker.

## Amendments (each written before the data it affects was read)

**Amendment 1, 2026-12-08, from the dev-sample inspection (step 1), before any full-tier run.** Reading individual dev fills against the tape showed two
flaws in the TT rule as first written, both in the optimistic direction:
1. Off-exchange prints (exchange id 4, the FINRA TRF) priced below our bid were counted as fills, e.g. a 1-share retail print at the old bid under an
   improving order. An internaliser facing our better displayed bid matches that price itself; it is not required to route to us, so its print is not
   evidence that we were filled. Exchanges are required to route to a better protected quote. **TT now counts exchange prints only.**
2. Any single through-print filled the whole order, including a 1-share odd lot under a 2,500-share bid. **Filled quantity is now the qualifying volume
   printed through our price within the order's life, capped at our order** (the TTv sensitivity becomes the primary rule; the full-fill reading is
   dropped). The same two rules apply to the passive exit: the exit sells the through-volume at the ask, and the rest goes taker at the time or price stop.
QJ keeps its stated optimism: at-price volume on any venue, including the TRF, beyond the displayed queue. Check: an independent brute-force
re-implementation (`verify_fills.py` in this folder) matched the simulator on 250 of 250 random dev fills (entry time,
through-volume, exit volume). Dev read (26 events, nothing chosen): mid 1 s after a TT fill at the bid is about -41 bp vs a half-spread of 32 bp; the
naive TOUCH rule shows +31 bp. That gap is the adverse selection the premise test exists to measure.

**Amendment 2, 2026-12-08, after the development report (STEPS 3-6 run as registered: no candidate; every one of 252 configs negative on 2020-2021
under TT + F1, also under F0 and under QJ), written BEFORE any 2022 read of the rule below.** One POST-HOC conditioned rule, read off the 2020-2021
quintile tables of the chosen config (z2 / L 15 s / xp_s0_300_0) and nothing else: post only when the bid is >= $18.60 (price quintiles 4-5) AND the
spread is >= 5 ticks (spread quintiles 4-5). Rationale stated before the read: per-share fees are small in bp at high prices, and a wide spread in ticks
is more half-spread to earn per adverse move. The chosen config is unchanged. It is read once on the 2022 unseen-ticker events under the same
candidate rule (event-weighted mean > 0, median > 0, per-posting mean > 0, TT + F1). It is labelled post-hoc everywhere it is reported; 14 quintile
tables were looked at to find it, so a pass here is weaker evidence than a pre-registered pass and would need the selection year before anything else.
