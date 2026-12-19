import json
p = "research/databento_mbo/level_crossings/lc_lib.py"
s = open(p, encoding="utf-8").read()
a = s.index("@nb.njit(cache=True)\ndef resolve(")
b = s.index("# ------------------------------------------------------------------------------------------------ one event day")
new = '''@nb.njit(cache=True)
def resolve(qt, qmid, qbid, qask, ic, P, u, side, bx, ry, W, hold_ms, hold_x, hs, out):
    """First-passage race from the CONTACT mid m_c (v1 revision: thresholds are relative to m_c, not to the level price, because in wide-spread names the half spread
    exceeds half a volatility unit and a level-relative reject fires on the contact quote itself). In log-price signed so that 'up' is toward and through the level:
    break = first quote with L >= L_c + bx*u; reject = first with L <= L_c - ry*u; hold: L(t_b + hold) >= L_c + hold_x*u.
    out: 0 class (0 held, 1 failed, 2 reject, 3 stall, 4 censored), 1 ms from contact to resolution, 2 retest (L back at or below L_c within (t_b+hold, t_b+70 s]),
    3..5 follow-through (L(t_b+h) - L_c)/u for h in hs, 6..8 the same in bp, 9..11 cross return bp for h in hs (ask side only), 12 entry ask, 13 mid at contact."""
    sgn = 1.0 if side == 1 else -1.0
    Lc = sgn * math.log(qmid[ic])
    lb = Lc + bx * u
    lr = Lc - ry * u
    lh = Lc + hold_x * u
    tc = qt[ic]
    n = qt.size
    tb = -1.0
    trj = -1.0
    i = ic
    while i < n and qt[i] <= tc + W:
        L = sgn * math.log(qmid[i])
        if L >= lb:
            tb = qt[i]
            break
        if L <= lr:
            trj = qt[i]
            break
        i += 1
    for q in range(14):
        out[q] = np.nan
    out[13] = qmid[ic]
    if tb >= 0:
        if tb + hold_ms > qt[n - 1]:
            out[0] = 4
        else:
            Lh = sgn * math.log(_at(qt, qmid, tb + hold_ms))
            out[1] = tb - tc
            if Lh >= lh:
                out[0] = 0
                rt = 0.0
                k = np.searchsorted(qt, tb + hold_ms, side="right")
                while k < n and qt[k] <= tb + 70000.0:
                    if sgn * math.log(qmid[k]) <= Lc:
                        rt = 1.0
                        break
                    k += 1
                out[2] = rt
            else:
                out[0] = 1
            for q in range(3):
                tt = tb + hs[q] * 1000.0
                if tt <= qt[n - 1]:
                    v = sgn * math.log(_at(qt, qmid, tt)) - Lc
                    out[3 + q] = v / u
                    out[6 + q] = v * 1e4
    elif trj >= 0:
        out[0] = 2
        out[1] = trj - tc
    else:
        if tc + W > qt[n - 1]:
            out[0] = 4
        else:
            out[0] = 3
            out[1] = W
    if side == 1:
        t_in = tc + 1000.0
        a_in = _at(qt, qask, t_in)
        if a_in == a_in:
            out[12] = a_in
            for q in range(3):
                te = t_in + hs[q] * 1000.0
                if te <= qt[n - 1]:
                    b_out = _at(qt, qbid, te)
                    out[9 + q] = (b_out / a_in - 1.0) * 1e4


'''
s = s[:a] + new + s[b:]
old = '''co["break_x_u"], co["reject_y_u"],
                co["resolution_window_s"] * 1000.0, co["hold_s"] * 1000.0, hs, res[k])'''
assert old in s
s = s.replace(old, '''co["break_x_u"], co["reject_y_u"],
                co["resolution_window_s"] * 1000.0, co["hold_s"] * 1000.0, co["hold_x_u"], hs, res[k])''')
old = '    df["halt_win"] ='
assert old in s
s = s.replace(old, '''    df["spread_c_bp"] = np.where(c, (D.ask_at(tcv) - D.bid_at(tcv)) / np.where(c, df.m_g.values, 1.0) * 1e4, np.nan)
    df["halt_win"] =''', 1)
open(p, "w", encoding="utf-8").write(s)
cp = "config/level_crossings.json"
cfg = json.load(open(cp, encoding="utf-8"))
co = cfg["contact_and_outcomes"]
co["revision_note"] = ("Revised 2026-12-15 after a debugging look at ONE dev event (POLA 2021-01-25) and before any outcome table: level-relative break/reject thresholds fired on the "
                       "contact quote in wide-spread names (half spread > 0.5u), so thresholds are a first-passage race from the contact mid. Contact definition unchanged.")
co["break_x_u"] = 0.5
co["break_rule"] = "first quote after contact with signed log mid >= L_contact + 0.5u (signed: up for ask levels, down for bid levels)"
co["reject_y_u"] = 0.5
co["reject_rule"] = "first quote after contact with signed log mid <= L_contact - 0.5u, before any break"
co["hold_x_u"] = 0.25
co["hold_rule"] = "BREAK_HELD if the signed log mid 10 s after the break time is still >= L_contact + 0.25u; else BREAK_FAILED"
co["post_break"]["follow_through_unit"] = "(signed log mid(t_break + h) - L_contact) / u, also in bp"
co["post_break"]["retest"] = "signed log mid <= L_contact at any time in (t_break + hold, t_break + 70 s]"
co["spread_filter"] = "primary read keeps contacts whose consolidated spread at contact is <= 1.0 u (wider: price has not 'arrived' in any useful sense); n excluded reported"
co["null_note"] = "an empty level is the natural null: a +/-0.5u first-passage race from the contact mid"
json.dump(cfg, open(cp, "w", encoding="utf-8"), indent=2)
print("patched")
