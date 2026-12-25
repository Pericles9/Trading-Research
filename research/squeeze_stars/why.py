"""Why picking squeezes better still loses (descriptive, after the read), and the upward-pause entry of the first study with the corrected pause rule."""
import sys, numpy as np, pandas as pd
D = sys.argv[1]; sys.argv = ["score.py", D, "dev"]
src = open("research/squeeze_stars/score.py", encoding="utf8").read(); ns = {}; exec(compile(src[:src.index("U = lambda c, v")].replace("if MODE == \"dev\" else (yr >= 2023) & (yr <= 2024)", "if False else yr <= 2024"), "head", "exec"), ns); tr, line, ev = ns["tr"], ns["line"], ns["ev"]
B = pd.read_csv("results/squeeze_stars/trades_learned.csv"); h = B[B.huge]; o = B[~B.huge]; r = B.net / 100
print("learned picks 2023-24:", len(B), "| doubled", len(h), "average result with 25% trail", round(h.net.mean() / 100, 1), "% held to close", round(h.close.mean() / 100, 1), "% peak", round(h.mfe.mean() * 100), "% | rest", len(o), round(o.net.mean() / 100, 1), "%")
print("break-even doubling rate at these averages", round(100 * -o.net.mean() / (h.net.mean() - o.net.mean()), 1), "% against", round(100 * len(h) / len(B), 1), "%"); print("trade result % quantiles", r.quantile([.05, .25, .5, .75, .9, .95]).round(1).to_dict(), "| lost over 30%:", int((r < -30).sum()))
i, m = ns["I"], ns["M"]; p = pd.read_parquet(D + "/pauses.parquet"); p = p[p.up]; key = pd.Series(np.arange(len(i)), index=i * 1000 + m); k = key.reindex(p.i.values * 1000 + p.z.values).dropna().astype(int).values; k = np.sort(k); k = k[np.unique(i[k], return_index=True)[1]]; t = tr(k)
O = pd.DataFrame([line("up-pause reopen 2020-22", t[t.d.dt.year <= 2022]), line("up-pause reopen 2023-24", t[t.d.dt.year >= 2023])]); O.to_csv("results/squeeze_stars/up_pause.csv", index=False); print(O.round(1).to_string())
