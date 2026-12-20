p = "research/databento_mbo/level_crossings/lc_lib.py"
s = open(p, encoding="utf-8").read()
s = s.replace("VERSION = 4\nOUT", "VERSION = 5\nOUT")
old = "@nb.njit(cache=True)\ndef flows("
new = '''@nb.njit(cache=True)
def sweep_path(ET, EK, ES, NK, px, qt, qa, qb, qside, out):
    """Same-side resting $ with price in [qa, qb] at each (time-sorted) query: the resting size lying BETWEEN the touch and a level (callers pass bounds that exclude the level)."""
    sz = np.zeros(NK, np.int64)
    ne = ET.size
    j = 0
    for i in range(qt.size):
        while j < ne and ET[j] <= qt[i]:
            sz[EK[j]] = ES[j]
            j += 1
        lo = np.searchsorted(px, qa[i] - 1e-9)
        hi = np.searchsorted(px, qb[i] + 1e-9, side="right")
        t = 0.0
        for k in range(lo, hi):
            t += sz[2 * k + qside[i]] * px[k]
        out[i] = t


@nb.njit(cache=True)
def flows('''
assert old in s
s = s.replace(old, new, 1)
old = '''    df["S_g"], df["N_g"] = S_g, N_g'''
new = '''    df["S_g"], df["N_g"] = S_g, N_g
    # resting $ between the consolidated touch and the level at designation (the path the price has to clear)
    o_ = np.argsort(df.g.values, kind="stable")
    tkv = df.tick.values
    sgv = df.side.values
    qa = np.where(sgv == 1, df.ask_g.values, df.P.values + tkv)
    qb = np.where(sgv == 1, df.P.values - tkv, df.bid_g.values)
    pg = np.zeros(len(df))
    sweep_path(D.ev_ms, D.EK, D.ES, D.NK, D.px, (df.g.values - lat)[o_], qa[o_], qb[o_], sgv.astype(np.int64)[o_], pg)
    inv_ = np.empty_like(o_)
    inv_[o_] = np.arange(o_.size)
    df["path_g"] = np.where(qb >= qa, pg[inv_], 0.0)'''
assert old in s
s = s.replace(old, new, 1)
open(p, "w", encoding="utf-8").write(s)

t = "research/databento_mbo/level_crossings/test_lc_lib.py"
u = open(t, encoding="utf-8").read()
add = '''

def test_sweep_path_matches_naive(day):
    D = day
    rng = np.random.default_rng(3)
    ts = np.sort(rng.uniform(3.0 * L.H, 11.0 * L.H, 5))
    out = np.zeros(5)
    qa, qb = np.full(5, 20.0), np.full(5, 26.0)
    L.sweep_path(D.ev_ms, D.EK, D.ES, D.NK, D.px, ts, qa, qb, np.ones(5, np.int64), out)
    for i in range(5):
        sz, _ = naive_state(D, ts[i])
        sel = (D.px >= 20.0 - 1e-9) & (D.px <= 26.0 + 1e-9)
        assert abs(out[i] - float((sz[2 * np.flatnonzero(sel) + 1] * D.px[sel]).sum())) < 1e-6 * (1 + out[i])
'''
u = u.replace("\n\ndef test_guards():", add + "\n\ndef test_guards():", 1)
open(t, "w", encoding="utf-8").write(u)

q = "research/databento_mbo/level_crossings/lc_analysis.py"
v = open(q, encoding="utf-8").read()
old = '''        df["H1_g"] ='''
new = '''        df["path_x_g"] = np.where(df.flow_g > 0, df.path_g / df.flow_g, np.nan)
        df["H1_g"] ='''
assert old in v
v = v.replace(old, new, 1)
open(q, "w", encoding="utf-8").write(v)

r = "research/databento_mbo/level_crossings/run_tables.py"
w = open(r, encoding="utf-8").read()
old = '("spread at contact (bp)", "spread_c_bp"),'
new = '("resting ask USD between the touch and the level at designation / 60 s USD", "path_x_g"), ("spread at contact (bp)", "spread_c_bp"),'
assert old in w
w = w.replace(old, new, 1)
# arrival rate by path
marker = "    # ---------------------------------------------------------------- C. conditioning\n"
add2 = '''    pa = ask[np.isfinite(ask.path_x_g)].copy()
    pa["pbin"] = pd.cut(pa.path_x_g, [-1e-9, 0.0, 0.1, 0.5, 2.0, np.inf], labels=["none", "(0,.1]", "(.1,.5]", "(.5,2]", ">2"]).astype(object)
    arr2 = []
    for db in ("0.5-1u", "1-2u", "2-3u"):
        d = pa[pa.dbin == db]
        t = A.cl_means(d, d.pbin.values.astype(object), {"reach": d.contact.astype(float).values}, ["none", "(0,.1]", "(.1,.5]", "(.5,2]", ">2"])
        for _, rr in t[t.n > 0].iterrows():
            arr2.append({"design distance": db, "resting USD between touch and level / 60 s USD": rr["bin"], "n": rr["n"], "events": rr["n_events"], "tickers": rr["n_tickers"], "P(reach within 600 s)": A.fmt_ci(rr, "reach", pct=True)})
    md.append("\\n### B-path. The resting ask size lying between the touch and the level at designation: does a thin path make the level easier to reach? (all samples, ask side)\\n" + A.md_table(pd.DataFrame(arr2), list(arr2[0].keys())))
'''
assert marker in w
w = w.replace(marker, add2 + marker, 1)
open(r, "w", encoding="utf-8").write(w)
print("patched8")
