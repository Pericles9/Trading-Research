"""moon_rx screen table: one row per in-scope event 2020-2024 (2025 sealed: filtered out in SQL).

Tick-derived minute bars (event_minute_bars_v2), quote spread per minute (event_quote_metrics_v1),
fundamentals as of t0 (event_fundamentals.parquet, 2025 rows dropped on load).
tau_min = first event-day minute (from 04:00) whose high >= 1.3 * prior-session last RTH price.
Entry price for delay d = last price of minute tau_min + d (decision after that minute closes).
Hypothesis screen only: every candidate gets re-run through the Replay Terminal engine.
"""
import duckdb, numpy as np, pandas as pd, sys

OUT = sys.argv[1] if len(sys.argv) > 1 else "research/moonshot/moon_rx/screen.parquet"
c = duckdb.connect(r"E:/Trading Research/data/duckdb/main.duckdb", read_only=True)

ev = c.execute("""
  select ticker, cast(event_date_canonical as date) d, momentum_pct
  from momentum_events_canonical
  where in_scope and cast(event_date_canonical as date) < date '2025-01-01'
""").fetchdf()
print("events", len(ev))

bars = c.execute("""
  with e as (select ticker, cast(event_date_canonical as date) d from momentum_events_canonical
             where in_scope and cast(event_date_canonical as date) < date '2025-01-01')
  select b.ticker, cast(b.event_date_canonical as date) d, b.session_offset so, b.minute_index m,
         b.volume::double vol, b.high, b.low, b.first_price fp, b.last_price lp, b.vwap
  from event_minute_bars_v2 b join e on b.ticker=e.ticker and cast(b.event_date_canonical as date)=e.d
  where b.session_offset between -1 and 1
""").fetchdf()
print("bars", len(bars))
spr = c.execute("""
  select ticker, event_date d, minute_index m, tw_spread_bp sp from event_quote_metrics_v1
  where event_date < date '2025-01-01'
""").fetchdf()
spr = spr.set_index(["ticker", "d", "m"])["sp"]

fund = pd.read_parquet(r"E:/Trading Research/data/fundamentals/event_fundamentals.parquet")
fund["d"] = pd.to_datetime(fund["event_id"].str.split("_").str[1])
fund = fund[fund["d"] < "2025-01-01"]
fund = fund[["ticker", "d", "shs_shares_outstanding", "si_shares_short", "spl_reverse_split_365d",
             "flg_dilution_form_before_t0", "flg_n_filings_24h", "fin_cash_and_equivalents"]]

H = [1, 5, 15, 30, 60, 120]
D = [0, 1, 5, 15, 30]
rows = []
g = bars.groupby(["ticker", "d"], sort=False)
for (t, d), b in g:
    p = b[b.so == -1]
    pr = p[(p.m >= 330) & (p.m < 720)]
    if len(pr) == 0:
        continue
    pc = pr.sort_values("m").lp.iloc[-1]
    z = b[b.so == 0].sort_values("m")
    if len(z) == 0 or not pc > 0:
        continue
    m = z.m.values; hi = z.high.values; lo = z.low.values; lp = z.lp.values; vol = z.vol.values
    cross = np.nonzero(hi >= 1.3 * pc)[0]
    if len(cross) == 0:
        continue
    i0 = cross[0]; tau = m[i0]
    r = dict(ticker=t, d=d, pc=pc, tau_min=tau)
    rth = (m >= 330) & (m < 720)
    r["open_px"] = z.fp.values[rth][0] if rth.any() else np.nan
    r["rth_close"] = lp[rth][-1] if rth.any() else np.nan
    r["vol_pre_tau"] = vol[:i0].sum(); r["vol_day"] = vol.sum()
    r["vol_pre930"] = vol[m < 330].sum()
    r["sp_tau"] = spr.get((t, d, tau), np.nan)
    # price path series on a minute index -> last price (forward-filled)
    ser = pd.Series(lp, index=m)
    full = ser.reindex(np.arange(0, 960)).ffill()
    hs = pd.Series(hi, index=m).reindex(np.arange(0, 960)); ls = pd.Series(lo, index=m).reindex(np.arange(0, 960))
    for dl in D:
        e_m = tau + dl
        if e_m >= 959:
            continue
        ep = full.iloc[e_m]
        r[f"e{dl}"] = ep
        r[f"sp_e{dl}"] = spr.get((t, d, e_m), np.nan)
        for h in H:
            x_m = e_m + h
            r[f"r{dl}_{h}"] = np.log(full.iloc[min(x_m, 959)] / ep) if x_m < 960 else np.nan
        # to RTH close (only if entry before 16:00)
        if e_m < 719:
            r[f"r{dl}_cl"] = np.log(full.iloc[719] / ep)
            seg = slice(e_m + 1, 720)
            r[f"mfeL{dl}"] = np.log(np.nanmax(hs.iloc[seg].values) / ep) if hs.iloc[seg].notna().any() else np.nan
            r[f"maeL{dl}"] = np.log(np.nanmin(ls.iloc[seg].values) / ep) if ls.iloc[seg].notna().any() else np.nan
    n1 = b[(b.so == 1) & (b.m >= 330) & (b.m < 720)].sort_values("m")
    if len(n1):
        r["t1_open"] = n1.fp.iloc[0]; r["t1_close"] = n1.lp.iloc[-1]
    rows.append(r)
df = pd.DataFrame(rows)
df["d"] = pd.to_datetime(df["d"])
ev["d"] = pd.to_datetime(ev["d"])
df = df.merge(ev, on=["ticker", "d"], how="left").merge(fund, on=["ticker", "d"], how="left")
df.to_parquet(OUT)
print("rows", len(df), "->", OUT)
