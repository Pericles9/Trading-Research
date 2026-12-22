"""moon_fade_v: adversarial checks on moon_fade_open / moon_fade_crack trades. Per trade: SSR state at entry
(carry-over: T-1 regular-hours low <= 0.9 x T-2 close; same day: entry bid <= 0.9 x prior close), borrow proxies
(shares outstanding, price, short interest), reverse split in last 365 d. Reads each event folder's trades.parquet
(price + sip_timestamp only, T-3..T+3 of one event; never the big table)."""
import os, sys, json
import numpy as np, pandas as pd, pyarrow.parquet as pq, exchange_calendars as xc
sys.path.insert(0, 'research/moonshot/moon_fade'); from _load import cl_ci
ROOT = 'C:/MomDB/Trading Research/data/filtered'
cal = xc.get_calendar('XNYS')
fund = pd.read_parquet('C:/MomDB/Trading Research/data/fundamentals/event_fundamentals.parquet',
                       columns=['event_id', 'shs_shares_outstanding', 'si_shares_short', 'spl_reverse_split_365d'])
fund['ticker'] = fund.event_id.str.split('_').str[0]; fund['date'] = fund.event_id.str.split('_').str[1]
fund = fund.drop_duplicates(['ticker', 'date'])
pc = pd.read_parquet('C:/MomDB/Trading Research/results/attention_excursion/b1/artifacts/t1_prior_close.parquet',
                     columns=['event_id', 'prior_close_exact'])
pc['ticker'] = pc.event_id.str.split('_').str[0]; pc['date'] = pc.event_id.str.split('_').str[1]
pc = pc.drop_duplicates(['ticker', 'date'])
folders = {}
for f in os.listdir(ROOT):
    p = f.split('_')
    if len(p) >= 2: folders.setdefault((p[0], p[1]), f)

def ssr_carry(tk, d):
    f = folders.get((tk, d))
    if f is None: return np.nan, np.nan
    s = cal.sessions_window(pd.Timestamp(d), -3)          # [T-2, T-1, T]
    t2, t1 = s[0], s[1]
    t = pq.read_table(f'{ROOT}/{f}/trades.parquet', columns=['price', 'sip_timestamp']).to_pandas()
    ts = pd.to_datetime(t.sip_timestamp, unit='ns', utc=True).dt.tz_convert('America/New_York')
    day = ts.dt.normalize().dt.tz_localize(None); hm = ts.dt.hour * 60 + ts.dt.minute
    rth = (hm >= 570) & (hm < 960)
    a = t[(day == t2) & rth]; b = t[(day == t1) & rth]
    if len(a) == 0 or len(b) < 5: return np.nan, np.nan
    c2 = a.price.iloc[-1]
    lo1 = np.sort(b.price.values)[min(2, len(b) - 1)]     # 3rd-lowest print: one bad print cannot trigger it
    return lo1 / c2, c2

def load(h):
    df = pd.read_parquet(f'research/moonshot/moon_fade/trades/{h}.parquet')
    df = df.merge(fund[['ticker', 'date', 'shs_shares_outstanding', 'si_shares_short', 'spl_reverse_split_365d']], on=['ticker', 'date'], how='left')
    df = df.merge(pc[['ticker', 'date', 'prior_close_exact']], on=['ticker', 'date'], how='left')
    r = [ssr_carry(tk, d) for tk, d in zip(df.ticker, df.date)]
    df['t1_low_vs_t2c'] = [x[0] for x in r]
    df['ssr_carry'] = df.t1_low_vs_t2c <= 0.9
    df['ssr_same_day'] = df.entry_px <= 0.9 * df.prior_close_exact
    df['ssr_any'] = df.ssr_carry | df.ssr_same_day
    df['mcap_usd'] = df.shs_shares_outstanding * df.entry_px
    return df

def line(d, label):
    if len(d) < 5: print(f'  {label:40s} n={len(d)} pnl {d.pnl_usd.sum():9.0f}'); return
    lo, hi = cl_ci(d.net_bp.values, d.ticker.values)
    print(f'  {label:40s} n={len(d):4d} tk={d.ticker.nunique():4d} net {d.net_bp.mean():7.1f} [{lo:5.0f},{hi:5.0f}] win {np.mean(d.net_bp>0):.2f} pnl {d.pnl_usd.sum():9.0f} ({100*d.pnl_usd.sum()/max(1e-9,TOT):5.1f}% of total)')

out = {}
for name, h in [('open 2023', '02e07b6010f1'), ('open 2024', '9ab0448b152e'), ('crack 2023', '896a58dbcb47'), ('crack 2024', '9d3cbac6b2b3')]:
    df = load(h); TOT = df.pnl_usd.sum()
    df.to_parquet(f'research/moonshot/moon_fade_v/tr_{h}.parquet')
    print(name, h, 'total pnl', round(TOT), 'ssr_carry known', df.t1_low_vs_t2c.notna().sum())
    line(df, 'all')
    line(df[df.ssr_any == True], 'SSR at entry (carry or same day)')
    line(df[df.ssr_carry == True], '  SSR carry-over from T-1')
    line(df[df.ssr_same_day == True], '  SSR same day (bid <= 0.9 pc)')
    line(df[df.ssr_any != True], 'no SSR at entry')
    line(df[df.entry_px < 2], 'entry < $2')
    line(df[df.entry_px >= 2], 'entry >= $2')
    line(df[df.shs_shares_outstanding < 5e6], 'shares out < 5M')
    line(df[df.mcap_usd < 20e6], 'mkt cap at entry < $20M')
    line(df[(df.entry_px >= 2) & (df.mcap_usd >= 20e6)], 'price>=2 & mcap>=20M (more borrowable)')
    line(df[df.spl_reverse_split_365d == True], 'reverse split last 365d')
    line(df[df.spl_reverse_split_365d != True], 'no reverse split last 365d')
    line(df[df.spans_halt], 'spans halt'); line(df[~df.spans_halt], 'no halt')
