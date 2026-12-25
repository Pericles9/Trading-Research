"""After the read: fixed stops on ticks, how often big winners dip under the broken high, and how many entry signals kept their direction.  winners_extra.py R3.json"""
import sys, json, numpy as np, pandas as pd
S = {m: pd.read_csv(f"results/squeeze_stars/winners_signals_{m}.csv") for m in ("dev", "read")}; k = S["dev"].signal != "score"; a, b = S["dev"][k], S["read"][k]; same = np.sign(a.auc_small - .5).values == np.sign(b.auc_small - .5).values
print("signals pointing the same way for winners in both periods (small set):", int(same.sum()), "of", len(a)); c = a.cand.values; w = (b.keep_mean > b.drop_mean).values; print("2020-22 candidate filters:", int(c.sum()), "| still better in 2023-24:", int((c & w).sum()), list(a.signal[c & w]))
wq = lambda x: np.sort(x)[:max(1, len(x) // 4)].mean(); B = None
def ci(x, t):
    g = pd.DataFrame(dict(x=np.asarray(x, float), n=1., t=np.asarray(t))).groupby("t").sum().values; q = g[np.random.default_rng(1).integers(0, len(g), (4000, len(g)))].sum(1); return np.percentile(q[:, 0] / q[:, 1], [2.5, 97.5]).round().tolist()
for r, n in zip(json.load(open(sys.argv[1])), (0, 5, 8, 12)):
    t = pd.read_parquet(f"Terminal/replay_terminal/user/backtests/{r['run_hash']}/trades.parquet"); t = t[t.status == "closed"]; x = t.net_bp.values; e = t.groupby(["ticker", "date"]).net_bp.sum()
    if B is None: B = e
    d = (e - B).dropna(); print(f"Terminal, stop {n}%: {r['run_hash']} n {len(x)} mean {x.mean():.0f} {ci(x, t.ticker)} median {np.median(x):.0f} win {100 * (x > 0).mean():.0f}% worst quarter {wq(x):.0f} worst {x.min():.0f} wo5 {np.sort(x)[:-5].mean():.0f} | change per day against no stop {d.mean():.0f} {ci(d.values, d.index.get_level_values(0))} | stop exits {int((t.exit_reason == 'stop').sum())} their mean {t.net_bp[t.exit_reason == 'stop'].mean():.0f}")
