"""The content of the Backtest documentation popup (static/app/btdocs.js), served by /api/backtest/docs. The API tables are built from the code (Settings, Plan, Exits, Size, Ctx), the examples are the
SOURCE of the strategy files that ship (and the template `backtest new` writes), and a test runs every example through the load-time self-test, so the documentation cannot drift from what runs."""
from __future__ import annotations

from dataclasses import fields

from . import DIR
from .engine import FEES, FILL_MODELS, LIMIT_FILL_MODELS, SESSIONS, Settings, cost_stack
from .strategy import Exits, Limit, Plan, Size

GUIDE = [
    ("What a strategy is", [
        "A strategy is one Python file in `strategies/` (a name not starting with `_`). It is read again when it changes, checked on load, and offered in the Backtest panel only if it passes. "
        "`python -m Terminal.replay_terminal.backtest new my_id` writes a working starting point; `check` runs the self-test verbosely; `run ID TICKER DATE` plays one event from the terminal.",
        "`signals(ctx, p)` runs once per event. `ctx` is the event day on a decision grid; `p` is the strategy's parameters (the same Number / Int / Choice / Toggle types the indicators use, so the panel builds the form for you). "
        "It returns a `Plan`: arrays over the grid saying where to enter (and optionally exit), the exit rules and the size. It does not place orders or hold state: the engine plays the Plan against the tape.",
        "Plans are long by default. `Plan(side='short')` sells at the bid and covers at the ask with every exit rule mirrored; set the locate and borrow settings (0 by default), and treat short-sale restrictions and the squeeze days the universe filter drops as yours to check. Resting orders are long only.",
    ]),
    ("Seeing only the past", [
        "The grid `ctx.g` has one point per `step_s` seconds. A value at a point is computed from data stamped at or before the point minus the signal lag (default 500 ms, the pipeline latency: every feature is lagged). "
        "`ctx.value(expr)`, `ctx.ind(id)` and `ctx.regime(spec)` all read through that rule, the same machinery composite indicators use, so any indicator or composite can be a signal.",
        "`fwd`, `z` and `rank` (which read the future or the whole day) are refused with a message; use `rz` / `rpct` for a causal normalisation. Blank values are NaN and compare False, so a signal is never on where it could not be judged. "
        "The arrays are read-only.",
        "Causality is also TESTED, not only designed. When a strategy loads, it is run on a synthetic tape cut at several clocks and on the full tape, at two lags, with and without halts, and the trades that closed before the clock "
        "must be identical. A look-ahead anywhere in the code, however it is written, makes the two runs differ and the strategy is not offered. The same property is what makes 'follow the Replay clock' honest: the strategy is "
        "re-run on the tape cut at the clock.",
    ]),
    ("How a trade happens", [
        "A decision at grid time `g` becomes an order that reaches the market at `g + order latency` (default 500 ms). The fill model decides the price (table below); the default crosses the spread: the ASK of the last valid quote to buy, "
        "the BID to sell (quotes are filtered as in D17). An entry is skipped when the prevailing quote is older than `max_stale_ms`.",
        "Stops, targets, trailing stops and give-backs are checked on every QUOTE after the fill (tick-accurate), against the bid. The exit pays the bid it meets after the order latency, so a gap is realised, not capped at the stop level. "
        "On a low-priced name whose spread is wider than the stop, a stop or trail fires on the first quote: that is the market's tick size, not a bug. Time exits (`max_hold_s`, `flat_at`) and the signal exit fire on their time. "
        "The earliest trigger wins; ties go stop, trail, give-back, target, signal exit, max hold, flat-at, session end.",
        "Halts are forced holds, when the engine knows them: that is the terminal's 'skip halts in indicators' setting (on by default; halts are detected from the tape, halts.py). With it off the tape is played as one continuous market, and a batch run says so. No entry is made while a halt is known at decision time. A trigger that falls inside a halt is filled at the first quote after the reopen (the gap is realised), and the trade is flagged `spans_halt`. "
        "One position at a time (entries are skipped while one is open, `min_gap_s` after an exit); `max_trades` caps trades per event. Decisions are acted on only inside the `session` setting (default regular hours); nothing is carried overnight.",
        "In Replay (`clock`) the market is cut at the clock: a trade whose exit has not filled yet is OPEN, marked at the bid, and nothing is drawn or counted past the clock.",
    ]),
    ("Resting orders: limit entries and passive take-profits", [
        "By default every order is MARKETABLE (it crosses the spread). `Plan(limit=Limit(...))` instead RESTS a buy limit: its price is set from the quote known at the decision (`ref` bid / ask / mid, `ticks` below it, "
        "`offset_bp` below it as a number or an array over the grid, e.g. a volatility-scaled distance), it lives `life_s` seconds (cancelled at a halt), and nothing else is entered while it rests. "
        "`Exits(take_ticks= / take_bp= / take_spread=)` rests a SELL limit for the whole position once the entry is complete; every other exit rule then acts as its stop (cancel, and sell what is left at the bid).",
        "The tape is the market WITHOUT our order, so a resting fill is inferred, and HOW is the setting `limit_fill`. `through` (default, conservative): only EXCHANGE prints priced through our price count, only timely prints "
        "with allowed conditions, only after the order is live, and the position is the volume that printed through us (a 1-share print fills 1 share): an off-exchange print below our bid is an internaliser matching it, not "
        "a fill. `queue` (optimistic): also at-price volume on any venue beyond the displayed queue that was ahead of us. `touch` (naive control): a fill the moment the bid reaches us or a print trades at our price.",
        "Read `touch` as the warning it is: on this universe a resting bid looks like +24 bp a second after the fill under `touch` and -21 bp under `through` (research/agent_passive_liquidity/REPORT.md). The fills you can "
        "prove are the ones the price went through. Report `through` as the result and `queue` beside it; never `touch`. Diagnostics count postings (`limit_posted`) and unfilled ones (`limit_unfilled`); the run summary's `execution` block gives the fill rate ((posted - unfilled) / posted, with its Wilson interval), the share of the requested size filled, the take-profit's passive share and the fees, and the results page shows it as the Execution tiles.",
    ]),
    ("Fees", [
        "`fees` (setting): `none` (default, every number before the option existed) or `retail` / `retail_high`: commission per share each side ($0.0035 / $0.005), a $0.003 taker access fee on each taker leg, no maker rebate "
        "(conservative), the SEC fee on sale value and FINRA TAF per share sold. NET bp / cents / P&L are then AFTER fees and `fees_bp` / `fees_cents` / `fees_usd` say how much; gross and the stack of record never include them. "
        "Per-share fees are large in bp on low-priced names: read them before trusting a cheap name's net.",
    ]),
    ("What the numbers mean (D19: bp and cents)", [
        "Every trade carries three readings of its money and they are never merged. GROSS is mid to mid, before the spread. NET is what the simulated fills paid (ask in, bid out): the spread is crossed both ways, so it is the realised "
        "figure. STACK OF RECORD is gross minus the committed round-trip cost (read from `config/phase_10e.json`, never typed in here). All three are in basis points and in cents per share; P&L is in dollars for the fixed size.",
        "Realised costs are a LOWER bound (D11): depth, queue position and partial fills are not modelled, so a fill at the touch assumes the displayed size is there (`size_vs_ask` says how much of it you used). "
        "MFE / MAE are the best and worst bid after the fill, from the fill price.",
    ]),
    ("Batch runs, tiers and the results page", [
        "A batch runs one configuration on many events in worker processes and saves it under `user/backtests/<hash>/` (git-ignored). The hash covers the strategy's source, its parameters, the engine settings and the event set, so "
        "asking again for the same run returns the saved one. The results page `/backtest` draws every saved run: summary, ten or more figure cards (each with its question, what a failing hypothesis looks like, n, and a caption carrying the hash), "
        "the events and the trades.",
        "Tiers are labels. DEV: every event is in the dev sample v3 (50 events, seed 42): the cheap place to catch bugs. AD HOC: an explicit list of up to 50 events that is not (exploration; labelled, not comparable). FULL: "
        "anything bigger or any filter; no dev run is needed first, and ticking 'config is frozen' records that this is a confirmation run. 2025 is sealed (D40): a filter never reaches it.",
        "Uncertainty is clustered by ticker (D38): trades on one name are not independent, so intervals resample whole tickers. Every slice (year, first-seen tickers) is reported with its n, its tickers and its interval; a slice with one "
        "ticker has no interval and says so. `first-seen` means the ticker's first in-scope event in the catalog. Batch runs do not apply the chart's print filter (condition codes).",
    ]),
    ("Controls and sensitivities", [
        "RANDOM-ENTRY CONTROL (a batch option): for every event the strategy traded, replicates draw the same number of entries at random decision points, run them through the same exits and costs, and pool the events into one mean "
        "net bp per replicate. The strategy's mean is drawn against that distribution. It is the NEGATIVE control only: a 'real exceeds null' claim also needs a positive control, a null-parameter sweep and a blindness test "
        "(Control Standard), which are not run here, and it ignores which time of day the strategy prefers.",
        "SWEEPS: one saved run per value of one parameter or setting (order latency, signal lag, the strategy's own parameters...), everything else equal. Every point is drawn and none is chosen: the best-looking value is the one "
        "the sample favours. COST MULTIPLE: a card on every run, from the trades alone: net at 0x, 0.5x ... 3x the spread actually paid, and the multiple at which the mean reaches zero.",
        "The rule that decides what is allowed: a SENSITIVITY (how much would the answer move if this input were wrong?) needs only what was kept; a COUNTERFACTUAL re-selection (which trades would a different rule have chosen?) needs "
        "what was not, so it is not offered.",
    ]),
    ("Robustness tools: Monte Carlo, leave-out, grids, walk-forward", [
        "MONTE CARLO (any saved run, results page): the run's closed trades are resampled five ways: an IID bootstrap; a TICKER-CLUSTER bootstrap (whole tickers drawn with replacement, D38: the honest one); a shuffle of the actual order "
        "(same final P&L, another path: the drawdown order luck alone can produce); random skipped trades (fills that never happen); random extra slippage (an exponential cost per trade). Each gives a distribution of the final P&L, the maximum "
        "drawdown and the mean net bp, drawn against the actual run, plus an equity fan. Equity is fixed-size independent bets with no capital model, so the 'limit' is a dollar drawdown you name (default 10x the median position).",
        "LEAVE-OUT: the result after dropping the best 1 to 10 events or tickers, the best 1 to 10% of trades, and with each ticker left out in turn. A mean that does not survive losing one name is that name's.",
        "PARAMETER GRIDS: choose two things to vary (strategy parameters and / or engine settings: latency, lag, fills, session) and up to 8 values each; every combination runs on the same events as its own saved run (at most 64). The grid card is a "
        "heatmap of mean net bp with n in every cell; the neighbour card plots each cell against the mean of its neighbours (a real effect varies smoothly; a spike is suspect). All cells are drawn; none is chosen, and the best of N cells overstates.",
        "WALK-FORWARD (on a grid's saved cells, no re-run): in each fold the cell with the best criterion (mean net bp by default) on the train window is chosen and scored on the test window after it (anchored or rolling train). Choosing a cell is "
        "SELECTION, so splits are in time and TICKER-BLOCKED: a test event whose ticker is in the train window is dropped and counted. The result is set against a random choice of cell in every fold (the selection null), against every fixed cell over "
        "the same test events, and in-sample against out-of-sample for each fold. A grid on the 50-event dev sample gives few and small folds: the intervals say how few.",
        "All of these are sensitivities on the events kept: they re-run or re-weight what was kept and never ask what a different selection rule would have chosen.",
    ]),
    ("Known limits", [
        "MARKETABLE orders: no depth, queue or partial fills; a fill is at the touch at the order's arrival. RESTING orders: the fill is inferred from a tape that does not contain our order (our bid absorbing selling, "
        "or sitting in the queue, is not modelled), between the conservative `through` and the optimistic `queue` readings. Latency is a parameter, not a model of the network. The decision grid has a one-second floor (stops and targets are still per quote). "
        "Shorts (Plan.side='short') model locate and borrow as settings, not borrow availability or the short-sale rule (SSR uptick restriction after a 10% fall): a short is assumed always available at the bid. No portfolio or capital model (a fixed size per trade; the equity curve is a sequence of independent bets). Strategies see only what the indicators expose: the vendor float and the spine's price and "
        "volume columns are not available (D4, D27). Trade signing is not offered anywhere (unreliable).",
    ]),
]

