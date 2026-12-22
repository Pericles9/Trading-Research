"""Screen 7 (attn_v3_flow, session all, 15 s): short at the RTH open (first row at/after 09:30) of premarket gappers, by premarket high gain; 30-min hold.
Short net ~ -fwd_cross_bp_1800 - spread - 330/price (price proxied by... spread only; locate approximated at $5)."""
import pandas as pd, numpy as np, sys, json
sys.path.insert(0,'research/moonshot/moon_fade'); from _load import cl_ci
b='Terminal/replay_terminal/user/datasets/attn_v3_flow/'
m=json.load(open(b+'meta.json')); df=pd.read_parquet(b+'data.parquet')
nm={f['expr']:f['col'] for f in m['features']}
df=df.rename(columns={nm['100 * (session_high.high / prior_close_lines.close - 1)']:'hig', nm['spread_tw{window_s=60}']:'spread', nm['ret(mid, 300)']:'r300', nm['drawdown']:'dd', nm['ret(mid, 60)']:'r60'})
df['ev']=df.ticker+':'+df.date.astype(str); df['tod']=df.t_ms/3.6e6
print(df.year.value_counts().to_dict())
o=df[(df.tod>=5.5)&(df.tod<5.6)&df.fwd_cross_bp_1800.notna()].groupby('ev').head(1).copy()
o['s1800']=-o.fwd_cross_bp_1800-o.spread-66; o['s300']=-o.fwd_cross_bp_300-o.spread-66; o['s900']=-o.fwd_cross_bp_900-o.spread-66
def line(d,label,col='s1800'):
    d=d[d[col].notna()]
    if len(d)<20: print(label,len(d)); return
    lo,hi=cl_ci(d[col].values,d.ticker.values); print(f"{label:36s} n={len(d):5d} tk={d.ticker.nunique():4d} {col} {d[col].mean():7.1f} [{lo:5.0f},{hi:5.0f}] med {d[col].median():6.0f} win {np.mean(d[col]>0):.2f}")
for lo,hi in ((0,20),(20,40),(40,70),(70,100),(100,1e9)):
    for c in ('s300','s900','s1800'): line(o[(o.hig>=lo)&(o.hig<hi)],f'open, pre-high gain {lo}-{hi}%',c)
