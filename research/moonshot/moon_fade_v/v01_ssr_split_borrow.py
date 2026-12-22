"""moon_fade_v (adversarial verify of moon_fade): for the frozen open / crack shorts, join each engine trade to its prior close, fundamentals (shares, splits, short
interest) and the tick tape, and ask where the P&L comes from: SSR states (intraday fall >=10% below prior close before entry, or carried over from T-1),
reverse-split days, tiny market caps (probable no-borrow names). Reads trades parquet written from get_trades, the B1 prior-close artifact, event_fundamentals, and
the Terminal day cache (read-only use of DayStore). Writes research/moonshot/moon_fade_v/out/v01_*.parquet and prints tables."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
import exchange_calendars as xc
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT))
from Terminal.replay_terminal.day_store import DayStore
from src.data.paths import resolve_data_root

OUT = Path(__file__).parent / "out"; OUT.mkdir(exist_ok=True)
RUNS = {"open23": "02e07b6010f1", "open24": "9ab0448b152e", "crack23": "896a58dbcb47", "crack24": "9d3cbac6b2b3"}
pc = pd.read_parquet(ROOT / "results/attention_excursion/b1/artifacts/t1_prior_close.parquet",
                     columns=["event_id", "ticker", "event_date_canonical", "prior_close_exact", "prior_session_date"])
pc["date"] = pd.to_datetime(pc.event_date_canonical).dt.strftime("%Y-%m-%d")
fu = pd.read_parquet(resolve_data_root() / "fundamentals" / "event_fundamentals.parquet",
                     columns=["event_id", "shs_shares_outstanding", "si_shares_short", "spl_reverse_split_365d", "spl_last_split_ratio", "spl_last_split_ns"])
meta = pc.merge(fu, on="event_id", how="left").drop_duplicates(["ticker", "date"])
cal = xc.get_calendar("XNYS")
store = DayStore(max_days=4)

def rth_lo_close(tk, d):
    """(RTH low, last RTH print) of a session from the tape, or (nan, nan)."""
    try:
        day = store.get(tk, d)
    except Exception:
        return np.nan, np.nan
    t, p = day.trades.cols.get("ts"), day.trades.cols.get("price")
    if t is None or not len(t):
        return np.nan, np.nan
    o, c = day.t0400 + int(5.5 * 3600e9), day.t0400 + int(12 * 3600e9)
    m = (t >= o) & (t < c) & (p > 0)
    return (float(p[m].min()), float(p[m][-1])) if m.any() else (np.nan, np.nan)

rows = []
for name, h in RUNS.items():
    tr = pd.read_parquet(ROOT / f"research/moonshot/moon_fade/trades/{h}.parquet")
    tr = tr.merge(meta, on=["ticker", "date"], how="left")
    for r in tr.itertuples():
        day = store.get(r.ticker, r.date)
        t, p = day.trades.cols["ts"], day.trades.cols["price"]
        te = day.t0400 + int(r.entry_t * 1e6)
        o = day.t0400 + int(5.5 * 3600e9)
        pre = (t < te) & (p > 0)
        lo_pre = float(p[pre].min()) if pre.any() else np.nan            # 04:00 .. entry
        lo_rth = float(p[pre & (t >= o)].min()) if (pre & (t >= o)).any() else np.nan
        # T-1 carry-over: T-1 RTH low <= 0.9 x T-2 close
        d0 = pd.Timestamp(r.date)
        prev = cal.sessions_window(d0, -3)
        t1, t2 = prev[1].strftime("%Y-%m-%d"), prev[0].strftime("%Y-%m-%d")
        lo1, _ = rth_lo_close(r.ticker, t1)
        _, c2 = rth_lo_close(r.ticker, t2)
        rs_ns = r.spl_last_split_ns
        split_days = (d0 - pd.Timestamp(int(rs_ns), unit="ns").tz_localize(None).normalize()).days if pd.notna(rs_ns) else np.nan
        rows.append(dict(run=name, ticker=r.ticker, date=r.date, net_bp=r.net_bp, gross_bp=r.gross_bp, pnl_usd=r.pnl_usd, entry_px=r.entry_px,
                         spans_halt=r.spans_halt, pc=r.prior_close_exact, lo_pre=lo_pre, lo_rth=lo_rth, t1_lo=lo1, t2_close=c2,
                         shs=r.shs_shares_outstanding, si=r.si_shares_short, rsplit365=r.spl_reverse_split_365d, split_ratio=r.spl_last_split_ratio,
                         split_age_d=split_days, entry_tod=r.entry_t_et))
df = pd.DataFrame(rows)
df["entry_vs_pc"] = df.entry_px / df.pc
df["ssr_entry"] = df.entry_px < 0.9 * df.pc
df["ssr_intraday"] = df.lo_pre <= 0.9 * df.pc
df["ssr_carry"] = df.t1_lo <= 0.9 * df.t2_close
df["ssr_any"] = df.ssr_entry | df.ssr_intraday | df.ssr_carry
df["mcap_m"] = df.shs * df.entry_px / 1e6
df.to_parquet(OUT / "v01_trades_joined.parquet")

def tab(g, col):
    s = g.groupby(col).agg(n=("net_bp", "size"), tk=("ticker", "nunique"), mean_bp=("net_bp", "mean"), med_bp=("net_bp", "median"), pnl=("pnl_usd", "sum"))
    s["pnl_share"] = s.pnl / g.pnl_usd.sum()
    return s.round(2)

for name in RUNS:
    g = df[df.run == name].copy()
    print(f"\n===== {name}  n={len(g)}  tickers={g.ticker.nunique()}  mean={g.net_bp.mean():.0f}  pnl={g.pnl_usd.sum():.0f}")
    print("entry/prior close quantiles:", g.entry_vs_pc.quantile([0, .05, .5, .95, 1]).round(2).tolist(), " missing pc:", g.pc.isna().sum())
    for c in ("ssr_entry", "ssr_intraday", "ssr_carry", "ssr_any"):
        print(tab(g, c))
    g["mcap_b"] = pd.cut(g.mcap_m, [0, 5, 10, 25, 50, 1e6], labels=["<5M", "5-10M", "10-25M", "25-50M", ">50M"])
    g["mcap_b"] = g.mcap_b.cat.add_categories("unknown").fillna("unknown")
    print(tab(g, "mcap_b"))
    g["split_b"] = pd.cut(g.split_age_d, [-1, 3, 30, 90, 365, 1e6], labels=["<=3d", "4-30d", "31-90d", "91-365d", ">365d"])
    g["split_b"] = g.split_b.cat.add_categories("none").fillna("none")
    print(tab(g, "split_b"))
    big = g.entry_vs_pc > 4
    print("entry >4x prior close (split-basis suspects):", big.sum(), "mean", round(g[big].net_bp.mean(), 1), "pnl", round(g[big].pnl_usd.sum()),
          "| rest mean", round(g[~big].net_bp.mean(), 1))
