"""PLAN.md: `compare.py DIR` = the replayed joins against the frozen list, then the three short-interest versions."""
import sys, glob, numpy as np, pandas as pd
D = sys.argv[1]; pd.set_option("display.width", 220); pd.set_option("display.max_columns", 30); L = pd.read_csv("Terminal/replay_terminal/indicators/_squeeze_watchlist.csv", keep_default_na=False).rename(columns={"join_minute": "m0", "score": "s0"})
num = lambda x: pd.to_numeric(x, errors="coerce")
def load(mode):
    q = pd.concat([pd.read_csv(p, keep_default_na=False) for p in glob.glob(D + f"/live_{mode}_*.csv")]); c = [k for k in q if k not in ("ticker", "date", "in_scope", "scored")]; q[c] = q[c].apply(num); return q.merge(L, on=["ticker", "date"], how="left").sort_values(["date", "ticker"], ignore_index=True)
for mode in ("ticks", "bars"):
    q = load(mode); q = q[q.scored.astype(str) == "True"]; a, b = q.m.notna(), q.m0.notna(); both = q[a & b]; dm = both.m - both.m0
    print(f"\n{mode}: stock-days {len(q)}, sessions {q.date.nunique()} | frozen list {b.sum()}, replay {a.sum()} | agree {100 * (a == b).mean():.2f}% (line 99) | of {len(both)} in both: same minute {100 * (dm == 0).mean():.1f}%, within one {100 * (dm.abs() <= 1).mean():.2f}% (line 98), largest {dm.abs().max():.0f}")
    print(q[(a != b) | ((q.m - q.m0).abs() > 1)][["ticker", "date", "in_scope", "m0", "s0", "m", "s", "best"]].head(40).to_string())
q = load("bars"); q = q[q.scored.astype(str) == "True"]; k = q.si.notna() & q.si_pub.notna(); print("\nshort interest known: research", q.si.notna().sum(), "published", q.si_pub.notna().sum(), "| both", k.sum(), "same figure within 0.1%", round(100 * (np.abs(q.si / q.si_pub - 1) < .001)[k].mean(), 1), "%")
for nm in ("pub", "none"):
    a, b = q["m_" + nm].notna(), q.m.notna(); dm = (q["m_" + nm] - q.m)[a & b]; print(f"{nm}: joins {a.sum()} (research inputs {b.sum()}) | new {(a & ~b).sum()}, gone {(~a & b).sum()}, both {(a & b).sum()} of which same minute {(dm == 0).sum()}, earlier {(dm < 0).sum()}, later {(dm > 0).sum()}")
q[q.m_pub.notna()].rename(columns={"m_pub": "join_minute", "s_pub": "score"}).assign(join_minute=lambda z: z.join_minute.astype(int))[["ticker", "date", "join_minute", "score"]].to_csv(D + "/list_pub.csv", index=False, float_format="%.4f")
