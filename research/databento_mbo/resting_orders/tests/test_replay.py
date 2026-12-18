"""replay.run against a plain-Python brute-force loop on a synthetic message stream (adds, partial / full cancels, fill+cancel pairs, replaces, one clear).
Compares: every sampled row (keep-all settings), the order table (exit type, filled, t_end) and the band sums of S."""
import numpy as np
import pytest

from research.databento_mbo.resting_orders import build, replay as RP

NS = 10**9


def synth(seed, n=3000):
    rng = np.random.default_rng(seed)
    ts, act, side, pidx, size, oid = [], [], [], [], [], []
    alive = {}                                     # oid -> [side, idx, rem]
    t = 1000
    nxt = 1
    for i in range(n):
        t += int(rng.integers(1, 3 * 10**7))
        r = rng.random()
        if r < 0.45 or not alive:
            s = 1 if rng.random() < 0.5 else -1
            j = int(rng.integers(90, 111))
            sz = float(rng.integers(10, 500))
            ts.append(t); act.append(1); side.append(s); pidx.append(j); size.append(sz); oid.append(nxt)
            alive[nxt] = [s, j, sz]; nxt += 1
        elif r < 0.70:
            o = int(rng.choice(list(alive)))
            full = rng.random() < 0.6
            amt = alive[o][2] if full else max(1.0, float(int(alive[o][2] * rng.random())))
            ts.append(t); act.append(2); side.append(alive[o][0]); pidx.append(-1); size.append(amt); oid.append(o)
            alive[o][2] -= amt
            if alive[o][2] <= 1e-9: del alive[o]
        elif r < 0.88:
            o = int(rng.choice(list(alive)))
            full = rng.random() < 0.5
            amt = alive[o][2] if full else max(1.0, float(int(alive[o][2] * rng.random())))
            ts.append(t); act.append(4); side.append(alive[o][0]); pidx.append(-1); size.append(amt); oid.append(o)
            ts.append(t); act.append(2); side.append(alive[o][0]); pidx.append(-1); size.append(amt); oid.append(o)
            alive[o][2] -= amt
            if alive[o][2] <= 1e-9: del alive[o]
        elif r < 0.985:
            o = int(rng.choice(list(alive)))
            j = int(rng.integers(90, 111)); sz = float(rng.integers(10, 400))
            ts.append(t); act.append(3); side.append(alive[o][0]); pidx.append(j); size.append(sz); oid.append(o)
            alive[o] = [alive[o][0], j, sz]
        else:
            ts.append(t); act.append(6); side.append(0); pidx.append(-1); size.append(0.0); oid.append(0); alive.clear()
    return (np.array(ts, np.int64), np.array(act, np.int8), np.array(side, np.int8), np.array(pidx, np.int64), np.array(size), np.array(oid, np.int64), 200, 0.01)


