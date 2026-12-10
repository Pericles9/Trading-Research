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