SETTINGS_DOC = {
    "step_s": "Decision grid, seconds (1 to 60). Strategies see the world every this many seconds; stops and targets are checked on every quote regardless.",
    "signal_lag_ms": "Indicators see data stamped at least this long before the decision: the pipeline latency (CLAUDE.md: lag every feature).",
    "order_latency_ms": "From the decision to the order reaching the market; the fill uses the quote in force then.",
    "fill_model": "touch: ask in, bid out (default). next_print: the next print after the order (spike guard: a print 3% off both neighbours is never filled at). eff_spread: mid plus or minus half the trailing effective spread.",
    "session": "When decisions are acted on: rth (09:30-16:00), all (04:00-20:00), pre, post. Event day only.",
    "max_stale_ms": "An entry is skipped when the prevailing quote is older than this.",
    "eff_window_s": "eff_spread model: the trailing window of prints.",
    "round_trip_bp": "The cost stack of record, bp (None = read from config/phase_10e.json). Only the stack-of-record reading uses it; fills are unaffected.",
    "round_trip_cents": "The cost stack of record, cents per share.",
    "limit_fill": "Resting orders (Plan.limit, Exits.take_*): through (default: exchange prints through the price, their volume), queue (plus at-price volume beyond the displayed queue, optimistic), touch (naive control).",
    "fees": "none (default) | retail ($0.0035/sh commission each side, $0.003/sh taker fee, SEC, TAF) | retail_high ($0.005/sh commission). Net is after fees when set.",
    "locate_cents": "Short plans only: a locate fee in cents per share, charged once per trade (hard-to-borrow small caps commonly cost 1-5 cents). Default 0.",
    "day_offset": "Trade the session this many XNYS sessions AFTER the event day (0 = the event day, 1..3 = T+1..T+3). The event day becomes an earlier session the indicators can read. Default 0.",
    "hold_sessions": "A position may be held overnight into this many later sessions (0..3, day_offset + hold_sessions <= 3); stops and targets are watched only inside each day's session window. Default 0.",
    "hold_exit": "'HH:MM' Eastern: the exit time in the last held session (hold_sessions > 0 only). Default: the end of the session window.",
    "borrow_apr": "Short plans only: the borrow rate per year (1.0 = 100%), charged per calendar day for a short held across a session; intraday shorts pay none. Default 0.",
}