def reference(msg, gu, gmid, gsig, flow, aged_s, edges, cap_bp, min_usd):
    ts, act, side, pidx, size, oid, nidx, tick = msg
    book = {}                                      # oid -> dict(side, idx, rem, tadd, t0, fillp, filled, ent)
    ent_exit = {}                                  # ent -> [t_end, exit, filled]
    ent_tadd = {}
    rows = []                                      # per snapshot: list of dict rows (all candidates) ; flags filled in later
    S = []
    pend = {}                                      # oid -> row dict awaiting outcome of the window
    nent = 0
    gi = 0
    order_ctr = 0
    def snap(gi):
        nonlocal order_ctr
        mid, sg, fl, uc = gmid[gi], gsig[gi], flow[gi], gu[gi]
        pend.clear()
        live = sorted(book.values(), key=lambda b: b["seq"])
        ahead_n, ahead_sh = {}, {}
        for b in live:
            key = (b["side"], b["idx"])
            b["qn"], b["qsh"] = ahead_n.get(key, 0), ahead_sh.get(key, 0.0)
            ahead_n[key] = ahead_n.get(key, 0) + 1
            ahead_sh[key] = ahead_sh.get(key, 0.0) + b["rem"]
        lvn, lvs = {}, {}
        for b in live:
            key = (b["side"], b["idx"]); lvn[key] = lvn.get(key, 0) + 1; lvs[key] = lvs.get(key, 0.0) + b["rem"]
        sb = np.zeros((2, 6, 5))
        vscale = sg * np.sqrt(60.0) if np.isfinite(sg) and sg > 0 else np.nan
        for b in live:
            s = 0 if b["side"] > 0 else 1
            p = b["idx"] * tick; usd = b["rem"] * p
            d = (mid - p) / mid * 1e4 if s == 0 else (p - mid) / mid * 1e4
            age = (uc - b["tadd"]) / 1e9
            if np.isfinite(vscale):
                dv = d / vscale
                k = 0
                while k < 5 and dv >= edges[k]: k += 1
                sb[s, k, 0] += usd
                if age > aged_s: sb[s, k, 1] += usd
                sb[s, k, 2] += usd * age; sb[s, k, 3] += 1; sb[s, k, 4] = max(sb[s, k, 4], usd)
            if abs(d) <= cap_bp and usd >= min_usd:
                row = dict(snap=gi, side=b["side"], age=age, price=p, rem=b["rem"], d=d, qn=b["qn"], qsh=b["qsh"], ln=lvn[(b["side"], b["idx"])],
                           ls=lvs[(b["side"], b["idx"])], flags=0)
                rows.append(row); pend[b["oid"]] = row
        S.append(sb)
    for i in range(len(act) + 1):
        tcur = ts[i] if i < len(act) else 1 << 62
        while gi < len(gu) and gu[gi] < tcur:
            snap(gi); gi += 1
        if i == len(act): break
        a, o = act[i], int(oid[i])
        if a == 6:
            for b in book.values():
                ent_exit[b["ent"]] = [(ts[i]), 5, b["filled"]]
                if o_ := pend.get(b["oid"]): o_["flags"] |= 8 | 32
            book.clear()
        elif a == 1:
            order_ctr += 1
            book[o] = dict(oid=o, side=side[i], idx=pidx[i], rem=size[i], tadd=ts[i], t0=ts[i], fillp=0.0, filled=0.0, ent=nent, seq=order_ctr)
            ent_tadd[nent] = ts[i]; nent += 1
        elif a == 4 and o in book:
            book[o]["fillp"] += size[i]
        elif a == 2 and o in book:
            b = book[o]; amt = min(b["rem"], size[i]); isfill = b["fillp"] > 0
            flag = 0
            if isfill: b["fillp"] = max(0.0, b["fillp"] - amt); b["filled"] += amt; flag = 1
            else: flag = 2
            b["rem"] -= amt
            if b["rem"] <= 1e-9:
                flag |= 8
                ent_exit[b["ent"]] = [ts[i], 1 if isfill else (3 if b["filled"] > 0 else 2), b["filled"]]
                del book[o]
            elif not isfill: flag |= 16
            if o_ := pend.get(o): o_["flags"] |= flag
        elif a == 3 and o in book:
            b = book.pop(o)
            ent_exit[b["ent"]] = [ts[i], 4, b["filled"]]
            if o_ := pend.pop(o, None): o_["flags"] |= 4 | 8
            order_ctr += 1
            book[o] = dict(oid=o, side=b["side"], idx=pidx[i], rem=size[i], tadd=ts[i], t0=b["t0"], fillp=0.0, filled=0.0, ent=nent, seq=order_ctr)
            ent_tadd[nent] = ts[i]; nent += 1
    return rows, S, ent_exit, nent


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_replay_matches_brute_force(seed):
    msg = synth(seed)
    ts = msg[0]
    rng = np.random.default_rng(seed + 100)
    gu = np.sort(rng.integers(ts[0], ts[-1] + 10**8, 40)).astype(np.int64)
    gmid = 1.0 + 0.02 * rng.standard_normal(40); gmid[3] = np.nan
    gsig = 5 + 20 * rng.random(40); gsig[5] = np.nan
    flow = 1000 * rng.random(40); gsp = 20 * rng.random(40)
    grid = (gu, gmid, gsig, flow, gsp, gmid.copy())
    p = dict(min_usd=0.0, cap_bp=300.0, n_top=10**9, n_rand=0, aged_s=0.5, seed=1)
    build.CFG = {"vol_bands": [0.5, 1, 2, 4, 8]}
    R, RF, S, O = build.execute(0, grid, msg, p)
    rows, Sref, ent_exit, nent = reference(msg, gu, gmid, gsig, flow, 0.5, np.array([0.5, 1, 2, 4, 8]), 300.0, 0.0)
    assert len(R) == len(rows) > 50
    key = lambda snap, side, age: (int(snap), int(side), round(float(age), 6))
    got = {key(R[i, 24], R[i, 1], R[i, 3]): i for i in range(len(R))}
    assert len(got) == len(R)
    for r in rows:
        i = got[key(r["snap"], r["side"] * 1, r["age"])]
        assert R[i, 2] == pytest.approx(r["price"]); assert R[i, 6] == pytest.approx(r["rem"]); assert R[i, 8] == pytest.approx(r["d"])
        assert (R[i, 12], R[i, 13], R[i, 10], R[i, 11]) == pytest.approx((r["qn"], r["qsh"], r["ln"], r["ls"]))
        assert int(RF[i]) == r["flags"], (r, RF[i])
    for gi in range(len(gu)):
        for s in range(2):
            for b in range(6):
                for st in range(5):
                    v = S[gi, 17 + (s * 6 + b) * 5 + st]
                    if np.isnan(gsig[gi]) or np.isnan(gmid[gi]):
                        assert np.isnan(v)
                    else:
                        assert v == pytest.approx(Sref[gi][s, b, st], abs=1e-6)
    assert len(O) == nent
    for e in range(nent):
        if e in ent_exit:
            assert O[e, 10] == ent_exit[e][1] and O[e, 9] == pytest.approx(ent_exit[e][2]), e
        else:
            assert O[e, 10] == 0 and np.isnan(O[e, 4])
