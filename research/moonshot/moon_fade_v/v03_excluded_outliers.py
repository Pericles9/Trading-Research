"""moon_fade_v: the Terminal's event sets drop events flagged flag_trades_mom_outlier (an upper-tail momentum flag computed on the WHOLE event day: hindsight).
For the 2023-24 flagged events, a plain-loop approximation of the two fade rules (no lag, no halt handling): would they have traded, and what would a short have earned
(bid at entry, ask at 15:55, before fees and locate)?"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT))
from Terminal.replay_terminal.day_store import DayStore
import exchange_calendars as xc
CAL = xc.get_calendar('XNYS')
c = pd.read_parquet(ROOT / "Terminal/replay_terminal/cache/events_catalog.parquet")
c["date"] = pd.to_datetime(c.event_date_canonical).dt.strftime("%Y-%m-%d")
f = c[c.flag_trades_mom_outlier.fillna(False).astype(bool) & c.date.between("2023-01-01", "2024-12-31") & c.has_folder.fillna(False).astype(bool)]
pc = pd.read_parquet(ROOT / "results/attention_excursion/b1/artifacts/t1_prior_close.parquet", columns=["ticker", "event_date_canonical", "prior_close_exact"])
pc["date"] = pd.to_datetime(pc.event_date_canonical).dt.strftime("%Y-%m-%d")
f = f.merge(pc[["ticker", "date", "prior_close_exact"]], on=["ticker", "date"], how="left")
print("flagged 2023-24 events with folders:", len(f), " with prior close:", f.prior_close_exact.notna().sum())
st = DayStore(max_days=2); S = int(1e9); rows = []
for r in f.itertuples():
    try: d = st.get(r.ticker, r.date)
    except Exception as e: rows.append(dict(ticker=r.ticker, date=r.date, err=str(e)[:60])); continue
    t, p = d.trades.cols.get("ts"), d.trades.cols.get("price"); qt, b, a = (d.quotes.cols.get(k) for k in ("ts", "bid", "ask"))
    pcl = r.prior_close_exact
    if not np.isfinite(pcl if pcl is not None else np.nan):          # not in the B1 artifact (out of scope): last RTH print of the previous XNYS session
        try:
            pd_ = CAL.sessions_window(pd.Timestamp(r.date), -2)[0].strftime("%Y-%m-%d"); dp = st.get(r.ticker, pd_)
            tp, ppp = dp.trades.cols["ts"], dp.trades.cols["price"]; mm = (tp >= dp.t0400 + int(5.5*3600*S)) & (tp <= dp.t0400 + int(12*3600*S))
            pcl = float(ppp[mm][-1]) if mm.any() else np.nan
        except Exception:
            pcl = np.nan
    if t is None or not len(t) or qt is None or not len(qt) or not np.isfinite(pcl): rows.append(dict(ticker=r.ticker, date=r.date, err="no data/pc")); continue
    o, cl = d.t0400 + int(5.5 * 3600 * S), d.t0400 + int((11.5 * 3600 + 55 * 60) * S)
    def q_at(ts, side):
        j = np.searchsorted(qt, ts, "right") - 1
        return side[j] if j >= 0 else np.nan
    out = dict(ticker=r.ticker, date=r.date, mom=r.momentum_pct, pc=pcl)
    te = o + 5 * S; m = t <= te
    if m.any():
        last, hi = p[m][-1], p[m].max()
        if last >= 1.35 * pcl and hi >= 2 * pcl and last >= 1:
            e, x = q_at(te + S, b), q_at(cl, a); out["open_gross_bp"] = 1e4 * (e - x) / e
    rm = (t >= o) & (t < cl)
    if rm.any():
        tt, pp = t[rm], p[rm]; hi = np.maximum.accumulate(pp)
        k = np.where((hi >= 1.6 * pcl) & (pp <= 0.9 * hi) & (pp >= 1))[0]
        if len(k):
            e, x = q_at(tt[k[0]] + S, b), q_at(cl, a); out["crack_gross_bp"] = 1e4 * (e - x) / e
    rows.append(out)
df = pd.DataFrame(rows); df.to_csv(Path(__file__).parent / "out" / "v03_excluded_outliers.csv", index=False)
for k in ("open_gross_bp", "crack_gross_bp"):
    if k in df:
        s = df[k].replace([np.inf, -np.inf], np.nan).dropna(); print(k, "n", len(s), "tickers", df.loc[s.index, "ticker"].nunique(), "mean", round(s.mean()), "median", round(s.median()), "min", round(s.min()))
print(df.drop(columns=[c for c in ("err",) if c in df]).dropna(subset=[c for c in ("open_gross_bp", "crack_gross_bp") if c in df], how="all").to_string())