PLAN_DOC = {
    "enter": "bool array over ctx.g: where to enter. NaN counts as False.",
    "exits": "an Exits object (below).",
    "exit": "optional bool array: leave at the first True point after the fill (a causal signal exit).",
    "size": "a Size object: a dollar notional or a share count, fixed per trade.",
    "edge": "True (default): enter at the first point of each run of True, while flat. False: at any True point while flat.",
    "min_gap_s": "seconds that must pass after the last exit fill before the next entry.",
    "max_trades": "cap on trades per event (None = no cap).",
    "limit": "optional Limit (below): enter with a resting buy limit instead of buying at the ask.",
    "side": "'long' (default) or 'short': a short sells at the bid, covers at the ask, and every exit rule is mirrored onto the ask (stop when it rises, target when it falls, trail off its low). Shorts take no limit / take_*.",
}

PLAN_DEFAULT = {"enter": "required", "exits": "Exits()", "exit": "None", "size": "Size()", "edge": "True", "min_gap_s": "0", "max_trades": "None", "limit": "None", "side": "'long'"}

LIMIT_DOC = {
    "ref": "'bid' (default) | 'ask' | 'mid': the quote known at the decision the price is set from",
    "ticks": "ticks below ref (negative: above; -1 on the bid improves it by a tick)",
    "offset_bp": "bp below ref: a number or an array over ctx.g (NaN = no order at that point)",
    "life_s": "seconds the order rests after reaching the market (cancelled at a halt)",
    "inside": "True (default): never marketable (capped one tick below the ask). False: a price at or above the ask buys at the ask",
}

