"""Why the 2023-24 null fails, and what survives. Descriptive, added after the read. Same config; reports the excess with and without extreme comparison moments."""
import numpy as np, pandas as pd, sys, json
import run as R, price as Z
k = sys.argv[1]; X, P, *_ = Z.build(Z.K["slices"][k]); c = "mid_basket_30"; s = X[~X.quiet & (X.pool == "fading") & X[c].notna()]
print("==", k, "steady fading n", len(s), "mean", round(s[c].mean(), 1), "median", round(s[c].median(), 1), "quantiles .001/.01/.99/.999", s[c].quantile([.001, .01, .99, .999]).round(0).tolist())
top = s.reindex(s[c].abs().sort_values(ascending=False).index).head(12); print(top[["date", "t", "n_names", c]].to_string(index=False))
print("share of the steady sum from |x|>3000bp:", round(s[c][s[c].abs() > 3000].sum() / len(s), 1), "bp of the mean; n", int((s[c].abs() > 3000).sum()), "on dates", s.date[s[c].abs() > 3000].nunique())
tk = P.ticker.reindex(X.leader).to_numpy(); m = (X.quiet & (X.pool == "fading")).to_numpy(); rng = np.random.default_rng(42); out = {}
y0 = X[c].to_numpy(float); y1 = np.where(np.abs(y0) > 3000, np.nan, y0)
for nm, y in (("all", y0), ("without |x|>3000bp", y1)):
    out[f"excess {nm}"] = Z.excess(X, c, m, tk, rng, y); print("extreme quiet moments removed", int((m & (np.abs(y0) > 3000)).sum()) if nm != "all" else 0)
    for i in range(5):
        w = np.full(len(X), np.nan)
        for ix in X.groupby(["t", "pool"]).indices.values():
            if len(ix) > 1: q = rng.permutation(ix); w[q] = y[np.roll(q, 1)]
        out[f"null {i} {nm}"] = Z.excess(X, c, m, tk, rng, w)
for a, b in out.items(): print(f"{a:32s} n={b['n']} {b['mean']:+.1f} [{b['lo']:+.1f},{b['hi']:+.1f}] med {b['median']:+.1f}")
(R.ART / f"price_check_{k}.json").write_text(json.dumps(out, indent=1, default=float))
