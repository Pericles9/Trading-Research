# Volatile-moment long scalp: a model for 1-2 minute take-profit entries (plan, written 2026-12-15, before any result)

**Ask (Cooper, 2026-12-15):** a quant-grade model that picks long entries in the volatile moments of these events, held 1-2 minutes, taking a quick profit of a few percent.
**Prior record:** `../hf_bracket_bound/RESULTS.md` (hf_cross60, a 60 s crossing-return regressor, negative even as a ceiling with a take-profit). This plan differs in its
target: the model learns the take-profit trade itself, not the 60 s return.

## What is built (Terminal, branch `agent/vol-scalp-model`)
- Label `fwd_take_bp` (`Terminal/replay_terminal/models/_dataset.py`): buy at the ask 500 ms after the decision (the engine's order latency); +take if the BID reaches
  ask x (1 + take) within h, else bid at the horizon over the entry ask. Spread included, fees not. Tested against a plain loop over raw quotes.
- Model option `predict_through` (`models/base.py`, `models/_fit.py`): folds after the dataset's end, trained on it, no test rows, so 2023-24 are predicted without their labels being read.

## Data and slices
- Dataset `scalp_take_2022`: the same events as `hf_micro_2022` (filter 2020-01-01..2022-12-31, sample 1000, seed 11), RTH, step 5 s, lag 500 ms; the 38 hf_micro features plus
  5 volatility/position-in-range features. Labels: fwd_take_bp at h = 60 / 120 s, take = 100 / 200 / 300 bp; fwd_cross_bp 60 / 120; fwd_max / fwd_min 120.
- **Development:** 2020-2022 only. Year folds: 2021 and 2022 are each predicted by a fit on earlier years of other tickers. Model and threshold choices use these OOS predictions only.
- **Held-out reads, each once, with one frozen configuration:** 2023 (first read; full-tier batch of 2023 events), then 2024 only if 2023 passes.
  Both years have been read before by unrelated frozen rules (wave 1, flush reversal); neither has been read by this line or by hf_cross60.

## Model (fixed before any label is read)
`agent_scalp_take` (`Terminal/replay_terminal/models/agent_scalp_take.py`): target **fwd_take_bp_120_t200** (2-minute time stop, +2% take, the middle of the ask). Gradient-boosted trees
(HistGradientBoostingRegressor, depth-limited, min 500 rows a leaf), trained on gated rows only (rth_gap >= 30%, 09:36-15:45, price >= $1), every 3rd row, target winsorised
at 1/99%. Year folds, 5-day embargo, ticker-blocked by the harness, predict_through 2024-12-31. The other five take labels are read only as a sensitivity on the 2021-22 OOS
rows, never to pick the target. Retail fee per share for this trade: $0.0035 x 2 commission + $0.003 taker on entry + $0.003 taker on a time-stop exit (none on a take fill) + TAF/SEC.

## Strategy (to be frozen before the 2023 read)
Enter long at the ask when the model's predicted take-trade return, minus the retail fee for that price, exceeds a threshold chosen on the 2021-22 OOS rows; exit by a resting
take-profit (judged `limit_fill: through`, `queue` beside it), a time stop at h, and the session flat. Retail fees. Long only. 500 ms signal lag, 500 ms order latency.

## Criteria
- **Dev gate (2021-22 OOS, before any engine run):** the top prediction bucket's mean label minus fees must be > 0 with a ticker-clustered 95% interval above 0 in each of 2021 and 2022
  separately. If not, stop and report: no strategy is run.
- **2023 read passes** if mean net bp > 0 and the ticker-clustered interval excludes 0, on at least 30 tickers. Anything else is a failure, reported as it is.
- Every number with n (trades, events, tickers); first-seen slice beside the pooled one. A pass reopens nothing (D24/D25): it is reported to Cooper.

---
# Plan v2 (2026-12-15, written after v1 failed its gate; before any v2 label is read)
v1 (`RESULTS.md`) ranked entries but its top picks were negative even before fees, in every price, spread, volatility and time slice of its top 5% (`explore` breakdown in
RESULTS.md v2 section). v2 changes three things at once and is the second attempt on the same development years (read its gate with that in mind):
1. **Target net of fees:** `fwd_take_bp_120_t200_retail` (the label minus the engine's retail per-share fees), so the model stops preferring cheap names.
2. **More events:** 3,000 events of 2020-2022 (filter sample 3000, seed 12), step 15 s (fewer, less overlapping rows per event), RTH, lag 500 ms.
3. **Cross-name information:** the 43 v1 features plus 7 market-panel features (`agent_attention.share/mult/rank/n`, `agent_attention_flow.gain/gain_rank/tpm_accel`).
   Panel features are conditional on the archive's selection (A13).
Model `agent_scalp_net`: same learner, gating and folds as v1, predict_through 2024-12-31. **Gate and held-out reads: unchanged from v1.**

---
# Plan v3 (written after v2's gate, before any v3 label is read)
v2's fold with two training years beat the fold with one (rank correlation 0.47 vs 0.31), so v3 changes only the amount of training data. It is the third attempt on these years.
- Dataset `scalp_all_2022`: **every** in-scope event of 2020-2022 (no sample), same 50 features and labels as v2, RTH, lag 500 ms, step 36 s (the smallest the 5M-row cap allows for 7,604 events).
- Model `agent_scalp_all`: v2's learner on **all** gated rows (not every 3rd), **half-year folds** (each half predicted by a fit on everything before it, ticker-blocked), predict_through 2024-12-31.
- Gate: v1's, read on the 2021 and 2022 halves pooled per year. Held-out reads unchanged.

---
# Engine check of v3 (written before the run)
Strategy `agent_scalp_model` (commit with this file), pred_min 25, +2% resting take (`limit_fill: through`, `queue` beside it), 120 s time stop, retail fees, step 5 s.
Full-tier batch on every in-scope event 2020-07-01..2022-12-31 (development years; each event predicted by the half-year fold trained before it). Not a held-out read.
Reads as **supportive** if mean net bp > 0 with the ticker-clustered interval above 0; anything else says the label's edge does not survive the engine's fills.
The dev-sample run it requires (c4ac7fa38862) also traded 2023-24 dev events; only its 2020-22 split was printed (3 trades).

---
# Plan v4: add the Nasdaq order book (MBO) (written before any v4 label is read)
Data: Databento XNAS.ITCH MBO for the sampled events (`config/databento_mbo.json`; 778 bought event days in 2020-2022, 625 in 2023-2024). NASDAQ ONLY.
Terminal: `feed.mbo` (`Terminal/replay_terminal/indicators/_mbo.py`: the book replayed per order in receive order, one row per second with messages, stamped at the
second's end, cut like trades and quotes; best bid / ask agree with `mbo_store.py`'s independent rebuild on every checked second) and indicator `agent_mbo`
(14 unsigned outputs: band and queue imbalances, wall change, cancel / add intensity, order size, message rate, Nasdaq vs consolidated mid).
- Dataset `scalp_mbo_2022`: the 778 MBO events of 2020-2022 (explicit list), step 15 s, v3's 50 features + the 14 MBO outputs, v3's labels.
- Two models, same learner as v3 (all gated rows, half-year folds, predict_through 2024-12-31), same target: **`agent_scalp_mbo0`** (v3's 50 features only)
  and **`agent_scalp_mbo`** (all 64). The difference between them on the same events is what the book adds.
- Read (2021-2022 halves): out-of-sample rank correlation of each, and v1's gate for each. MBO "helps" only if it lifts both the correlation and the top bucket's net
  in both years. Held-out: the 2023 MBO events, once, for a configuration frozen after this read.
- The MBO sample was drawn by strata that use the whole event day (activity tercile, momentum bucket): which events are in it is hindsight; what is computed
  inside each event is not.
