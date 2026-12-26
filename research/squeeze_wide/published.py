"""PLAN.md control (c): the wider list scored with short interest dated by publication. Unchanged days keep the saved trades, changed days run again on ticks (plus 6 unchanged as a check).  published.py WIDE_HASH OUT_DIR K N | join"""
import sys, os, json, glob; sys.path.insert(0, os.getcwd()); os.environ["RT_INDICATOR_SELFTEST"] = os.environ["RT_STRATEGY_SELFTEST"] = "0"
import numpy as np, pandas as pd
h, O = sys.argv[1:3]; K = ["ticker", "date"]; rd = lambda p: pd.read_csv(p, keep_default_na=False).set_index(K).join_minute; I = "Terminal/replay_terminal/indicators/"; old = rd(I + "_squeeze_watchlist_wide.csv"); old = old[old.index.get_level_values(1) >= "2023"]; new, n20 = rd(O + "/pub_40.csv"), rd(O + "/pub_20.csv")
T = pd.read_parquet(f"Terminal/replay_terminal/user/backtests/{h}/trades.parquet"); T = T[T.status == "closed"]; same = {k for k in new.index if k in old.index and old[k] == new[k]}; key = list(zip(T.ticker, T.date)); chg = [k for k in new.index if k not in same]
if sys.argv[3] != "join":
    from Terminal.replay_terminal import backtest as B, indicators as IND
    from Terminal.replay_terminal.backtest.engine import Settings
    from Terminal.replay_terminal.backtest.runner import run_event
    from Terminal.replay_terminal.plotting.load import Loader
    a, n = int(sys.argv[3]), int(sys.argv[4]); L = Loader(True); s = B.get("squeeze_watchlist_breakout"); st = Settings.from_dict(s.settings); ind = IND.get("squeeze_watchlist"); G = next(getattr(ind, x).__globals__ for x in dir(ind) if getattr(getattr(ind, x), "__name__", "") == "compute_list"); G["_LISTS"]["research40"] = {k: int(v) for k, v in new.items()}; out, bad = [], []
    for k in ([k for k in key if k in same][:6] if a == 0 else []) + chg[a::n]:
        try: src, cx = L.source(*k, s.sessions_back); out += [dict(ticker=k[0], date=k[1], net_bp=t["net_bp"], t_dec=t["t_dec"], why="changed" if k in chg else "check") for t in run_event(src, s, {"list_top": "40"}, st, context=cx)["trades"]]
        except Exception as e: bad.append((k, repr(e)[:90]))
    pd.DataFrame(out, columns=["ticker", "date", "net_bp", "t_dec", "why"]).to_csv(f"{O}/pubrun_{a}.csv", index=False); print("days", len(chg[a::n]), "trades", len(out), "not run", bad); sys.exit()
P = pd.concat([pd.read_csv(p, keep_default_na=False) for p in glob.glob(O + "/pubrun_*.csv")]); c = P[P.why == "check"].merge(T, on=K); print("changed days", len(chg), "| check: largest difference to saved trades", (c.net_bp_x - c.net_bp_y).abs().max(), "on", len(c)); N = pd.concat([T[[k in same for k in key]], P[P.why == "changed"]]); print("trades lost", T[[k not in same for k in key]][K + ["net_bp"]].round().values.tolist(), "| trades on changed days", P[P.why == "changed"][K + ["net_bp"]].round().values.tolist())
on = np.array([n20.get(k, 9999) <= t // 6e4 - 1 for k, t in zip(zip(N.ticker, N.date), N.t_dec)])
for nm, t in (("wider list, published short interest", N), ("  on today's list, published", N[on]), ("  added", N[~on])): g = t.groupby("ticker").net_bp.agg(["sum", "size"]).values; q = g[np.random.default_rng(1).integers(0, len(g), (5000, len(g)))].sum(1); print(f"{nm}: n {len(t)} tickers {len(g)} mean {t.net_bp.mean():.0f} {np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]).round().tolist()} | per week {t.net_bp.sum() / 1e4 * 100 / 104:.2f}%")
