"""PLAN_signal.md, tests 1 and 2: `signal_replay.py run K N` = part K of N of the 1,218 list days from raw ticks, four versions each; `signal_replay.py report N`. Parts go to results/squeeze_live/signal_part_K.csv (not kept in git)."""
import os
import sys
import time

sys.path.insert(0, os.getcwd())
os.environ["RT_INDICATOR_SELFTEST"] = os.environ["RT_STRATEGY_SELFTEST"] = "0"
import numpy as np
import pandas as pd

RUN = "Terminal/replay_terminal/user/backtests/0c18bcf72458"
VERSIONS = {"same": (0, 0), "morning close": (1, 0), "halts when seen": (0, 1), "both": (1, 1)}
KEYS = ["t_dec", "entry_t", "entry_px", "exit_t", "exit_px"]
OUT = "results/squeeze_live/signal_part_%s.csv"


def feed_halts(sg, t, halts, now, state):
    """Hand over what is known by `now`: halts are (start, end, known)."""
    for k, (s, e, kn) in enumerate(halts):
        if state.get(k, 0) == 0 and max(kn, s) <= now:
            sg.halt(t, s)
            state[k] = 1
        if state.get(k, 0) == 1 and e <= now:
            sg.resume(t, e)
            state[k] = 2


def run(K, N):
    from Terminal.replay_terminal import backtest as B
    from Terminal.replay_terminal.backtest.engine import Market, Settings, simulate
    from Terminal.replay_terminal.backtest.strategy import Exits, Plan, Size
    from Terminal.replay_terminal.live.squeeze_signal import DELAY_MS, Signals
    from Terminal.replay_terminal.plotting.load import Loader
    t0 = time.time()
    st = Settings.from_dict({"session": "rth", "step_s": 60, "fees": "retail"})
    lst = pd.read_csv("Terminal/replay_terminal/indicators/_squeeze_watchlist_live.csv", keep_default_na=False)
    slow = pd.read_csv("E:/Trading Research/data/squeeze_replay/slow_morning.csv", keep_default_na=False).set_index(["ticker", "date"]).pc
    L = Loader(True)
    L.app.store.max_days = 2
    g = np.arange(960) * 60_000.0 + 500.0
    out = []
    for r in lst.iloc[K::N].itertuples():
        src, cx = L.source(r.ticker, r.date, 0)
        day = L.app.store.get(r.ticker, r.date)
        a, q, o = day.trades.cols, day.quotes.cols, day.t0400
        mk = Market(src.feed(None, 0.0, None, cx), src.halts)
        mk_h = [tuple(h) for h in np.asarray(src.halts).reshape(-1, 3)]
        pcs = (cx["prior_close"], float(slow.get((r.ticker, r.date), "nan") or "nan"))
        for name, (pc, seen) in VERSIONS.items():
            sg, state = Signals({r.ticker: pcs[pc]}), {}
            sg.trades(r.ticker, (a["ts"] - o) / 1e6, a["price"], a["size"])
            if day.quotes.n:
                sg.quotes(r.ticker, (q["ts"] - o) / 1e6, q["bid"], q["ask"])
            hs = [(s, e, kn if seen else s) for s, e, kn in mk_h]
            enter = np.zeros(960, bool)
            for m in range(661):
                feed_halts(sg, r.ticker, hs, (m + 1) * 60_000.0 + DELAY_MS, state)
                if sg.close_minute(m, [r.ticker] if m >= r.join_minute else []):
                    enter[m + 1] = True
            mk2 = mk
            if seen:                                           # the engine too may refuse only a halt that is known: it already does (known_halted)
                pass
            tr, diag = simulate(Plan(enter=enter, exits=Exits(trail_bp=2500.0, flat_at="15:55"), size=Size(notional=2000.0)), g, mk2, st)
            base = dict(ticker=r.ticker, date=r.date, version=name, signals=int(enter.sum()), blocked=diag["halt_blocked"], pc=pcs[pc])
            out += [{**base, **{k: x[k] for k in KEYS + ["net_bp"]}} for x in tr] or [base]
    pd.DataFrame(out).to_csv(OUT % K, index=False)
    print("part", K, "stock-days", len(lst.iloc[K::N]), round(time.time() - t0), "s")


def report(N):
    z = pd.concat([pd.read_csv(OUT % k, keep_default_na=False, na_values=[""], dtype={"ticker": str}) for k in range(N)])
    ref = pd.read_parquet(RUN + "/trades.parquet")
    ref["pnl"] = ref.net_bp
    print("list days", z[z.version == "same"].groupby(["ticker", "date"]).ngroups, "| reference trades", len(ref))
    for v in VERSIONS:
        t = z[(z.version == v) & z.entry_t.notna()]
        j = ref[["ticker", "date"] + KEYS + ["net_bp"]].merge(t[["ticker", "date"] + KEYS + ["net_bp"]], on=["ticker", "date", "t_dec"], how="outer", suffixes=("", "_l"), indicator=True)
        both = j[j._merge == "both"]
        gap = max([float((both[k] - both[k + "_l"]).abs().max()) for k in KEYS[1:]] or [0]) if len(both) else float("nan")
        print(f"\n{v}: {len(t)} trades, mean {t.net_bp.mean():.0f} bp | same minute {len(both)}, largest difference in any time or price {gap:.6g} | signals {int(z[z.version == v].drop_duplicates(['ticker', 'date']).signals.sum())}"
              f" | refused by the engine for a known halt {int(z[z.version == v].drop_duplicates(['ticker', 'date']).blocked.sum())}")
        if (j._merge != "both").any():
            print(j[j._merge != "both"].replace({"_merge": {"left_only": "gone", "right_only": "new"}})[["ticker", "date", "t_dec", "net_bp", "net_bp_l", "_merge"]].to_string(index=False))
    s = z[z.version.isin(["same", "morning close"])].drop_duplicates(["ticker", "date", "version"]).pivot(index=["ticker", "date"], columns="version", values="pc")
    d = (s["morning close"] / s["same"] - 1).abs()
    print(f"\nprior close, morning step against the backtest's: known in both {d.notna().sum()}, median difference {100 * d.median():.2f}%, above 1% on {(d > .01).sum()}, above 5% on {(d > .05).sum()}")


if __name__ == "__main__":
    run(int(sys.argv[2]), int(sys.argv[3])) if sys.argv[1] == "run" else report(int(sys.argv[2]))