EXITS_DOC = {
    "stop_bp": "the bid falls this many bp below the entry price",
    "target_bp": "the bid rises this many bp above the entry price",
    "trail_bp": "the bid falls this many bp below its high since the fill (the entry price counts as a high)",
    "giveback": "0 < x <= 1: once in profit, the bid gives back this share of the open profit's peak (1 = all of it)",
    "max_hold_s": "seconds after the fill",
    "flat_at": "'HH:MM' or 'HH:MM:SS' Eastern: flat by then (no entry is made at or after it)",
    "take_ticks": "passive take-profit: a resting sell limit at the entry price + this many ticks (the other rules become its stops)",
    "take_bp": "passive take-profit at the entry price x (1 + bp / 1e4), rounded up to the tick",
    "take_spread": "passive take-profit at the entry price + this multiple of the quoted spread at the entry decision (at least one tick)",
}

CTX_API = [
    ("ctx.g", "decision times, ms on the chart axis (0 = 04:00 ET of the event day), one per step; the order is sent at g + order latency"),
    ("ctx.value(expr)", "evaluate an expression on the grid: indicator ids and outputs, id{param=value}, price / mid / spread_bps / tod, + - * /, log sqrt abs lag diff ret roll rollstd rz rpct ema min max gt lt; windows in seconds or ticks (500t). A composite id works like any other."),
    ("ctx.ind(id, output=None, **params)", "one indicator's output: ctx.ind(\"rsi_bars\", period=7) is ctx.value(\"rsi_bars{period=7}\")"),
    ("ctx.regime(spec)", "a regime (conditions on indicators, as on the Relate page and the chart) as a bool array, True only where it could be judged"),
    ("ctx.rth()", "True inside the regular session"),
    ("ctx.halted()", "True where a trading halt known at that time is running"),
    ("ctx.tod", "hours since 04:00 ET at each decision time"),
    ("ctx.context", "per-event facts: prior_close, shares_outstanding (SEC cover page, F1), tau_ms (the +30% crossing, hindsight: a strategy may not decide from it)"),
]


