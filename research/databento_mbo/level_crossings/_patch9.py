r = "research/databento_mbo/level_crossings/run_tables.py"
w = open(r, encoding="utf-8").read()
marker = "    # null-parameter sweep"
add = '''    # ticker-equal-weighted difference
    tk_codes = P.ticker.values
    per = {k: [] for k in ("p_held", "p_reject", "p_stall", "yx60_bp", "yx300_bp")}
    n_tk = 0
    for tk in np.unique(tk_codes):
        m_ = tk_codes == tk
        h_, e_ = heavy & m_, empty & m_
        if h_.sum() >= 10 and e_.sum() >= 10:
            n_tk += 1
            for k in per:
                v_ = vals[k]
                per[k].append(np.nanmean(v_[h_]) - np.nanmean(v_[e_]))
    rngE = np.random.default_rng(A.SEED + 11)
    rowsE = []
    for k, lst in per.items():
        a_ = np.array(lst)
        if len(a_) < 5:
            continue
        bs = np.array([rngE.choice(a_, len(a_), replace=True).mean() for _ in range(1000)])
        rowsE.append({"outcome": k, "mean of per-ticker differences": f"{a_.mean():.4g} [{np.percentile(bs, 2.5):.4g}, {np.percentile(bs, 97.5):.4g}]", "tickers": len(a_)})
    md.append("\\n### D1e ticker-equal-weighted: heavy (H1 >= 1) minus empty within each ticker (tickers with >= 10 of each), raw means, then averaged across tickers; bootstrap over tickers\\n" + (A.md_table(pd.DataFrame(rowsE), ["outcome", "mean of per-ticker differences", "tickers"]) if rowsE else "too few tickers\\n"))
    res["ticker_equal"] = {r_["outcome"]: r_["mean of per-ticker differences"] for r_ in rowsE}
'''
assert marker in w
w = w.replace(marker, add + marker, 1)
open(r, "w", encoding="utf-8").write(w)
print("patched9")
