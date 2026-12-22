"""moon_mbo_v (verifier): for a saved moon_mbo_hodshort run, split P&L by short-sale-restriction (SSR, Rule 201) state at entry and by borrow-difficulty proxies.
SSR states (approximate, from the consolidated tape on disk):
  ssr_bid      entry fill (the bid) < 0.9 x exact prior close (the brief's definition)
  ssr_today    any RTH print on the event day before the entry < 0.9 x prior close (Rule 201 triggered earlier today -> a short cannot hit the bid)
  ssr_carry    any RTH print on T-1 < 0.9 x T-2's last RTH print (triggered yesterday -> restriction carries into today)
Borrow proxies (unmodelled; these are only proxies): shares outstanding (last filing before t0) < 10M, market cap at entry < $25M.
Usage: ssr_borrow.py RUN_HASH [RUN_HASH ...]  -> out/ssr_<hash>.csv and a printed table."""
import os, sys, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
os.environ.setdefault("RT_AGENT_FULL_TIER", "1")
from Terminal.replay_terminal import config as C
from Terminal.replay_terminal.agent.service import Service
from Terminal.replay_terminal.day_store import DayStore, session_window
import exchange_calendars as xc

CAL = xc.get_calendar("XNYS")
HERE = os.path.dirname(os.path.abspath(__file__))


def trades(svc, h):
    out, off = [], 0
    while True:
        r = svc.get_trades(h, offset=off, limit=500)
        out += r["trades"]; off += 500
        if off >= r["n"]:
            return pd.DataFrame(out)


def rth_prints(ds, tk, d):
    try:
        day = ds.get(tk, d)
    except Exception:
        return None, None
    t0400 = session_window(d)[2]
    ts, px = day.trades.cols.get("ts"), day.trades.cols.get("price")
    if ts is None or len(ts) == 0:
        return None, None
    ms = (ts - t0400) / 1e6
    sz = day.trades.cols.get("size")
    k = (ms >= 5.5 * 3600e3) & (ms < 12 * 3600e3) & (sz >= 100)  # round lots only: an odd-lot or stray print does not set the SSR trigger here
    return ms[k], px[k]


def main():
    svc = Service(transport="cli")
    ds = DayStore(max_days=8)
    pc = pd.read_parquet(C.PRIOR_CLOSE, columns=["ticker", "event_date_canonical", "prior_close_exact", "prior_session_date"]).rename(columns={"event_date_canonical": "date"})
    pc = pc.drop_duplicates(["ticker", "date"])
    f = pd.read_parquet(C.FUNDAMENTALS, columns=["event_id", "shs_shares_outstanding", "si_shares_short", "spl_reverse_split_365d"])
    f["ticker"] = f.event_id.str.rsplit("_", n=2).str[0]; f["date"] = f.event_id.str.rsplit("_", n=2).str[1]
    f = f.drop_duplicates(["ticker", "date"])
    for h in sys.argv[1:]:
        t = trades(svc, h).merge(pc, on=["ticker", "date"], how="left").merge(f.drop(columns="event_id"), on=["ticker", "date"], how="left")
        rows = []
        for _, r in t.iterrows():
            pcx = r.prior_close_exact
            ms, px = rth_prints(ds, r.ticker, r.date)
            low_before = np.nan
            if ms is not None:
                k = ms < r.entry_t
                low_before = px[k].min() if k.any() else np.nan
            carry = np.nan
            try:
                d1 = str(r.prior_session_date)[:10] if pd.notna(r.prior_session_date) else str(CAL.previous_session(r.date).date())
                d2 = str(CAL.previous_session(d1).date())
                m1, p1 = rth_prints(ds, r.ticker, d1)
                m2, p2 = rth_prints(ds, r.ticker, d2)
                if p1 is not None and p2 is not None and len(p2):
                    c2 = p2[m2 < 12 * 3600e3][-1]
                    carry = float(p1.min() < 0.9 * c2)
            except Exception:
                pass
            rows.append({"low_before": low_before, "ssr_carry": carry})
        t = pd.concat([t, pd.DataFrame(rows, index=t.index)], axis=1)
        t["ssr_bid"] = t.entry_px < 0.9 * t.prior_close_exact
        t["ssr_today"] = t.low_before < 0.9 * t.prior_close_exact
        t["shs_lt10m"] = t.shs_shares_outstanding < 10e6
        t["mcap_lt25m"] = t.entry_px * t.shs_shares_outstanding < 25e6
        t.to_csv(os.path.join(HERE, "out", f"ssr_{h}.csv"), index=False)
        tot = t.pnl_usd.sum()
        print(f"== {h}: n={len(t)} tickers={t.ticker.nunique()} mean net bp {t.net_bp.mean():.1f} total ${tot:,.0f}; prior close known {t.prior_close_exact.notna().sum()}")
        for c in ["ssr_bid", "ssr_today", "ssr_carry", "shs_lt10m", "mcap_lt25m", "spl_reverse_split_365d"]:
            for v, g in t.groupby(t[c].map(lambda x: "nan" if pd.isna(x) else bool(x))):
                print(f"  {c}={v}: n={len(g)} tickers={g.ticker.nunique()} mean net bp {g.net_bp.mean():.0f} total ${g.pnl_usd.sum():,.0f} ({100*g.pnl_usd.sum()/tot if tot else float('nan'):.0f}% of total)")
        anyssr = t.ssr_today.fillna(False) | (t.ssr_carry == 1) | t.ssr_bid.fillna(False)
        g = t[~anyssr]
        print(f"  NO SSR state of any kind: n={len(g)} tickers={g.ticker.nunique()} mean net bp {g.net_bp.mean():.0f} total ${g.pnl_usd.sum():,.0f}")
        g = t[~anyssr & ~t.shs_lt10m.fillna(False)]
        print(f"  no SSR and shares out >= 10M or unknown: n={len(g)} mean net bp {g.net_bp.mean():.0f} total ${g.pnl_usd.sum():,.0f}")


if __name__ == "__main__":
    main()
