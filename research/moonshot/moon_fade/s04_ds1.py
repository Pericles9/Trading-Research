"""Screen 4 on moon_fade_ds_2022: first trigger per event, RTH after tau, short horizons 30m..4h."""
import sys; sys.path.insert(0, 'research/moonshot/moon_fade')
from _load import *
df = load()
print(len(df), df.ev.nunique(), df[['since_tau','hi_gain','dd_day','vwap_all','tod','price','spread']].describe().T[['50%','min','max']])
rth = (df.tod >= 5.5) & (df.tod < 12) & df.since_tau.notna() & (df.price >= 1)
print("--- baseline: every RTH row after tau (row-level)")
for h in (1800, 3600, 7200, 14400): line(df[rth], f"s{h}", f"all rth rows after tau")
print("--- first trigger: hi_gain>=G & dd_day<=D")
for G in (50, 75, 100, 150):
    for D in (-5, -10, -15, -20):
        d = df[rth & (df.hi_gain >= G) & (df.dd_day <= D)].groupby('ev').head(1)
        for h in (3600, 14400): line(d, f"s{h}", f"G>={G} D<={D}")
