# Ported strategies: what was ported, what was not, and why

Every strategy the research tree contains, as far as the backtest plug-in format can express it. The nine files below are in `strategies/` (category **Ported: …** in the Backtest panel) beside the three examples.
Each file's docstring says what it was ported **from**, and what it did **not** port (`SOURCE` / `NOT PORTED`); a test (`tests/test_backtest_ports.py`) fails if a port loses either.

**What a port is, and is not.** The rules are ported as written, long only (D5), then played by this engine: fills cross the spread at the touch after the order latency, halts hold the position, costs are
realised (a lower bound, D11). Nothing was fitted or tuned to make a port work, and none was required to reproduce the original's reported numbers (Cooper's call): where the original used a quantity the
terminal does not have, the port says so and leaves the quantity out rather than substituting a look-alike. A port's dev-sample numbers are NOT evidence for or against the original: the original's own
sample, split, fills and costs differ. Running a port does not reopen D24 / D25.

## Ported (9)

| strategy id | from | entry | exit | what it does not have |
|---|---|---|---|---|
| `epg_momentum` | scanner-epg-momentum, Phases S to D | EPG gate opens and the move from the prior close is at least 30 % (queued if the gap is met later in the window); a later window needs the setup filter (Phase B); not when more than 2 % below the window's own high (Phase D) | the gate closes; optional LULD lower-band proximity (off: abandoned by the research) | EXIT_D and the CVD backside filter (trade signing); the Hawkes-crossing anchor (the stored scanner crossing is used) |
| `epg_rapid` | scanner-epg-momentum, EPG-Rapid R0 / R1 | the first open gate within 300 s of when the gate could first open; one entry per event | the gate closes | `rho_fast`; the Hawkes anchor. **The lag clock is counted from crossing + warm-up** (a deliberate change, explained in the file: from the crossing alone a 300 s warm-up and a 300 s cap cannot both be met, and the first version made 0 trades) |
| `scanner_vwap` | scanner-epg-momentum live `scanner_vwap` (its authors mark it heuristic / unvalidated) | the first minute close above the VWAP after the scanner gap (+30 %) and the setup filter | any print below the VWAP (or a minute close), or a 12 % hard stop; one shot | the live order logic |
| `hawkes_gate3` | hawkes-ofi-impact Phase E runner | the EPG gate open and Gate 3 (the mid up more than 0.25 spreads in 5 s); repeatable, one position at a time | 75 bp stop, 90 s time stop, E(t) decayed below 1.2 | the OFI direction gate, the sell-ratio gate, EXIT_5 (trade signing); the Phase H dynamic stop (depends on the entry's spread); EXIT_3 (a no-op in the research itself); the online Hawkes refit |
| `alpha_momentum_v5` | `research/Alpha Config.md` (the source file `src/signals/alpha_config.py` is not in this checkout) | +30 % catalyst, branching ratio at least 0.35, trade frequency at least 2x its baseline | 10 % stop, 5 % trail, 600 s, branching ratio below 0.30 | the CVD velocity gate (signing); the blow-off, expectation-gap and reaper exits (state since entry); the anti-chase cap (not defined in the note, not guessed) |
| `bivariate_momentum` | `research/Bivariate Strategy.md` (source not in this checkout) | a joint ROC and intensity spike (3.5 sigma) opens a catalyst; price at least 98 % of the catalyst price, intensity in the top half, no backside | intensity decayed 25 % from its peak since the catalyst; 120 s | buy intensity, the CVD gate and SELL_DOM (signing); the velocity fast path; the 120 s stop is unconditional (the original applies it below 1 % profit); the catalyst timeout (60 s) is an assumption |
| `phase4_baseline` | `research/phase_4_campaign/build_campaign.py` Baseline (and the Campaign's VWAP check as an option) | the first decision at 09:45 ET (optionally the first one above the VWAP within 5 min) | 2 x ATR(14) stop measured at 09:45; flat at 10:30 | the XGBoost regime score (Filtered, Campaign), CVD, pyramiding, the elastic leash; 2 %-of-capital sizing (fixed notional here). Clock-time anchors are the research's, named in the file (D5) |
| `participation_exit` | `research/participation_exit_overlay` | the gap-gated first EPG window | **A:** the gate closes. **B:** trailing 10-minute dollar volume at or below 3 x B_e for 10 minutes | the minute-bar construction; B_e is `participation_block`'s (three earlier sessions) |
| `absolute_floor_gate` | `research/relative_momentum_v2` (the floor) | the gap-gated first EPG window, when the last 600 s pass the floor: prints, notional, NBBO updates, spread, depth, and the price filter | the gate closes | the venue count (the 2025 tape has no exchange ids); median spread and depth (mean and latest here); the ranker |

## Not ported, and why

**Needs buy / sell trade signing (the program does not build it; Cooper ruled it out as unreliable).** hawkes-ofi-impact's OFI direction gate, the sell-ratio gate (Phase J2, 0.525) and EXIT_5 (post-entry OFI); scanner-epg-momentum's EXIT_D
(Hawkes buy / sell intensity imbalance, the research's strongest single exit) and its CVD backside filter; v5's CVD velocity gate; Bivariate's buy intensity, CVD gate and SELL_DOM exit; the Campaign's CVD check.

**Needs a model or a series the terminal does not have.** BOCPD and the WJI gate (the CPD-1 / CPD-EXIT lines: also parked or hard-stopped by their own authors); the SlopeGate F_ss live gate (unvalidated, no indicator); the Archetype strategy
(a classifier library fitted on the first 20 trades, otherwise the Bivariate rules); Phase 4's Filtered and Campaign arms (the Phase 3 XGBoost regime score and the gap rank across events).

**State across events, which a one-event plan cannot hold.** relative-momentum v0's gate 2 (highest score among concurrently live candidates), v1's gate 1 (a percentile over all earlier candidates, pooled), and v2's ranker.

**State since the entry, which a plan cannot read.** v5's blow-off, expectation-gap and reaper exits; the Phase H dynamic stop (spread at the entry); EXIT_2's 5 s floor after the entry. Where this changed a rule the port says how.

**Not strategies.** The Phase 2 signal forge and Phase 3 alpha hunter (feature and model pipelines); hawkes-ofi-impact Phases K, K2, L, L3, M, N (feature and entry-quality research); phase_10e candidate entries, attention-excursion B1 / B2, chop-regime C1
(the filter is set by eye), the shape atlas and classifier, the fundamentals and scale-field work (measurement suites); scanner-epg-momentum's Phase G rank / heat / quartile gates (analysis only: its own CLAUDE.md says do not implement them); the
quote-based LULD exit line (V3 to REBUILD, abandoned by the research on 2026-06-20). The live executors (`live/`) are order plumbing, not strategy rules.

## How each port was checked

1. **Load-time self-test**, every strategy, on synthetic tapes with and without halts, at two signal lags: the run cut at a clock equals the full run (replay equivalence), determinism, empty and one-row days, no short, no non-positive price. Three ports trade nothing on the synthetic tape, so this was not enough alone:
2. **Real-day replay equivalence** (`scripts/backtest_ports_check.py`: the same function, on real dev-sample events where the port traded, cut at clocks around the entry, mid-hold and the exit): all nine, 4 events each, 20 cuts each, **0 differences**.
3. **Rules on hand-built arrays** (`tests/test_backtest_ports.py`, 13 tests): each gate, queue, filter, window and exit is tested through a stand-in context, including the blank-is-not-a-pass rule.
4. **Dev sample (v3, seed 42, 50 events, 2020 to 2024), all nine through the same batch path as the UI**, 0 errors.

### Dev-sample results (exploratory; n and what produced them)

Produced by `POST /api/backtest/jobs` on `{"kind": "dev"}` with default parameters, 4 workers (the Backtest panel's batch does the same). `net bp` is the realised net of the engine's own fills (crossing the spread, after the order latency), per trade, a lower bound on
cost (D11). These are the ports' own results on a 50-event sample; they are not the originals' reported numbers and not evidence about them. Per-ticker clustered intervals are on each run's results page.

| strategy | trades | events traded | mean net bp | median net bp | exits |
|---|---|---|---|---|---|
| `epg_momentum` | 61 | 42 | -353 | -336 | gate close 61 |
| `epg_rapid` | 46 | 46 | -227 | -259 | gate close 46 |
| `scanner_vwap` | 38 | 38 | -230 | -333 | VWAP 33, session end 3, stop 2 |
| `hawkes_gate3` | 9,520 | 46 | -121 | -109 | stop 8,298, time 910, E decay 312 |
| `alpha_momentum_v5` | 1,039 | 45 | -162 | -121 | time 343, trail 303, alpha collapse 379, stop 10, session end 4 |
| `bivariate_momentum` | 179 | 45 | -329 | -300 | stop 80, time 62, intensity decay 37 |
| `phase4_baseline` | 41 | 41 | +137 | -269 | flat 19, stop 22 |
| `participation_exit` (B) | 37 | 37 | -622 | -696 | decay 35, session end 2 |
| `absolute_floor_gate` | 20 | 20 | -735 | -555 | gate close 20 |

Read with care: `hawkes_gate3` is repeatable and its 9,520 trades are 46 events' worth (clustered; its interval is by ticker), and 87 % of them leave by the 75 bp stop with a median hold of 2 s, i.e. they are stopped out by the spread they paid on entry, which is the research's own
"51.6 % of EXIT_1 immediately adverse" finding (Phase F). `phase4_baseline` is the only positive mean, with a negative median (41 trades, 41 tickers): a few large winners, which is the shape the Monte Carlo and leave-out tools on the results page are for.