def _example_sources() -> list[dict]:
    from . import all_strategies
    out = []
    for s in all_strategies():
        f = DIR / f"{s._file}.py"
        if not f.is_file():
            continue
        out.append({"id": s.id, "title": s.name, "category": s.category, "note": (s.doc or "").strip(), "code": f.read_text(encoding="utf-8"), "params": [p.key for p in s.params]})
    return out


def template() -> str:
    from .__main__ import FILE
    return FILE.format(id="my_strategy", name="My strategy")


def docs() -> dict:
    from . import errors
    st = Settings().resolved()
    d = {f.name: getattr(st, f.name) for f in fields(Settings)}
    return {
        "guide": [{"title": t, "paragraphs": ps} for t, ps in GUIDE],
        "api": {
            "ctx": [{"name": n, "doc": t} for n, t in CTX_API],
            "plan": [{"name": f.name, "doc": PLAN_DOC.get(f.name, ""), "default": PLAN_DEFAULT[f.name]} for f in fields(Plan)],
            "exits": [{"name": f.name, "doc": EXITS_DOC[f.name]} for f in fields(Exits)],
            "limit": [{"name": f.name, "doc": LIMIT_DOC[f.name], "default": repr(f.default)} for f in fields(Limit)],
            "size": [{"name": f.name, "doc": "dollars per trade (shares = floor(notional / fill price), at least 1)" if f.name == "notional" else "a fixed share count (overrides notional)", "default": repr(f.default)} for f in fields(Size)],
            "settings": [{"name": k, "default": d[k], "doc": SETTINGS_DOC.get(k, "")} for k in d],
            "fill_models": list(FILL_MODELS), "limit_fill_models": list(LIMIT_FILL_MODELS), "fees": {k: v for k, v in FEES.items()}, "sessions": list(SESSIONS), "cost_stack": cost_stack(),
        },
        "examples": [{"id": "template", "title": "Starting point (what `backtest new` writes)", "category": "Template", "note": "Rename it, edit signals(), save: it is picked up without a restart.", "code": template(), "params": []}] + _example_sources(),
        "errors": errors(),
    }


__all__ = ["docs", "template", "GUIDE"]
