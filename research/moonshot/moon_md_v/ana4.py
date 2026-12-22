"""moon_md_v: the 2020-22 minute-bar screen of G1 (short T+1 first regular print, cover at the 15:55 print) split by gap size: does it also live on >= 1.8x (reverse-split-size) gaps? Gross bp, minus the T0 closing spread as a rough cost (same proxy moon_md used)."""
import numpy as np, pandas as pd
S = pd.read_parquet('../moon_md/screen_events.parquet'); S['d'] = pd.to_datetime(S.d)
S = S[(S.d >= '2020-01-01') & (S.d <= '2022-12-23')]
gap = S['1_open'] / S['0_close'] - 1
r = (S['1_open'] - S['1_p1555']) / S['1_open'] * 1e4 - S.spread_close_bp.fillna(S.spread_close_bp.median()) - 40   # ~40 bp of fees/locate proxy
for px in (1, 5):
    m = (gap >= 0.15) & (S['1_open'] >= px) & r.notna()
    big = np.abs(np.log(S['1_open'] / S['0_close'])) >= np.log(1.8)
    for lab, mm in (('all', m), ('gap>=1.8x', m & big), ('gap<1.8x', m & ~big)):
        x = r[mm]; tk = S.ticker[mm]
        rng = np.random.default_rng(1); u = tk.unique(); g = {t: x[tk == t].values for t in u}
        ci = np.percentile([np.concatenate([g[t] for t in rng.choice(u, len(u))]).mean() for _ in range(1000)], [2.5, 97.5]) if len(u) > 2 else [np.nan, np.nan]
        print(f'min_px {px} {lab:10s} n {mm.sum():4d} tk {len(u):4d} mean {x.mean():7.0f} median {x.median():6.0f} CI [{ci[0]:.0f}, {ci[1]:.0f}]')
