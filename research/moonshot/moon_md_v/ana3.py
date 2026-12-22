"""moon_md_v: the same decomposition on the 2023 discovery runs (G1 fa031592b8f1, post-hoc px>=5 e8c50431756a), plus a basis-screened SSR carry-over estimate for all four runs."""
import json, numpy as np, pandas as pd
S = pd.read_parquet('../moon_md/screen_events.parquet'); S['date'] = pd.to_datetime(S.d).dt.strftime('%Y-%m-%d')
def ci(sub, seed=3):
    rng = np.random.default_rng(seed); tk = sub.ticker.unique(); grp = {t: sub.net_bp[sub.ticker == t].values for t in tk}
    return np.percentile([np.concatenate([grp[t] for t in rng.choice(tk, len(tk))]).mean() for _ in range(2000)], [2.5, 97.5]).round(0), len(tk)
L18 = np.log(1.8)
runs = {'fa031592b8f1': 'scratch/o3_0_get_trades.json', 'e8c50431756a': 'scratch/o3_1_get_trades.json', '1e47a02a37e0': 'scratch/o1_7_get_trades.json', '47222619cf8d': 'scratch/o1_10_get_trades.json'}
for h, f in runs.items():
    T = pd.DataFrame(json.load(open(f))['result']['trades']).merge(S, on=['ticker', 'date'], how='left')
    big = np.abs(np.log(T.entry_px / T['0_close'])) >= L18
    ssr = (T['0_lo'] < 0.9 * T['m1_close']) & (np.abs(np.log(T['0_lo'] / T['m1_close'])) < L18)   # Rule 201 carried over from T0; basis-suspect drops (>= 1.8x) excluded
    c_all, nt = ci(T); c_sm, nts = ci(T[~big])
    print(f"{h}: all n {len(T)} mean {T.net_bp.mean():.0f} CI {c_all} | >=1.8x gap n {int(big.sum())} pnl {T.pnl_usd[big].sum():.0f} of {T.pnl_usd.sum():.0f}, mean {T.net_bp[big].mean():.0f}"
          f" | rest n {int((~big).sum())} mean {T.net_bp[~big].mean():.0f} CI {c_sm} tk {nts} pnl {T.pnl_usd[~big].sum():.0f}"
          f" | SSR-carry n {int(ssr.sum())} pnl {T.pnl_usd[ssr].sum():.0f} ({T.pnl_usd[ssr].sum()/T.pnl_usd.sum():.0%}); rest-of-run without SSR & big: n {int((~ssr & ~big).sum())} mean {T.net_bp[~ssr & ~big].mean():.0f}")
