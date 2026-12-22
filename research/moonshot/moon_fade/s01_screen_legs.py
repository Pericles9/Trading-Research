"""Screen 1: short-side forward returns on legs_dev_2022 (2020-22 sample, 1500 events, RTH 30 s grid).
Short net approx = -fwd_cross_bp_1800 - 2*spread_tw - locate(200/price bp at 2c) ; hypothesis screen only."""
import pandas as pd, numpy as np
df = pd.read_parquet('Terminal/replay_terminal/user/datasets/legs_dev_2022/data.parquet')
names = ['rth_gap','dd','vwap_dist','since_hod','panel_rel','own_dpm','mult','gain','tpm_accel','spread','depth_ask','r15','r60','r300','r1800','tod','price']
df = df.rename(columns={f'x{i}':n for i,n in enumerate(names)})
print(df[names].describe().T[['mean','25%','50%','75%']])
df['loc_bp'] = 200/df.price
for h in (600,1800):
    df[f'sn{h}'] = -df[f'fwd_cross_bp_{h}'] - df.spread.clip(upper=2000) - df.loc_bp   # approx short net bp
    df[f'sg{h}'] = -df[f'fwd_mid_bp_600'] if h==600 else np.nan
def tab(mask, label):
    d = df[mask].dropna(subset=['sn1800'])
    g = d.groupby('ticker').sn1800.mean()
    print(f"{label:40s} rows={len(d):7d} tick={d.ticker.nunique():4d} mean_sn1800={d.sn1800.mean():8.1f} med={d.sn1800.median():8.1f} tickmean={g.mean():8.1f} | -fwdmid600={-d.fwd_mid_bp_600.mean():7.1f} spread={d.spread.median():6.1f}")
tab(df.price>0,'all')
for lo,hi in [(0,1),(1,3),(3,10),(10,1e9)]: tab((df.price>=lo)&(df.price<hi),f'price {lo}-{hi}')
print(df.tod.describe())
for lo,hi in [(0,15),(15,30),(30,60),(60,120),(120,240),(240,400)]:
    tab((df.tod>=lo)&(df.tod<hi), f'tod {lo}-{hi}')
for lo,hi in [(-100,-20),(-20,-5),(-5,0),(0,5),(5,15),(15,40),(40,1e9)]:
    tab((df.vwap_dist>=lo)&(df.vwap_dist<hi), f'vwap_dist {lo}-{hi}')
for lo,hi in [(0,30),(30,60),(60,100),(100,200),(200,1e9)]:
    tab((df.rth_gap>=lo)&(df.rth_gap<hi), f'rth_gap {lo}-{hi}')
for lo,hi in [(-100,-30),(-30,-15),(-15,-7),(-7,-3),(-3,-0.01),(-0.01,0.01)]:
    tab((df.dd>=lo)&(df.dd<hi), f'dd {lo}-{hi}')
