"""PLAN_reentry.md, on ticks: per stock-day against today's exit.  reentry_ticks.py R4.json"""
import sys, json, numpy as np, pandas as pd
N = ("25% trail", "sell when it fails", "new high, 3 times"); OUT = "results/squeeze_stars/"; J = json.load(open(sys.argv[1])); D, A = {}, []
wq = lambda x: np.sort(x)[:max(1, len(x) // 4)].mean(); sr = lambda x: x.mean() / x.std(ddof=1)
for r, k in zip(J, N): t = pd.read_parquet(f"Terminal/replay_terminal/user/backtests/{r['run_hash']}/trades.parquet"); t = t[t.status == "closed"]; D[k] = t.groupby(["ticker", "date"]).net_bp.sum(); A.append(t.assign(rule=k, run=r["run_hash"]))
W = pd.DataFrame(D); W.columns = N; miss = W.isna().sum().to_dict(); W = W.fillna(0.); c = pd.factorize(W.index.get_level_values(0))[0]; w = [np.flatnonzero(c == j) for j in range(c.max() + 1)]; g = np.random.default_rng(1); K = [np.concatenate([w[j] for j in g.integers(0, len(w), len(w))]) for _ in range(4000)]
ci = lambda f: np.percentile([f(k) for k in K], [2.5, 97.5]).round(3).tolist(); print("stock-days", len(W), "tickers", len(w), "days without a trade", miss)
b = W[N[0]].values; big, bad = b > 2500, b <= -1000
for a, r in zip(A, J): k = a.rule.iloc[0]; x = W[k].values; print(f"{k} {r['run_hash']}: trades {len(a)}, mean per trade {a.net_bp.mean():.0f} | per stock-day mean {x.mean():.0f} {ci(lambda q: x[q].mean())} median {np.median(x):.0f} win {100 * (x > 0).mean():.0f}% worst quarter {wq(x):.0f} worst {x.min():.0f} return per volatility {sr(x):.3f} without best 5 {np.sort(x)[:-5].mean():.0f} | {big.sum()} big winners {x[big].mean():.0f}, cut to under half {(x[big] < b[big] / 2).sum()} | {bad.sum()} bad losers {x[bad].mean():.0f} | exits {a.exit_reason.value_counts().to_dict()}")
x = W[N[2]].values
for k in N[:2]: y = W[k].values; print(f"buy-back against {k}: return per volatility {sr(x) - sr(y):+.3f} {ci(lambda q: sr(x[q]) - sr(y[q]))} | mean {x.mean() - y.mean():+.0f} {ci(lambda q: x[q].mean() - y[q].mean())}")
(W / 1e4).reset_index().to_csv(OUT + "reentry_ticks_days.csv", index=False); t = pd.concat(A); t["net"] = t.net_bp / 1e4; t[["rule", "run", "ticker", "date", "t_dec", "entry_t", "entry_px", "exit_t", "exit_px", "exit_reason", "net"]].to_csv(OUT + "reentry_ticks_trades.csv", index=False)
