p = "research/databento_mbo/level_crossings/lc_lib.py"
s = open(p, encoding="utf-8").read()
s = s.replace("VERSION = 3\nOUT", "VERSION = 4\nOUT")
old = '''        df.loc[df.index[cidx], "flow60"] = thr'''
new = '''        df.loc[df.index[cidx], "flow60"] = thr
        f900 = D.flow(ts_c, 900_000.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            df.loc[df.index[cidx], "act_rel"] = np.where(f900 > 0, thr / (f900 / 15.0), np.nan)'''
assert old in s
s = s.replace(old, new, 1)
open(p, "w", encoding="utf-8").write(s)

q = "research/databento_mbo/level_crossings/lc_analysis.py"
t = open(q, encoding="utf-8").read()
old = '''    df["Nbin"] ='''
new = '''    df["act_bin"] = pd.cut(df.act_rel, [-1e-9, 0.5, 1.5, np.inf], labels=["quiet<0.5", "normal", "busy>1.5"]).astype(object)
    df["Sbin"] = pd.cut(df.S_usd_c, [-1e-9, 0, 1e3, 5e3, 2e4, 1e5, np.inf], labels=["empty", "(0,1k]", "(1k,5k]", "(5k,20k]", "(20k,100k]", ">100k"]).astype(object)
    df["Nbin"] ='''
assert old in t
t = t.replace(old, new, 1)
old = '''def _strata(d: pd.DataFrame):
    return (d.phase_c.astype(str) + "|" + d.bucket.astype(str) + "|" + d.dbin.astype(str)).values'''
new = '''def _strata(d: pd.DataFrame, act: bool = False):
    s = d.phase_c.astype(str) + "|" + d.bucket.astype(str) + "|" + d.dbin.astype(str)
    if act:
        s = s + "|" + d.act_bin.astype(str)
    return s.values'''
assert old in t
t = t.replace(old, new, 1)
t = t.replace("def matched_diff(d: pd.DataFrame, heavy: np.ndarray, empty: np.ndarray, vals: dict[str, np.ndarray], reps: int = REPS, seed: int = SEED, min_cell: int = 5) -> dict:",
              "def matched_diff(d: pd.DataFrame, heavy: np.ndarray, empty: np.ndarray, vals: dict[str, np.ndarray], reps: int = REPS, seed: int = SEED, min_cell: int = 5, act: bool = False) -> dict:")
t = t.replace("    st = _strata(d)\n    tc, T = _codes(d.ticker)\n    us = np.unique(st)", "    st = _strata(d, act)\n    tc, T = _codes(d.ticker)\n    us = np.unique(st)")
t = t.replace("def matched_perm(d: pd.DataFrame, H: np.ndarray, tau: float, valname_vals: np.ndarray, perms: int = 500, seed: int = SEED, min_cell: int = 5) -> dict:",
              "def matched_perm(d: pd.DataFrame, H: np.ndarray, tau: float, valname_vals: np.ndarray, perms: int = 500, seed: int = SEED, min_cell: int = 5, act: bool = False) -> dict:")
t = t.replace("    st = _strata(d)\n    us = np.unique(st)\n    si = np.searchsorted(us, st)\n    rng = np.random.default_rng(seed + 7)", "    st = _strata(d, act)\n    us = np.unique(st)\n    si = np.searchsorted(us, st)\n    rng = np.random.default_rng(seed + 7)")
open(q, "w", encoding="utf-8").write(t)

r = "research/databento_mbo/level_crossings/run_tables.py"
u = open(r, encoding="utf-8").read()
# text fix
u = u.replace("(spread crossed both ways; stack of record about 71 bp round trip is already inside these)", "(the quoted spread is crossed both ways; fees and impact are NOT in these figures, and the 71 bp stack of record is a separate, larger reading)")
# D1 additions: activity-matched, 2x2, S$ bins, absorption
marker = "    # null-parameter sweep"
add = '''    md.append("\\n### D1c post-hoc (added after the dev read showed the H1 gradient may be driven by its traded-$ denominator): the same difference with an extra stratum for ACTIVITY (traded $ in the last 60 s relative to the prior 15 min: quiet < 0.5, normal, busy > 1.5)\\n")
    realA = A.matched_diff(P, heavy, empty, vals, act=True)
    plcA = A.matched_diff(P, hp, ep, vals, act=True)
    md.append(f"n heavy = {realA['n_heavy']}, n empty = {realA['n_empty']}; placebo n heavy {plcA['n_heavy']}, n empty {plcA['n_empty']}\\n\\n" +
              A.md_table(pd.DataFrame([{"outcome": k, "real": f"{realA[k][0]:.4g} [{realA[k][1]:.4g}, {realA[k][2]:.4g}]", "strata": int(realA[k][3]), "placebo": f"{plcA[k][0]:.4g} [{plcA[k][1]:.4g}, {plcA[k][2]:.4g}]"} for k in vals]),
                         ["outcome", "real", "strata", "placebo"], ["outcome", "heavy minus empty, activity-matched", "strata", "placebo (900 s earlier), activity-matched"]))
    res["matched_act"] = {k: list(map(float, realA[k])) for k in vals}
    res["placebo_act"] = {k: list(map(float, plcA[k])) for k in vals}
    # 2x2: heavy now vs heavy 900 s ago
    hn, hth = heavy, hp
    cells = {"heavy now, heavy then": hn & hth, "heavy now, not heavy then": hn & ~hth & ~ep, "not heavy now (occupied or empty), heavy then": (~hn) & hth, "empty now, empty then": empty & ep}
    t22 = []
    for nm, m in cells.items():
        d = P[m]
        if len(d) == 0:
            continue
        t22.append({"cell": nm, "n": len(d), "events": d.drop_duplicates(["ticker", "date"]).shape[0], "tickers": d.ticker.nunique(), "held": f"{(d.cls == 0).mean() * 100:.1f}%", "reject": f"{(d.cls == 2).mean() * 100:.1f}%", "stall": f"{(d.cls == 3).mean() * 100:.1f}%",
                    "dwell s": f"{d.t_res_ms.mean() / 1000:.0f}", "cross 60 s bp": f"{d.yx60_bp.mean():.1f}", "cross 300 s bp": f"{d.yx300_bp.mean():.1f}", "median act_rel": f"{d.act_rel.median():.2f}"})
    md.append("\\n### D1d 2 x 2: is the effect carried by what rests there NOW, or by the level having been heavy before? (raw cell means, no matching; ticker-clustered intervals are in D1/D1c)\\n" + A.md_table(pd.DataFrame(t22), list(t22[0].keys())))
    # absolute resting $ bins
    t, m = A.table_by_bin(ask, "Sbin", ["empty", "(0,1k]", "(1k,5k]", "(5k,20k]", "(20k,100k]", ">100k"])
    md.append("\\n### H7 resting $ at the level in absolute dollars (no traded-$ denominator)\\n" + m)
    for ab in ("quiet<0.5", "normal", "busy>1.5"):
        dd = ask[ask.act_bin == ab]
        t, m = A.table_by_bin(dd, "H1_bin", A.H1_LABELS)
        md.append(f"\\n### H1 within activity = {ab}\\n" + m)
'''
assert marker in u
u = u.replace(marker, add + marker, 1)
open(r, "w", encoding="utf-8").write(u)
print("patched6")
