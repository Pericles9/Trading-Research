# Perfect-volatility bound for long-only passive liquidity: pre-registration

Written 2026-12-09, before any future-volatility quantity was computed on any event. Authority: Cooper ("go for it", answering the proposal to
bound what any volatility forecast, including one of how long volatility stays high, could be worth to the long-only passive strategy).
Constraints unchanged from `PREREG.md`: long only, the +30% gate, no trade signing, 2025 sealed. Read only 2020-2021 events of
`behaviors_dev_2022` (the PREREG train split); 2022 is not read; 2023-2024 stay unread.

## Question
`PREREG.md`'s study used realised PAST volatility to place the bid (z05/z1/z2) and failed: 0 of 252 configs positive on 2020-2021 under TT + F1.
Could BETTER volatility information have rescued it? A forecast cannot beat perfect knowledge, so give the strategy the ACTUAL future volatility
(look-ahead on the size of moves, never on their sign) and ask whether the best policy it allows is profitable. If even that ceiling is not
profitable, no volatility model (level or duration) can make this strategy pay, and the line closes without building one.

## Future-volatility quantities (look-ahead by construction, used ONLY by the oracle policies)
On the simulator's 1 s mid grid (`pl_sim.Mkt`): `fsig_W(t)` = std of 1 s log-mid changes over (t, t + W] x sqrt(60) (the same 1-minute units as
the past `sigma`), W in {60, 300, 900} s, NaN with fewer than 40% valid seconds. `fsig` at the posting uses t = the time the order goes live.
Persistence ratio `vr = fsig_300 / sigma` (> 1: volatility will rise or stay high; < 1: it is about to fall). That ratio is the
"how long volatility stays high" quantity.

## Policies (everything else exactly as `PREREG.md` with Amendment 1: TT fills = exchange through-prints, quantity = through-volume)
- Entries: the 7 original ones, plus 10 oracle-scaled bids `v{k}_{W}`: P = min(B, floor_tick(B (1 - k fsig_W))), k in {0.25, 0.5, 1, 2, 3}, W in {60, 300}.
- Lifetimes 15 / 60 / 300 s.
- Exits: the 12 original ones, plus 3 oracle take-profits `xp_v{kx}_300_0`: a sell limit at P (1 + kx fsig_300(t_f)), at least P + 1 tick,
  kx in {0.5, 1, 2}, time stop 300 s, no price stop (same passive/taker blending as the other XP exits).
- Gates: none; oracle level `fq1..fq5` (quintile of fsig_300); oracle persistence `rq1..rq5` (quintile of vr); and the non-oracle
  comparator `pq1..pq5` (quintile of past sigma). Quintile cut points on all 2020-2021 postings with the quantity defined.
- Fill models TT (primary) and QJ (optimistic). Fees F1 (primary) and F0.
A policy is ORACLE if it uses any v-entry, v-exit, fq or rq gate; the rest are the non-oracle comparator. 17 x 3 x 15 x 16 = 12,240 policies.

## Decision rule
- **Kill:** no ORACLE policy with fills in >= 30 events and >= 300 fills has a TT + F1 event-weighted mean net bp per fill > 0. Conclusion:
  perfect knowledge of future volatility cannot make long-only passive provision pay under conservative fills; volatility-duration forecasting has
  no payoff on this route. Taking the max over 12,240 policies biases the ceiling UP, which only strengthens a kill.
- **Survives the ceiling:** some ORACLE policy has that mean > 0 AND median of event means > 0. Then, and only then, stage 2:
  (a) direction-leak diagnostic: the mean future 300 s mid return of the policy's postings against all postings (a volatility gate that works by
  selecting states without collapses is a crash forecast, not a volatility forecast); (b) the forecast quality needed: re-run the best surviving
  policy with sigma_hat = exp(w log fsig + (1 - w) log sigma), w in {0.25, 0.5, 0.75}, and report the w at which it stops being positive.
