"""moon_ml_v: SSR-state share, shares-outstanding / reverse-split concentration and per-trade locate sensitivity for moon_ml_gb_trade short runs."""
import sys, os, json
sys.path.insert(0, os.getcwd())
import numpy as np, pandas as pd
from Terminal.replay_terminal.backtest import store
from Terminal.replay_terminal.meta import Catalog
from Terminal.replay_terminal.day_store import DayStore

cat = Catalog()
ds = DayStore(use_disk_cache=False)
out = {}
for rh in sys.argv[1:]:
    t = store.load(rh)["trades"].copy()
    rows = []
    for (tk, d), g in t.groupby(["ticker", "date"]):
        ev = cat.event(tk, d) or {}
        pc = ev.get("prior_close_exact")
        day = ds.get(tk, d)
        ts = day.trades.cols["sip_timestamp"].astype(np.int64) if "sip_timestamp" in day.trades.cols else None
        if ts is None:
            ts = np.asarray(day.trades.cols[list(day.trades.cols)[0]])
        px = np.asarray(day.trades.cols["price"], dtype=float)
        for i, r in g.iterrows():
            ens = day.t0400 + int(r.entry_t * 1e6)
            m = ts < ens
            lo = float(np.nanmin(px[m])) if m.any() else np.nan
            rows.append(dict(i=i, pc=pc, low_so_far=lo, shs=ev.get("shs_shares_outstanding"), rsplit=ev.get("spl_reverse_split_365d")))
    a = pd.DataFrame(rows).set_index("i")
    t = t.join(a)
    t["ssr_now"] = t.entry_px < 0.9 * t.pc
    t["ssr_day"] = t.low_so_far < 0.9 * t.pc
    t["notional"] = t.entry_px * t.shares
    # locate sensitivity: the run used 2c; net_cents is per share
    for lc in (0, 2, 5):
        t[f"net_bp_loc{lc}"] = t.net_bp + (2 - lc) / t.entry_px * 100
    def cl(x, col):
        if len(x) == 0:
            return None
        g = x.groupby("ticker")[col].agg(["sum", "count"])
        rng = np.random.default_rng(0)
        bs = []
        for _ in range(2000):
            s = g.sample(len(g), replace=True, random_state=rng.integers(1 << 31))
            bs.append(s["sum"].sum() / s["count"].sum())
        return dict(n=int(len(x)), tickers=int(x.ticker.nunique()), mean=float(x[col].mean()), ci=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                    pnl=float(x.pnl_usd.sum()))
    res = {"n": len(t), "pc_missing": int(t.pc.isna().sum())}
    for lc in (0, 2, 5):
        res[f"loc{lc}"] = cl(t, f"net_bp_loc{lc}")
    for k in ("ssr_now", "ssr_day"):
        res[k] = {"in": cl(t[t[k] == True], "net_bp"), "out": cl(t[t[k] != True], "net_bp")}
    res["gross_by_ssr_day"] = {str(k): float(v) for k, v in t.groupby("ssr_day").gross_bp.mean().items()}
    sh = t.shs
    res["shs_known"] = int(sh.notna().sum())
    if sh.notna().sum():
        q = sh.quantile([.25, .5, .75]).to_dict()
        res["shs_quartiles"] = q
        t["shs_bin"] = pd.qcut(sh, 3, labels=["low", "mid", "high"])
        res["by_shs_tercile"] = {str(k): cl(g, "net_bp") for k, g in t.groupby("shs_bin", observed=True)}
    t["float_lt_10m"] = sh < 10e6
    res["by_shs_lt10m"] = {str(k): cl(g, "net_bp") for k, g in t.groupby("float_lt_10m")}
    res["by_rsplit"] = {str(k): cl(g, "net_bp") for k, g in t.groupby(t.rsplit.fillna(-1))}
    res["by_exit"] = {str(k): cl(g, "net_bp") for k, g in t.groupby("exit_reason")}
    res["by_price"] = {str(k): cl(g, "net_bp") for k, g in t.groupby(pd.cut(t.entry_px, [0, 2, 5, 10, 1e9]), observed=True)}
    res["first_seen"] = {str(k): cl(g, "net_bp") for k, g in t.groupby("first_seen")}
    out[rh] = res
    t.to_csv(f"research/moonshot/moon_ml_v/trades_{rh}.csv", index=False)
json.dump(out, open("research/moonshot/moon_ml_v/ssr_out.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
