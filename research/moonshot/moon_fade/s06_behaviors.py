"""Screen 6 (behaviors_dev_2022, 2020-22, 1500 events, RTH 15 s, 15-min labels): other short entries, first trigger per event.
Short net ~ -fwd_cross_bp_900 - spread - 330/price."""
import pandas as pd, numpy as np, sys, json
sys.path.insert(0,'research/moonshot/moon_fade'); from _load import cl_ci
b='Terminal/replay_terminal/user/datasets/behaviors_dev_2022/'
m=json.load(open(b+'meta.json')); df=pd.read_parquet(b+'data.parquet')
nm={'agent_rth_state.rth_gap':'gap','agent_rth_state.dd':'dd','agent_rth_state.vwap_dist':'vwap','agent_rth_state.since_hod_s':'age','spread_tw{window_s=60}':'spread',
    'ret(mid, 60)':'r60','ret(mid, 300)':'r300','ret(mid, 1800)':'r1800','price':'price','tod':'tod','rv_ratio{window_s=120}':'rv120','rv_ratio{window_s=300}':'rv300',
    'agent_tape_mix.big_share':'big','agent_tape_mix.odd_share':'odd','agent_slowing.ac1':'ac1','agent_slowing.var_ratio':'vr','agent_round.up_age_s':'rnd_age','agent_round.dist_bp':'rnd_dist',
    'agent_attention.mult':'mult','ret(mid, 15)':'r15','drawdown{window=60}':'dd60','book_imbalance':'bi','qi_persistent{half_life_s=30}':'qi','agent_panel_flow.rel_ret':'relret','agent_panel_flow.breadth':'breadth'}
df=df.rename(columns={f['col']:nm.get(f['expr'],f['expr']) for f in m['features']}); df['ev']=df.ticker+':'+df.date.astype(str)
df=df[(df.price>=1)&df.fwd_cross_bp_900.notna()]
df['s900']=-df.fwd_cross_bp_900-df.spread-330/df.price; df['s300']=-df.fwd_cross_bp_300-df.spread-330/df.price
def line(d,label,col='s900'):
    d=d[d[col].notna()]
    if len(d)<20: print(label,'n',len(d)); return
    lo,hi=cl_ci(d[col].values,d.ticker.values)
    print(f"{label:46s} n={len(d):5d} tk={d.ticker.nunique():4d} {col} {d[col].mean():7.1f} [{lo:5.0f},{hi:5.0f}] med {d[col].median():6.0f} win {np.mean(d[col]>0):.2f}")
ft=lambda mask: df[mask].groupby('ev').head(1)
line(ft(df.gap>=60),'gap>=60 first')
line(ft((df.gap>=60)&(df.dd<=-10)),'gap60 dd10 first (replicate, 15m)')
for v in (15,20,30): line(ft((df.vwap>=v)),f'vwap>={v} first')
for v in (15,20,30): line(ft((df.vwap>=v)&(df.r60<0)),f'vwap>={v} & r60<0 first')
line(ft((df.gap>=40)&(df.r1800>=0.3)&(df.r60<0)),'gap40 r1800>=30% & r60<0')
line(ft((df.gap>=40)&(df.r300>=0.15)),'parabolic r300>=15%')
line(ft((df.gap>=40)&(df.r300>=0.15)&(df.r15<0)),'parabolic r300>=15% & r15<0')
line(ft((df.gap>=40)&(df.rv120>=3)),'gap40 rv120>=3')
line(ft((df.gap>=40)&(df.big>=0.5)&(df.r60<0)),'gap40 big_share>=.5 & r60<0')
line(ft((df.gap>=40)&(df.tod>=10)&(df.dd<=-15)),'late (after 14:00) gap40 dd<=-15')
line(ft((df.gap>=40)&(df.tod>=10)&(df.vwap<0)),'late gap40 below vwap')
line(ft((df.gap>=40)&(df.vwap<0)&(df.age<1800)),'gap40 vwap loss within 30m of hod')
line(ft((df.gap>=40)&(df.dd60<=-0.08)),'gap40 60s drawdown>=8%')
for g,d_ in ((40,-10),(60,-10),(60,-15),(100,-10)): line(ft((df.gap>=g)&(df.dd<=d_)&(df.age<600)),f'gap{g} dd{d_} age<600')
