import json, re
p = "research/databento_mbo/level_crossings/lc_lib.py"
s = open(p, encoding="utf-8").read()
# 1. first_contact on a 1 s lattice
a = s.index("@nb.njit(cache=True)\ndef first_contact(")
b = s.index("@nb.njit(cache=True)\ndef resolve(")
s = s[:a] + '''@nb.njit(cache=True)
def first_contact(qt, qbid, qask, g, K, P, side):
    """First lattice second k in 1..K (time g + k s) at which the last valid consolidated quote has best ask >= P (ask side) / best bid <= P (bid side); -1 if none.
    Sampling on a 1 s lattice removes millisecond NBBO flicker; the same rule is applied to every sample."""
    for k in range(1, K + 1):
        j = np.searchsorted(qt, g + k * 1000.0, side="right") - 1
        if j < 0:
            continue
        if side == 1:
            if qask[j] >= P - 1e-9:
                return k
        else:
            if qbid[j] <= P + 1e-9:
                return k
    return -1


''' + s[b:]
# 2. resolve on the lattice
a = s.index("@nb.njit(cache=True)\ndef resolve(")
b = s.index("# ------------------------------------------------------------------------------------------------ one event day")
s = s[:a] + '''@nb.njit(cache=True)
def resolve(qt, qmid, qbid, qask, tc, P, u, side, bx, ry, Wk, holdk, hold_x, hs, out):
    """First-passage race from the CONTACT mid m_c, on a 1 s lattice (v1 revision: thresholds are relative to m_c, not to the level price, because in wide-spread names
    the half spread exceeds half a volatility unit and a level-relative reject fires on the contact quote itself; the 1 s lattice removes ms quote flicker).
    Signed log price (up = toward and through the level): break = first lattice second with L >= L_c + bx*u; reject = first with L <= L_c - ry*u; hold: L(t_b + holdk s) >= L_c + hold_x*u.
    out: 0 class (0 held, 1 failed, 2 reject, 3 stall, 4 censored), 1 ms from contact to resolution, 2 retest (L back at or below L_c in (t_b+hold, t_b+70 s]),
    3..5 follow-through (L(t_b+h) - L_c)/u for h in hs, 6..8 the same in bp, 9..11 cross return bp for h in hs (ask side only), 12 entry ask, 13 mid at contact."""
    sgn = 1.0 if side == 1 else -1.0
    n = qt.size
    tlast = qt[n - 1]
    m0 = _at(qt, qmid, tc)
    Lc = sgn * math.log(m0)
    lb = Lc + bx * u
    lr = Lc - ry * u
    lh = Lc + hold_x * u
    kb = -1
    kr = -1
    for k in range(1, Wk + 1):
        L = sgn * math.log(_at(qt, qmid, tc + k * 1000.0))
        if L >= lb:
            kb = k
            break
        if L <= lr:
            kr = k
            break
    for q in range(14):
        out[q] = np.nan
    out[13] = m0
    if kb >= 0:
        tb = tc + kb * 1000.0
        if tb + holdk * 1000.0 > tlast:
            out[0] = 4
        else:
            Lh = sgn * math.log(_at(qt, qmid, tb + holdk * 1000.0))
            out[1] = kb * 1000.0
            if Lh >= lh:
                out[0] = 0
                rt = 0.0
                for k2 in range(holdk + 1, 71):
                    if sgn * math.log(_at(qt, qmid, tb + k2 * 1000.0)) <= Lc:
                        rt = 1.0
                        break
                out[2] = rt
            else:
                out[0] = 1
            for q in range(3):
                tt = tb + hs[q] * 1000.0
                if tt <= tlast:
                    v = sgn * math.log(_at(qt, qmid, tt)) - Lc
                    out[3 + q] = v / u
                    out[6 + q] = v * 1e4
    elif kr >= 0:
        out[0] = 2
        out[1] = kr * 1000.0
    else:
        if tc + Wk * 1000.0 > tlast:
            out[0] = 4
        else:
            out[0] = 3
            out[1] = Wk * 1000.0
    if side == 1:
        t_in = tc + 1000.0
        a_in = _at(qt, qask, t_in)
        if a_in == a_in:
            out[12] = a_in
            for q in range(3):
                te = t_in + hs[q] * 1000.0
                if te <= tlast:
                    b_out = _at(qt, qbid, te)
                    out[9 + q] = (b_out / a_in - 1.0) * 1e4


''' + s[b:]
# 3. caller changes
old_a = s.index("    qt = D.qt\n    i0 = np.searchsorted")
old_b = s.index("    df[\"contact\"] = ic >= 0")
s = s[:old_a] + '''    qt = D.qt
    K = int(fr["arrival_window_s"])
    kc = np.full(len(df), -1, np.int64)
    gv, Pv, sv = df.g.values, df.P.values, df.side.values.astype(np.int64)
    for k in range(len(df)):
        kc[k] = first_contact(qt, D.qbid, D.qask, gv[k], K, Pv[k], int(sv[k]))
    ic = kc
''' + s[old_b:]
s = s.replace('df["t_c"] = np.where(ic >= 0, qt[np.clip(ic, 0, None)], np.nan)', 'df["t_c"] = np.where(ic >= 0, gv + ic * 1000.0, np.nan)')
old = s[s.index("    for k in np.flatnonzero(c):\n        resolve("):s.index('    for j, name in enumerate(["cls"')]
s = s.replace(old, '''    for k in np.flatnonzero(c):
        resolve(qt, D.qmid, D.qbid, D.qask, float(df.t_c.values[k]), df.P.values[k], df.u.values[k], int(df.side.values[k]), co["break_x_u"], co["reject_y_u"],
                int(co["resolution_window_s"]), int(co["hold_s"]), co["hold_x_u"], hs, res[k])
''')
open(p, "w", encoding="utf-8").write(s)
cp = "config/level_crossings.json"
cfg = json.load(open(cp, encoding="utf-8"))
co = cfg["contact_and_outcomes"]
co["contact"] = "first 1-second lattice time g + k s (k = 1..600) at which the last valid consolidated quote has best ask >= P (ask side) / best bid <= P (bid side)"
co["lattice_note"] = "Contact and every first-passage test are sampled on a 1 s lattice anchored at the designation time (removes ms NBBO flicker; found on the same single-event debugging look, before any outcome table). The same rule applies to every sample, so the matched control stays comparable."
json.dump(cfg, open(cp, "w", encoding="utf-8"), indent=2)
print("patched2")
