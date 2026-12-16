# Volatile-moment long scalp (2026-12-15): what was asked, what was built, what it showed, what is open

**The ask (Cooper, 2026-12-15).** A long-only strategy on these events taking 1-2 minute trades in the volatile moments, aiming for a quick profit of a few percent:
scalping, not trend following or market making, and "a quant-grade model".
**Clarification at the end of the session:** "model" meant a **financial forecasting model**, not a machine-learning model. Everything below is ML (gradient-boosted
trees) and should be read as such; a forecasting-model approach to the same trade has not been started.

**Bottom line.** No strategy here has passed its own pre-registered test. The best lead is v3 (trees on every 2020-22 event): its highest-confidence entries net
+23 bp (2021, interval +4..+43) and +38 bp (2022, interval -3..+77) after spread and retail fees, on the label, not yet in the engine. The engine check of it was
stopped part-way (memory) and has not been read. 2023-2024 are unread by this line, apart from the 25-odd dev-sample events in one required dev run whose
2023-24 rows were not printed.

## Files
| File | What |
|---|---|
| `PLAN.md` | Every plan, each written and committed before its labels were read: v1, v2, v3, the engine-check criterion, v4 |
| `RESULTS.md` | Every result, in order, with n, intervals and the gate verdict |
| `volbound.py`, `volbound2.py` | First check (before any model was built): the take-profit trade by volatility ventile on `hf_micro_2022`, and with `hf_cross60` on top |
| `devgate.py` ... `devgate4.py` | The dev-gate reads of v1 ... v4 (out-of-sample 2021 / 2022 predictions, ticker-clustered intervals) |
| `explore1.py` | v1's top 5% split by price, spread, volatility and time of day (why v2 changed what it changed) |
| `mbo_events_2020_2022.txt` | The frozen list of 1,328 MBO event days v4 used |

## Sequence and results (net = after spread and retail fees; interval = 95% bootstrap over tickers)
| Step | What changed | Out-of-sample rank corr. (2021 / 2022) | Best bucket, 2021 | Best bucket, 2022 | Verdict |
|---|---|---|---|---|---|
| Bound | Take-profit +2..+5% on the existing `hf_cross60` model, by volatility | — | top 1%, volatile: -70 bp | — | Negative; take level moves win rate, not mean |
| v1 | Model learns the take trade itself (`fwd_take_bp_120_t200`), 1,000 events | 0.19 / 0.28 | top 0.2%: -52 [-104, +7] | top 0.2%: -40 [-74, -10] | Gate fails |
| v2 | Net-of-fees target, 3,000 events, cross-name panel features | 0.31 / 0.47 | top 0.2%: -4 [-28, +16] | top 0.2%: -7 [-57, +29] | Gate fails |
| v3 | Every 2020-22 event (7,604), half-year folds, all rows | 0.33-0.35 / 0.47-0.50 | pred > 25: **+23 [+4, +43]** (1,055 rows, 216 tk) | pred > 25: **+38 [-3, +77]** (199 rows, 79 tk) | Gate missed narrowly |
| v4 | + 14 Nasdaq order-book (MBO) features, on the 1,328 MBO events, against the same model without them | 0.27 vs 0.31 / 0.34 vs 0.38 | no bucket improves | no bucket improves | Book features add nothing measurable |

Caveats on v3: it is the third attempt on the same development years, and "predicted > 25" is one of seven buckets read. Its edge comes from rows where the
+2% take is hit about half the time (53-64%); whether resting take-profit fills survive the engine's conservative `through` fill model is exactly what the
stopped engine check was for.

## What was added to the Terminal (branch `agent/vol-scalp-model`, pushed)
| Addition | Where | Checked by |
|---|---|---|
| Label `fwd_take_bp`: buy at the ask at decision + 500 ms; +take if the bid reaches it within h, else bid at h; optional `fees` (engine retail schedules) | `Terminal/replay_terminal/models/_dataset.py` | `tests/test_agent_build.py` (plain loop over raw quotes, with and without fees) |
| Model option `predict_through`: folds after the dataset's last date, trained on it, with no test rows (a held-out year is predicted without its labels being read) | `models/base.py`, `models/_fit.py` | `tests/test_agent_build.py` |
| CLI waits for `build_dataset` / `fit_model` tasks | `agent/__main__.py` | used throughout |
| `feed.mbo`: Databento XNAS.ITCH MBO replayed per order into one row per second with messages, stamped at the second's end, cut at the clock and lag like trades and quotes; cache `cache/mbo/feed/` | `indicators/_mbo.py`, `indicators/_feed.py`, `indicators/_selftest.py` (synthetic MBO), `server.py` (one hunk) | `tests/test_mbo_feed.py`: best bid / ask equal `mbo_store.py`'s independent rebuild at every checked second; cut test |
| Indicator `agent_mbo` (14 unsigned book features) | `indicators/agent_mbo.py` | Terminal self-test + real-event check (HYMC 2022-03-28) |
| Models `agent_scalp_take` (v1), `agent_scalp_net` (v2), `agent_scalp_all` (v3), `agent_scalp_mbo0` / `agent_scalp_mbo` (v4) | `models/` | Walk-forward, ticker-blocked folds; rowwise and determinism checks |
| Strategy `agent_scalp_model` (v3 prediction > 25, +2% resting take, 120 s time stop, retail fees, `through` fills) | `strategies/agent_scalp_model.py` | Terminal self-test (replay equivalence) |

Datasets (in `Terminal/replay_terminal/user/datasets/`, git-ignored): `scalp_take_2022` (956513b63a5d), `scalp_net_2022` (70076f542ded), `scalp_all_2022` (746a24eb7c3d),
`scalp_mbo_2022` (60f8569a7392). Runs: dev run `c4ac7fa38862` (10 trades; required before full tier); the full-tier engine check has no finished run.

## Open items (nothing below has been started)
1. **The v3 engine check**: full-tier batch, every event 2020-07-01..2022-12-31, criterion in `PLAN.md`. Stopped by Claude Code for low system memory at 2,310 of
   5,401 events (1,380 trades); not read. Re-running the same call resumes from the finished events; fewer workers (3) would ease memory.
2. **2023 held-out read** of whatever configuration is frozen after (1). Untouched.
3. **Signed fill flow** from MBO (the exchange reports which side each fill hit, so it is not inferred) was held back because of the standing rule against buy/sell
   flow features. Cooper's decision.
4. **The MBO purchase was still running** when v4's list was frozen (1,328 days for 2020-22; the manifest kept growing).
5. **A forecasting-model approach** (Cooper's actual meaning of "model") to the same 1-2 minute take-profit trade.

## Housekeeping notes
- Another session is building MBO into the chart (`mbo_store.py`, `static/app/mbolistpanel.js`, edits in `server.py` and the UI) in the same working tree, uncommitted.
  Only this work's hunk of `server.py` was committed; the rest is that session's.
- The running MCP server process predates these changes: until it restarts it does not know `fwd_take_bp`, `predict_through` or `feed.mbo` (the CLI was used instead).
- 2025 was never read: the MBO provider and every event set stop at 2024 (D40).

## Commits (oldest first)
`322023b` plan + label + predict_through · `1209df1` v1 · `30f2591` plan v2 + fee label · `274cfbf` v2 model · `861ee6a` v2 · `13b95da` plan v3 · `dc9eff2` v3 model ·
`13e6b1c` v3 · `b44abc3` strategy · `271dac4` engine-check criterion · `4a3d8aa` MBO feed + plan v4 · `dad9285` MBO fix · `7e7ca74` v4 models · `face68d` v4 · this README.
