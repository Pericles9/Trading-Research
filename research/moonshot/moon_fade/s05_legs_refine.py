"""Screen 5 (legs_dev_2022, 2020-22, built when the 2020-22 tapes were on disk): refine the big-gapper pullback short.
Costs: one full spread + (2c locate + 1.3c retail fees)/price. First trigger per event, RTH."""
import pandas as pd, numpy as np, sys
sys.path.insert(0,'research/moonshot/moon_fade'); from _load import cl_ci
df = pd.read_parquet('Terminal/replay_terminal/user/datasets/legs_dev_2022/data.parquet')
names = ['rth_gap','dd','vwap_dist','since_hod','panel_rel','own_dpm','mult','gain','tpm_accel','spread','depth_ask','r15','r60','r300','r1800','tod','price']
df = df.rename(columns={f'x{i}':n for i,n in enumerate(names)}); df['ev']=df.ticker+':'+df.date.astype(str)
df = df[df.price>=1]
cps = 330/df.price
for h in (300,600,1800): df[f's{h}'] = -(df[f'fwd_cross_bp_{h}']) - df.spread - cps   # fwd_cross long = dmid - s; short ~ -dmid - s = -(fwd_cross)-2s+s
def line(d,col,label):
    d=d[d[col].notna()]; lo,hi=cl_ci(d[col].values,d.ticker.values)
    print(f"{label:40s} n={len(d):4d} tk={d.ticker.nunique():4d} {col}: {d[col].mean():7.1f} [{lo:5.0f},{hi:5.0f}] med {d[col].median():6.0f} win {np.mean(d[col]>0):.2f}")
base = (df.rth_gap>=60)&(df.dd<=-10)
d = df[base].groupby('ev').head(1)
for h in (300,600,1800): line(d,f's{h}','gap60 dd10 first trig')
print('-- extra filters on gap60 dd10 (30m)')
for lab,m in [('vwap_dist>0',d.vwap_dist>0),('vwap_dist<=0',d.vwap_dist<=0),('since_hod>=600',d.since_hod>=600),('since_hod<600',d.since_hod<600),
              ('r300<0',d.r300<0),('r300>=0',d.r300>=0),('spread<100',d.spread<100),('spread>=100',d.spread>=100),('price>=3',d.price>=3),('tod<7',d.tod<7),('tod>=7',d.tod>=7),
              ('mult>1',d.mult>1),('mult<=1',d.mult<=1),('dd>-20',d.dd>-20)]:
    line(d[m],'s1800',lab)
print('-- re-entry: all triggers with min gap 30 min')
d2 = df[base].copy(); d2['blk']=(d2.t_ms//1_800_000); d2=d2.groupby(['ev','blk']).head(1)
line(d2,'s1800','gap60 dd10 every 30min block')
print('-- 2020-22 gap thresholds with dd<=-10 and price>=3')
for g in (50,60,70,80,100):
    dd_=df[(df.rth_gap>=g)&(df.dd<=-10)&(df.price>=3)].groupby('ev').head(1); line(dd_,'s1800',f'gap>={g} p>=3')
