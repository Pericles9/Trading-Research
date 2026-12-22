"""moon_fade: pull a run's trades (CLI get_trades, paged) into research/moonshot/moon_fade/trades/<hash>.parquet and print slices."""
import json, subprocess, sys, os, pandas as pd, numpy as np
sys.path.insert(0, 'research/moonshot/moon_fade'); from _load import cl_ci
def get(h):
    fp = f'research/moonshot/moon_fade/trades/{h}.parquet'
    if os.path.exists(fp): return pd.read_parquet(fp)
    out, off = [], 0
    while True:
        r = subprocess.run(['bash', 'research/moonshot/moon_fade/rt.sh', 'get_trades', json.dumps({"run_hash": h, "offset": off, "limit": 1000})], capture_output=True, text=True)
        t = json.loads(r.stdout)['result']['trades']; out += t; off += len(t)
        if not t: break
    os.makedirs(os.path.dirname(fp), exist_ok=True); df = pd.DataFrame(out); df.to_parquet(fp); return df
def line(d, label, col='net_bp'):
    if len(d) < 5: print(f"{label:30s} n={len(d)}"); return
    lo, hi = cl_ci(d[col].values, d.ticker.values)
    print(f"{label:30s} n={len(d):4d} tk={d.ticker.nunique():4d} {col} {d[col].mean():7.1f} [{lo:5.0f},{hi:5.0f}] med {d[col].median():6.0f} win {np.mean(d[col]>0):.2f} cents {d.net_cents.mean():6.1f} pnl {d.pnl_usd.sum():9.0f}")
if __name__ == '__main__':
    df = get(sys.argv[1]); df['hr'] = df.entry_t_et.str[:2].astype(int)
    line(df, 'all'); line(df, 'all gross', 'gross_bp')
    for lo, hi in ((0, 1), (1, 2), (2, 5), (5, 10), (10, 1e9)): line(df[(df.entry_px >= lo) & (df.entry_px < hi)], f'price {lo}-{hi}')
    for h in sorted(df.hr.unique()): line(df[df.hr == h], f'entry hour {h}')
    line(df[df.spans_halt], 'spans halt'); line(df[~df.spans_halt], 'no halt')
    df['m'] = df.date.str[5:7]
    line(df[df.m <= '06'], 'H1'); line(df[df.m > '06'], 'H2')
    print(df.exit_reason.value_counts().to_dict())
    print('mae pctiles', np.percentile(df.mae_bp, [5, 25, 50, 75, 95]).round(0), 'mfe', np.percentile(df.mfe_bp, [5, 25, 50, 75, 95]).round(0))
