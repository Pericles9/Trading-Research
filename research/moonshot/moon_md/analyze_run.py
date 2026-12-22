"""moon_md: read a saved Terminal run (user/backtests/<hash>) and print n trades / events / tickers, mean net bp and cents, ticker-clustered 95% CI (bootstrap by ticker), win rate, pnl, exit reasons,
with and without the corporate-action flag (any consecutive session ratio |log| >= ln 1.8, ca_flags.parquet), leave-out-top-5-tickers, by year, and the control p from the summary.
usage: python analyze_run.py HASH [HASH ...]"""
import json, sys, pathlib, numpy as np, pandas as pd
D = pathlib.Path(__file__).resolve().parent
BT = D.parents[2] / "Terminal" / "replay_terminal" / "user" / "backtests"
ca = pd.read_parquet(D / "ca_flags.parquet").set_index("key").ca_flag

def ci(df, col, reps=2000):
    g = df.groupby("ticker")[col]; s, n = g.sum().values, g.count().values
    rng = np.random.default_rng(0); k = len(s)
    if k < 2:
        return (np.nan, np.nan)
    m = [s[i].sum() / n[i].sum() for i in (rng.integers(0, k, k) for _ in range(reps))]
    return tuple(np.quantile(m, [.025, .975]))

def line(lab, t):
    if not len(t):
        return f"{lab:28s} n=0"
    lo, hi = ci(t, "net_bp"); clo, chi = ci(t, "net_cents")
    return (f"{lab:28s} n={len(t):5d} ev={t[['ticker','date']].drop_duplicates().shape[0]:5d} tk={t.ticker.nunique():4d} net {t.net_bp.mean():7.1f} bp [{lo:7.1f},{hi:7.1f}] "
            f"{t.net_cents.mean():6.2f} c [{clo:6.2f},{chi:6.2f}] med {t.net_bp.median():6.0f} win {np.mean(t.net_bp>0):.2f} pnl ${t.pnl_usd.sum():9.0f} gross {t.gross_bp.mean():6.0f} fees {t.fees_bp.mean():5.0f}")

for h in sys.argv[1:]:
    p = BT / h
    cfg = json.load(open(p / "config.json")); summ = json.load(open(p / "summary.json"))
    t = pd.read_parquet(p / "trades.parquet")
    t = t[t.status == "closed"].copy()
    t["ca"] = (t.ticker + ":" + t.date.astype(str)).map(ca).fillna(False).astype(bool)
    print(f"=== {h} {cfg['strategy']} params={cfg['params']} settings={{k: v for k, v in cfg['settings'].items() if k in ('day_offset','hold_sessions','hold_exit','borrow_apr','locate_cents','fees','stop_bp')}} events={cfg['n_events']} {cfg.get('events_desc','')[:60]}")
    c = summ.get("control") or {}
    if c:
        print(f"   control: p_ge={c.get('p_ge'):.3f} null mean {c.get('null_mean'):.1f} [{c.get('q05'):.1f},{c.get('q95'):.1f}] real {c.get('real_mean_net_bp'):.1f}")
    print("  ", line("all", t))
    print("  ", line("no CA flag", t[~t.ca]))
    print("  ", line("CA flagged", t[t.ca]))
    top = t.groupby("ticker").pnl_usd.sum().abs().sort_values(ascending=False).index[:5]
    print("  ", line("drop top-5 |pnl| tickers", t[~t.ticker.isin(top)]))
    for y, g in t.groupby("year"):
        print("  ", line(f"year {y}", g))
    print("   exit reasons:", t.exit_reason.value_counts().to_dict(), " crosses_session:", int(t.get("crosses_session", pd.Series(dtype=bool)).sum()))
    print("   diag:", summ.get("diag"))
