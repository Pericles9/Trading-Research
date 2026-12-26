"""PLAN.md: every setting on every stock-day, each day loaded once, played by the Terminal's own engine.  run.py EVENTS.json OUT.parquet JOBS.json [WORKERS]
JOBS: [[name, params, settings], ...]. Writes the trades (+ price after each fill), OUT.diag.parquet (orders posted / unfilled) and OUT.err.json."""
import sys, json, time, numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
A = None
def one(ev):
    global A
    from Terminal.replay_terminal import backtest as B
    from Terminal.replay_terminal.backtest.ctx import Ctx
    from Terminal.replay_terminal.backtest.engine import Settings, Market, simulate
    if A is None:
        from Terminal.replay_terminal.plotting.load import Loader
        A = Loader(True).app
    tk, d = ev.rsplit(":", 1); T, G = [], []
    try:
        src, cx = A.indicator_source(A.multi.layout(tk, d), 0.0, 86_400_000.0, 1, ()), A.event_context(tk, d); s = B.get("squeeze_quick_rest"); base = Settings.from_dict(s.settings)
        ctx = Ctx(src.feed(None, base.signal_lag_ms, None, cx), base.step_s, cx); mk = Market(src.feed(None, 0.0, None, cx), getattr(src, "halts", None)); mid = (mk.bid + mk.ask) / 2; plans = {}
        for name, p, st in JOBS:
            k = json.dumps(p, sort_keys=True)
            if k not in plans: plans[k] = s.signals(ctx, s.resolve(p))
            tr, dg = simulate(plans[k], ctx.g, mk, Settings.from_dict({**s.settings, **st})); G.append(dict(job=name, ticker=tk, date=d, trades=len(tr), posted=dg.get("limit_posted", 0), unfilled=dg.get("limit_unfilled", 0)))
            for x in tr:
                r = {c: x.get(c) for c in ("t_dec", "entry_t", "entry_px", "entry_bid", "entry_ask", "shares", "status", "exit_reason", "exit_t", "exit_px", "net_bp", "gross_bp", "pnl_usd", "fees_bp", "mae_bp", "spans_halt")}
                for h in (10, 60, 300, 1800): j = np.searchsorted(mk.qt, x["entry_t"] + h * 1000., "right") - 1; r[f"a{h}"] = (mid[j] / x["entry_px"] - 1) * 1e4 if j >= 0 else np.nan
                T.append(dict(job=name, ticker=tk, date=d, **r))
    except Exception as e: return ev, [], [], repr(e)[:300]
    return ev, T, G, None
def init(j): global JOBS; JOBS = j
if __name__ == "__main__":
    E, OUT, J = json.load(open(sys.argv[1])), sys.argv[2], json.load(open(sys.argv[3])); assert not any(e.rsplit(":", 1)[1] >= "2025" for e in E), "2025 is sealed"; t0 = time.time(); T, G, X = [], [], {}
    with ProcessPoolExecutor(int(sys.argv[4]) if len(sys.argv) > 4 else 3, initializer=init, initargs=(J,)) as ex:
        for n, (ev, t, g, e) in enumerate(ex.map(one, E, chunksize=8), 1):
            T += t; G += g
            if e: X[ev] = e
            if n % 200 == 0: print(n, "of", len(E), round(time.time() - t0), "s, errors", len(X), flush=True)
    pd.DataFrame(T).to_parquet(OUT); pd.DataFrame(G).to_parquet(OUT + ".diag.parquet"); json.dump(X, open(OUT + ".err.json", "w"), indent=1); print("done", len(E), "days", len(T), "trades", len(X), "errors", round(time.time() - t0), "s")