- QJ, F0 and the comparator are reported beside it and never rescue a kill.

## Controls
- Negative: a random gate keeping 20% of postings (seeded) must match the ungated result within noise. Its policies (another 765) are counted
  in neither the ORACLE nor the comparator family; the best of them shows how far a max over subsets climbs by chance alone.
- Positive (exists): the direction ORACLE of `REPORT.md` section 6, +151.6 bp.
- Check: `fsig` is verified against a brute-force recomputation from raw quotes on random rows before the 2020-2021 run.

## Method, in order
1. Debug `vol_bound.py` on a few events of the dev sample v3 run (`behaviors_dev50`); nothing chosen there. Brute-force check of fsig.
2. Commit this file and the code. 3. Run 2020-2021 events of `behaviors_dev_2022`. 4. `vol_bound_an.py`: every policy, the decision rule,
controls. 5. Report every number, best or not, in `REPORT.md` (new section) and to Cooper.

## Amendment 1, 2026-12-09: stage 2, written after the stage-1 read and before any stage-2 number
**Stage-1 result (TT + F1, 2020-2021):** the ceiling is NOT killed. 44 of 9,654 eligible ORACLE policies have a positive mean, 32 also a positive
median; best `v3_300 / L 60 s / xt900 / rq5`, +64.4 bp per fill, median +51.0, 90% CI [+32.7, +100.0], 420 fills, 157 events; 2020 +60.7,
2020 without Feb-Apr +64.3, 2021 +67.0. The comparator (no look-ahead) has 0 of 1,476 positive (best -27.1); the random 20% gate's best is
-43.7 against -44.0 ungated, so picking the max over subsets adds almost nothing by chance. Stage 2 therefore runs.

**Flaw in stage 2(b) as written, fixed here.** The registered degradation sigma_hat = exp(w log fsig + (1 - w) log sigma) is a monotone transform of
vr = fsig / sigma for every w, so quintiles of sigma_hat / sigma equal quintiles of vr and the `rq5` gate keeps PERFECT information at any w.
Run as written, it tests only how accurate the bid DEPTH must be. It is run as written (w in {0.25, 0.5, 0.75}, gate on the oracle vr, labelled
"depth only"), and beside it a noisy oracle that degrades BOTH depth and gate:
- log sigma_hat = log max(fsig_300, 1e-5) + e, e ~ N(0, s^2) independent per posting, s set so corr(log sigma_hat, log fsig_300) = rho on all
  2020-2021 postings (sd of log fsig_300 = 0.933): rho in {0.95, 0.9, 0.8, 0.718}, three seeds each (seeds 101, 102, 103).
- Gate: the top quintile of sigma_hat / sigma (cut point recomputed per variant on all postings). Bid: P = min(B, floor_tick(B (1 - 3 sigma_hat))).
  Lifetime 60 s, exit xt900, TT + F1, exactly the stage-1 best policy otherwise. A w = 1 run must reproduce +64.4.
- 0.718 is the correlation of log PAST sigma with log fsig_300 on these postings, i.e. what persistence alone already achieves for the level.
  For the gate the relevant accuracy is the implied correlation with log vr (sd 0.683), reported beside rho.
- Reading: the smallest rho at which the mean (average over the three seeds) is still > 0 is the forecast accuracy a real model would need.
  Selection on one best policy out of 9,654 inflates every stage-2 number upward, so these accuracies are lower bounds on what is needed.
- (a) direction-leak, already computed in stage 1: the rq5 postings' future 300 s mid return is +3.5 bp against -8.6 bp for all postings (the gate
  selects slightly better drift, about 12 bp of the 64); the FILLED postings' future 300 s return is -268.5 bp, i.e. the fills are deep flushes
  bought near their low. Because fsig_300 includes the rebound after a flush, scaling the bid by it places the bid near the flush's depth: that
  is path information carried by "volatility", and the noisy oracle is what measures whether a forecast can carry it.
