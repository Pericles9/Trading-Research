"""moon_fade_v: post-hoc cost stress on the saved trades (v01 output): locate as a share of notional instead of 2c flat, SSR-state entries removed,
top-5 tickers removed. Rebuilt from each trade's net_bp: add back the 2c locate (2/entry_cents*1e4 bp), subtract the stressed cost."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, 'research/moonshot/moon_fade'); from _load import cl_ci
def show(d, lab, col='nb'):
    lo, hi = cl_ci(d[col].values, d.ticker.values)
    print(f'  {lab:55s} n={len(d):4d} tk={d.ticker.nunique():4d} mean {d[col].mean():7.1f} [{lo:5.0f},{hi:5.0f}] win {np.mean(d[col]>0):.2f} pnl {(d[col]*5000/1e4).sum():8.0f}')
for name, h in [('open 2023', '02e07b6010f1'), ('open 2024', '9ab0448b152e'), ('crack 2023', '896a58dbcb47'), ('crack 2024', '9d3cbac6b2b3')]:
    df = pd.read_parquet(f'research/moonshot/moon_fade_v/tr_{h}.parquet')
    base = df.net_bp + 2.0 / (100 * df.entry_px) * 1e4      # net with zero locate
    print(name, h)
    df['nb'] = df.net_bp; show(df, 'as run (2c locate)')
    for pct in (0.5, 1.0, 2.0):
        df['nb'] = base - pct * 100; show(df, f'locate {pct}% of price')
    df['nb'] = df.net_bp; ns = df[df.ssr_any != True]; show(ns, 'SSR-state entries removed (2c)')
    df['nb'] = base - 100; ns = df[df.ssr_any != True]; show(ns, 'SSR removed + locate 1%')
    top = df.groupby('ticker').pnl_usd.sum().sort_values(ascending=False).index[:5]
    df['nb'] = df.net_bp; show(df[~df.ticker.isin(top)], 'top-5 P&L tickers removed (2c)')
