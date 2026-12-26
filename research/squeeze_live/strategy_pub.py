"""PLAN.md test 2: the strategy, rules unchanged, on the list scored with published short interest. `strategy_pub.py DIR` (DIR/list_pub.csv), or `strategy_pub.py DIR NAME`: DIR/list_NAME.csv, with overnight-split
days run again (the Terminal adjusts the prior close for them since engine 3). Days whose join minute did not change keep the trades of run 463488c8627e; every changed day
is run again on ticks (plus 6 unchanged ones as a check that this script gives the saved trades)."""
import sys, os, time; sys.path.insert(0, os.getcwd()); os.environ["RT_INDICATOR_SELFTEST"] = os.environ["RT_STRATEGY_SELFTEST"] = "0"
import numpy as np, pandas as pd
from Terminal.replay_terminal import backtest as B, indicators as IND
from Terminal.replay_terminal.backtest.engine import Settings
from Terminal.replay_terminal.backtest.runner import run_event
from Terminal.replay_terminal.plotting.load import Loader
D = sys.argv[1]; LAB = sys.argv[2] if len(sys.argv) > 2 else "pub"; MORN = LAB != "pub"; t0 = time.time(); rd = lambda p: pd.read_csv(p, keep_default_na=False)
old = rd("Terminal/replay_terminal/indicators/_squeeze_watchlist.csv"); old = old[old.date >= "2023"].set_index(["ticker", "date"]).join_minute; new = rd(D + (f"/list_{LAB}.csv" if MORN else "/list_pub.csv")).set_index(["ticker", "date"]).join_minute
T = rd("Terminal/replay_terminal/studies/squeeze/data/run_463488c8627e.csv"); T["net_bp"] = T.net_bp.astype(float); key = list(zip(T.ticker, T.date)); fac = {}
if MORN: z = rd(D + "/slow_morning.csv"); fac = {k: f for k, f in zip(zip(z.ticker, z.date), z.fac.astype(float)) if f != 1}
same = {k for k in new.index if k in old.index and old[k] == new[k] and k not in fac}
chg = [k for k in new.index if k not in same]; chk = [k for k in key if k in same][:6]; L = Loader(True); s = B.get("squeeze_watchlist_breakout"); st = Settings.from_dict(s.settings); G = IND.get("squeeze_watchlist").fn.__globals__ if hasattr(IND.get("squeeze_watchlist"), "fn") else None
if G is None: ind = IND.get("squeeze_watchlist"); G = next(getattr(ind, a).__globals__ for a in dir(ind) if getattr(getattr(ind, a), "__name__", "") == "compute_list")
G["_LISTS"]["research"] = {k: int(v) for k, v in new.items()}; out, bad = [], []
for k in chk + chg:
    try:
        src, cx = L.source(*k, s.sessions_back); r = run_event(src, s, {}, st, context=cx)
        out += [dict(ticker=k[0], date=k[1], net_bp=t["net_bp"], exit_reason=t["exit_reason"], entry_t=t["entry_t"], why="new day" if k not in old.index else "moved" if k in chg else "check") for t in r["trades"]]
    except Exception as e: bad.append((k, repr(e)[:90]))
O = pd.DataFrame(out); c = O[O.why == "check"].merge(T, on=["ticker", "date"]); print("check: largest difference to the saved trades, bp", (c.net_bp_x - c.net_bp_y).abs().max(), "on", len(c), "| not run", bad)
N = pd.concat([T[[k in same for k in key]].assign(why="same"), O[O.why != "check"]]); lost = T[[k not in same for k in key]]
print("\nold trades on days that left the list or moved"); print(lost[["ticker", "date", "net_bp"]].to_string()); print("\ntrades on new or moved days"); print(O[O.why != "check"].to_string())
def line(nm, t):
    g = t.groupby("ticker").net_bp.agg(["sum", "size"]).values; q = g[np.random.default_rng(1).integers(0, len(g), (10000, len(g)))].sum(1); lo, hi = np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]); v = t.net_bp.sort_values()
    return dict(list=nm, n=len(t), tickers=len(g), mean=v.mean(), lo=lo, hi=hi, median=v.median(), win=100 * (v > 0).mean(), worst=v.min(), wo_top5=v.iloc[:-5].mean())
print(); print(pd.DataFrame([line("frozen", T), line(LAB if MORN else "published short interest", N)] + [line(f"{a} {y}", x[x.date.str[:4] == y]) for a, x in (("frozen", T), (LAB if MORN else "published", N)) for y in ("2023", "2024")]).round(0).to_string()); os.makedirs("results/squeeze_live", exist_ok=True); N[["ticker", "date", "net_bp", "exit_reason", "entry_t", "why"]].sort_values(["date", "ticker"]).to_csv(f"results/squeeze_live/trades_{LAB if MORN else 'published_si'}.csv", index=False); print(round(time.time() - t0), "s")
