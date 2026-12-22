"""Screen 2: first-trigger-per-event short when RTH VWAP extension crosses a level; with stop approximation.
legs_dev_2022 (2020-22, 1500-event sample). Hypothesis screen only."""
import pandas as pd, numpy as np, sys
df = pd.read_parquet('Terminal/replay_terminal/user/datasets/legs_dev_2022/data.parquet')
names = ['rth_gap','dd','vwap_dist','since_hod','panel_rel','own_dpm','mult','gain','tpm_accel','spread','depth_ask','r15','r60','r300','r1800','tod','price']
df = df.rename(columns={f'x{i}':n for i,n in enumerate(names)})
df['ev'] = df.ticker + ':' + df.date.astype(str)
df['loc_bp'] = 200/df.price
df['cost'] = df.spread.clip(upper=3000) + df.loc_bp + 10   # spread both ways approx (2 half-spreads x2 ~ spread*... ) + fees
def short_pnl(d, stop):
    g = -d.fwd_mid_bp_600*0  # placeholder
    gross = -(d.fwd_cross_bp_1800 + d.spread)  # = -dmid - s/2.. approx: short gross after crossing both ways
    hit = d.fwd_max_bp_1800 >= stop
    pnl = np.where(hit, -stop - d.spread, gross) - d.loc_bp - 10
    return pd.Series(pnl, index=d.index)
def first_trig(mask):
    d = df[mask & df.fwd_cross_bp_1800.notna()]
    return d.groupby('ev', sort=False).head(1)
def rep(d, label):
    out=[]
    for stop in (1e9, 1500, 800, 400):
        p = short_pnl(d, stop); tm = p.groupby(d.ticker).mean()
        # cluster bootstrap
        rng = np.random.default_rng(0); t = tm.index.values; grp = p.groupby(d.ticker)
        sums = grp.sum(); cnt = grp.count()
        bs=[]
        for _ in range(300):
            s = rng.choice(len(t), len(t)); bs.append(sums.values[s].sum()/cnt.values[s].sum())
        lo,hi = np.percentile(bs,[2.5,97.5])
        out.append(f"stop{int(min(stop,9999))}: {p.mean():7.1f} [{lo:6.0f},{hi:6.0f}] med {p.median():6.0f} win {np.mean(p>0):.2f}")
    print(f"{label:38s} n={len(d):5d} tk={d.ticker.nunique():4d} | " + " | ".join(out))
for thr in (10, 15, 20, 30, 40):
    for pmin in (0, 1, 3):
        rep(first_trig((df.vwap_dist>=thr)&(df.price>=pmin)), f'vwap>={thr} price>={pmin}')
for thr in (60, 100, 150):
    rep(first_trig((df.rth_gap>=thr)&(df.price>=1)), f'rth_gap>={thr} p>=1')
# lower-high: since_hod >= 300s and dd between -10 and -3 and vwap_dist>5
rep(first_trig((df.vwap_dist>=10)&(df.since_hod>=300)&(df.price>=1)), 'vwap>=10 & since_hod>=300')
rep(first_trig((df.vwap_dist>=10)&(df.since_hod<60)&(df.price>=1)), 'vwap>=10 & fresh hod')
rep(first_trig((df.vwap_dist<0)&(df.rth_gap>=60)&(df.price>=1)), 'vwap loss & rth_gap>=60')
rep(first_trig((df.dd<=-10)&(df.rth_gap>=60)&(df.price>=1)), 'dd<=-10 & rth_gap>=60')
