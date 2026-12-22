"""moon_rx_v: adversarial checks on moon_rx_gapfade confirmation run (2023-24). Reads saved run trades only."""
import sys, os, json
import numpy as np, pandas as pd
sys.path.insert(0, os.getcwd())
from Terminal.replay_terminal.backtest import store
from Terminal.replay_terminal import config as C
rh = sys.argv[1] if len(sys.argv) > 1 else "3d5e75671723"
r = store.load(rh); t = r["trades"].copy(); s = r["summary"]
print("summary n", s["n"], "net_bp", s["net_bp"], "ci", s["net_bp_ci_by_ticker"], "cents", s["net_cents"], "pnl", s["total_pnl_usd"], "win", s["win_rate"], "mdd", s["max_drawdown_usd"])
print("recomputed mean net_bp", t.net_bp.mean(), "cents", t.net_cents.mean(), "pnl", t.pnl_usd.sum(), "win", (t.net_bp > 0).mean())
pc = pd.read_parquet(C.PRIOR_CLOSE, columns=["ticker", "event_date_canonical", "prior_close_exact", "prior_close_source"]).rename(columns={"event_date_canonical": "date"})
pc["date"] = pc.date.astype(str)
t["date"] = t.date.astype(str)
t["event_id"] = t.ticker + "_" + t.date.astype(str)
t = t.merge(pc.drop_duplicates(["ticker","date"]), on=["ticker","date"], how="left")
print("missing prior close", t.prior_close_exact.isna().sum())
t["entry_gap"] = 100 * (t.entry_bid / t.prior_close_exact - 1)
t["ssr_entry"] = t.entry_bid < 0.9 * t.prior_close_exact
f = pd.read_parquet(C.FUNDAMENTALS)
f["ticker"] = f.event_id.str.split("_").str[0]; f["date"] = f.event_id.str.split("_").str[1]
f = f[["ticker", "date", "t0_ns", "spl_reverse_split_365d", "spl_last_split_ratio", "spl_last_split_ns", "shs_shares_outstanding", "si_shares_short", "flg_dilution_form_before_t0"]]
t = t.merge(f.drop_duplicates(["ticker","date"]), on=["ticker","date"], how="left")
print("fund missing", t.t0_ns.isna().sum())
dd = (t.t0_ns - t.spl_last_split_ns) / 86400e9
t["split_days"] = dd
t["rs_recent"] = (dd >= 0) & (dd <= 3) & t.spl_reverse_split_365d.fillna(False).astype(bool)
def ci(df, col="net_bp", reps=2000, seed=0):
    rng = np.random.default_rng(seed); g = df.groupby("ticker")[col].agg(["sum", "count"])
    S, N = g["sum"].values, g["count"].values; k = len(g)
    if k < 2: return (np.nan, np.nan)
    ms = []
    for _ in range(reps):
        i = rng.integers(0, k, k); ms.append(S[i].sum() / N[i].sum())
    return tuple(np.round(np.percentile(ms, [2.5, 97.5]), 0))
def row(name, d):
    if len(d) == 0: print(f"{name:40s} n=0"); return
    print(f"{name:40s} n={len(d):4d} tick={d.ticker.nunique():4d} mean={d.net_bp.mean():8.1f} ci={ci(d)} cents={d.net_cents.mean():7.2f} pnl={d.pnl_usd.sum():9.0f} win={(d.net_bp>0).mean():.2f} share_pnl={d.pnl_usd.sum()/t.pnl_usd.sum():.2f}")
row("all", t)
row("SSR state at entry (bid<0.9pc)", t[t.ssr_entry]); row("not SSR", t[~t.ssr_entry])
row("reverse split within 0-3 days", t[t.rs_recent]); row("no recent RS", t[~t.rs_recent])
row("reverse split in 365d", t[t.spl_reverse_split_365d.fillna(False).astype(bool)])
for lo, hi in [(0, 60), (60, 100), (100, 200), (200, 500), (500, 1e9)]:
    row(f"entry gap {lo}-{hi}", t[(t.entry_gap >= lo) & (t.entry_gap < hi)])
row("entry gap <500 (drop implausible)", t[t.entry_gap < 500])
so = t.shs_shares_outstanding
row("shares out < 20M", t[so < 20e6]); row("shares out >= 20M", t[so >= 20e6]); row("shares out NA", t[so.isna()])
row("price < $1 entry", t[t.entry_bid < 1]); row("price 1-5", t[(t.entry_bid >= 1) & (t.entry_bid < 5)]); row("price >=5", t[t.entry_bid >= 5])
# locate in bp relative to price: 2c on a $0.50 stock is 400bp
t["locate_bp_2c"] = 2.0 / (100 * t.entry_bid) * 1e4
print("locate bp at 2c: median", t.locate_bp_2c.median(), "mean", t.locate_bp_2c.mean())
print("exit reasons", t.exit_reason.value_counts().to_dict())
print("spans_halt", t.spans_halt.sum(), "crosses_session", t.crosses_session.sum(), "mae_bp p5", np.percentile(t.mae_bp, 5), "min", t.mae_bp.min())
row("spans_halt", t[t.spans_halt.astype(bool)])
# top tickers by pnl
g = t.groupby("ticker").pnl_usd.sum().sort_values()
print("top 10 pnl tickers", g.tail(10).round(0).to_dict()); print("bottom 5", g.head(5).round(0).to_dict())
# size vs ask: can $2000 actually be shorted at the bid?
print("size_vs_ask quantiles", t.size_vs_ask.quantile([.5, .9, .99]).round(2).to_dict())
t.to_parquet(f"research/moonshot/moon_rx_v/trades_{rh}.parquet")
