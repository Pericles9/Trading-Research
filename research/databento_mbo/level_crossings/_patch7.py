r = "research/databento_mbo/level_crossings/run_tables.py"
u = open(r, encoding="utf-8").read()
marker = "    # ---------------------------------------------------------------- C. conditioning\n"
add = '''    # ---------------------------------------------------------------- C-bins
    md.append("\\n## C-bins. Break share among resolved contacts (BREAK held or failed / (BREAK + REJECT)) and stall share, by tercile of each pre-named condition (ask levels, primary sample; terciles from this sample). Occupied levels with H1 >= 0.5 shown beside all levels.\\n")
    cb = []
    for nm, col in (("approach speed (30 s, u, signed toward the level)", "approach30_u"), ("trade intensity ratio (10 s vs 300 s pace)", "tir"), ("bid support (Nasdaq bid $ within 1% / 60 s $)", "support_x"),
                    ("depth beyond the level (ask $ in (P, P e^u] / 60 s $)", "beyond_x"), ("design distance d/u", "d_u"), ("spread at contact (bp)", "spread_c_bp"), ("activity (60 s $ vs prior 15 min)", "act_rel")):
        for subn, dd in (("all levels", P), ("H1 >= 0.5", P[P.H1 >= 0.5])):
            v = dd[col]
            if v.notna().sum() < 60:
                continue
            q3 = v.quantile([1 / 3, 2 / 3]).values
            b = np.where(v.isna(), "nan", np.where(v <= q3[0], "T1 low", np.where(v <= q3[1], "T2", "T3 high")))
            cc = dd.cls.values
            res_ = np.isin(cc, (0, 1, 2))
            vals_b = {"break_share": np.where(res_, np.isin(cc, (0, 1)).astype(float), np.nan), "stall": (cc == 3).astype(float)}
            t = A.cl_means(dd, b.astype(object), vals_b, ["T1 low", "T2", "T3 high"])
            for _, rr in t.iterrows():
                cb.append({"condition": nm, "sample": subn, "tercile": rr["bin"], "edges": f"<= {q3[0]:.3g} | <= {q3[1]:.3g}", "n": rr["n"], "tickers": rr["n_tickers"],
                           "break share of resolved": A.fmt_ci(rr, "break_share", pct=True), "stall share": A.fmt_ci(rr, "stall", pct=True)})
    md.append(A.md_table(pd.DataFrame(cb), ["condition", "sample", "tercile", "edges", "n", "tickers", "break share of resolved", "stall share"]))
    # absorption
    occ = P[P.S_c_05 > 0]
    ab = []
    for g, dd in (("heavy H1>=1", occ[occ.H1 >= 1.0]), ("light 0<H1<1", occ[occ.H1 < 1.0])):
        if len(dd) == 0:
            continue
        ab.append({"group": g, "n": len(dd), "tickers": dd.ticker.nunique(), "any Nasdaq print at P within 10 s": f"{(dd.nvol_c10 > 0).mean() * 100:.1f}%", "within 60 s": f"{(dd.nvol_c60 > 0).mean() * 100:.1f}%",
                   "Nasdaq shares at P in 60 s >= half of resting": f"{(dd.nvol_c60 >= 0.5 * dd.S_c_05).mean() * 100:.1f}%", "size cut to < half by cancels/moves (no print) within +/-10 s": f"{(((dd.dec_w - dd.nvol_w).clip(lower=0)) >= 0.5 * dd.S_c_05).mean() * 100:.1f}%"})
    md.append("\\n### B-absorb. Does contact execute against the level on Nasdaq, or does the size leave without prints? (occupied ask levels, primary sample; Nasdaq prints at the exact price; 'cut without print' = decrease of the level's size in +/-10 s around contact minus Nasdaq print shares at that price in the same window)\\n" + A.md_table(pd.DataFrame(ab), list(ab[0].keys())) if ab else "")
'''
assert marker in u
u = u.replace(marker, add + marker, 1)
open(r, "w", encoding="utf-8").write(u)
print("patched7")
