"""Screen 3: first-trigger short, no stop, 30-min hold: rth_gap x dd grid, and by time of day, price>=1. legs_dev_2022."""
import pandas as pd, numpy as np
df = pd.read_parquet('Terminal/replay_terminal/user/datasets/legs_dev_2022/data.parquet')
names = ['rth_gap','dd','vwap_dist','since_hod','panel_rel','own_dpm','mult','gain','tpm_accel','spread','depth_ask','r15','r60','r300','r1800','tod','price']
df = df.rename(columns={f'x{i}':n for i,n in enumerate(names)})
df['ev'] = df.ticker + ':' + df.date.astype(str)
df = df[df.fwd_cross_bp_1800.notna() & (df.price>=1)]
df['pnl'] = -(df.fwd_cross_bp_1800 + df.spread) - 200/df.price - 10
df['mae'] = df.fwd_max_bp_1800; df['mfe'] = -df.fwd_min_bp_1800
def ci(d):
    grp=d.groupby('ticker').pnl; s=grp.sum().values; c=grp.count().values; rng=np.random.default_rng(0)
    bs=[s[i].sum()/c[i].sum() for i in (rng.choice(len(s),len(s)) for _ in range(300))]
    return np.percentile(bs,[2.5,97.5])
def line(d,label):
    lo,hi=ci(d); print(f"{label:34s} n={len(d):5d} tk={d.ticker.nunique():4d} mean={d.pnl.mean():7.1f} [{lo:6.0f},{hi:6.0f}] med={d.pnl.median():6.0f} win={np.mean(d.pnl>0):.2f} mae_med={d.mae.median():6.0f} mfe_med={d.mfe.median():6.0f}")
for g in (40,60,80,120):
    for dd in (-5,-10,-15,-20,-30):
        d=df[(df.rth_gap>=g)&(df.dd<=dd)].groupby('ev').head(1); line(d,f'gap>={g} dd<={dd}')
print('--- by tod of first trigger, gap>=60 dd<=-10')
d=df[(df.rth_gap>=60)&(df.dd<=-10)].groupby('ev').head(1)
for lo,hi in [(5.5,6),(6,7),(7,8),(8,10),(10,12)]:
    line(d[(d.tod>=lo)&(d.tod<hi)], f'tod {lo}-{hi}')
for lo,hi in [(1,3),(3,10),(10,1e9)]:
    line(d[(d.price>=lo)&(d.price<hi)], f'price {lo}-{hi}')
for y in (2020,2021,2022): line(d[d.year==y], f'year {y}')
